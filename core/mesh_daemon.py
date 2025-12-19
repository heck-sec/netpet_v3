#!/usr/bin/env python3
import time
import json
import uuid
import threading
from pathlib import Path
from typing import Dict, Optional, Tuple, List

LOG_FILE = Path("/opt/netpet/logs/mesh_daemon.log")
QUEUE_FILE = Path("/opt/netpet/core/mesh_queue.txt")

MESH_HOST = "192.168.1.82"     # your radio host
DEFAULT_CHANNEL = 1
RETRY_LIMIT = 5                 # tries per message before requeue
RETRY_DELAY = 8                 # seconds between retries (radio needs breathing room)
LOOP_SLEEP_EMPTY = 3            # idle sleep when queue empty
ACK_TIMEOUT = 20                # how long to wait for an ACK before retry

# ---- Meshtastic imports (after installing meshtastic) ----
from meshtastic.tcp_interface import TCPInterface
from meshtastic.mesh_interface import MeshInterface

# Thread-safe delivered ACK store: id -> epoch_received
delivered_acks: Dict[str, float] = {}
delivered_lock = threading.Lock()

def log(s: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as f:
        f.write(f"{ts} {s}\n")

def parse_queue_line(line: str) -> Optional[Tuple[int, int, str]]:
    """epoch|channel|message"""
    parts = line.strip().split("|", 2)
    if len(parts) != 3:
        return None
    try:
        epoch = int(parts[0])
        channel = int(parts[1])
        msg = parts[2]
        return (epoch, channel, msg)
    except Exception:
        return None

def load_queue() -> List[str]:
    if not QUEUE_FILE.exists():
        return []
    with QUEUE_FILE.open("r") as f:
        return [ln for ln in (l.strip() for l in f.readlines()) if ln]

def save_queue(lines: List[str]) -> None:
    with QUEUE_FILE.open("w") as f:
        for ln in lines:
            f.write(ln + "\n")

def on_receive(packet, interface: MeshInterface):
    """
    Meshtastic receive callback.
    We expect text payload strings. If an incoming text starts with 'ACK:' and contains a UUID,
    we mark that UUID as delivered.
    """
    try:
        # Text messages show up under packet["decoded"]["text"] (meshtastic-python)
        decoded = packet.get("decoded") or {}
        text = decoded.get("text")
        if not text:
            return

        if text.startswith("ACK:"):
            ack_id = text[4:].strip()
            try:
                uuid.UUID(ack_id)
            except Exception:
                return
            with delivered_lock:
                delivered_acks[ack_id] = time.time()
            log(f"[RX] Received ACK for {ack_id}")
    except Exception as e:
        log(f"[RX] Error parsing received packet: {e}")

def send_with_ack(mesh: MeshInterface, channel: int, payload_text: str) -> bool:
    """
    Wrap message with UUID, send it, then wait for ACK:<uuid> from any receiver.
    Returns True if ACK received within ACK_TIMEOUT; else False.
    """
    msg_id = str(uuid.uuid4())
    envelope = json.dumps({"id": msg_id, "msg": payload_text})

    log(f"[TX] Sending id={msg_id} ch={channel} msg='{payload_text}'")
    try:
        # sendText returns immediately; we wait for ACK via callback
        mesh.sendText(envelope, channelIndex=channel)
    except Exception as e:
        log(f"[TX] send error: {e}")
        return False

    # wait for ACK
    deadline = time.time() + ACK_TIMEOUT
    while time.time() < deadline:
        with delivered_lock:
            if msg_id in delivered_acks:
                log(f"[ACK] Delivered id={msg_id}")
                # cleanup the ack we consumed
                delivered_acks.pop(msg_id, None)
                return True
        time.sleep(0.25)

    log(f"[ACK] TIMEOUT id={msg_id}")
    return False

def main():
    log("=== Mesh ACK Daemon starting ===")

    # Persistent TCP connection to your Meshtastic node
    mesh = None
    while mesh is None:
        try:
            mesh = TCPInterface(hostname=MESH_HOST)
        except Exception as e:
            log(f"[BOOT] Unable to connect to {MESH_HOST}: {e}; retrying in 5s")
            time.sleep(5)

    # Attach receiver callback
    mesh.onReceive = lambda p: on_receive(p, mesh)

    try:
        while True:
            lines = load_queue()
            if not lines:
                time.sleep(LOOP_SLEEP_EMPTY)
                continue

            # Take a snapshot of current queue and clear file to avoid duplication on crash
            save_queue([])

            # process each line
            requeue: List[str] = []
            for raw in lines:
                parsed = parse_queue_line(raw)
                if not parsed:
                    log(f"[WARN] Skipping malformed line: {raw}")
                    continue

                _epoch, ch, msg = parsed
                if ch <= 0:
                    ch = DEFAULT_CHANNEL

                # retry loop per message
                delivered = False
                for attempt in range(1, RETRY_LIMIT + 1):
                    if send_with_ack(mesh, ch, msg):
                        delivered = True
                        break
                    log(f"[RETRY] id=NA msg='{msg}' attempt {attempt}/{RETRY_LIMIT}")
                    time.sleep(RETRY_DELAY)

                if not delivered:
                    log(f"[FAIL] Will requeue msg='{msg}'")
                    requeue.append(raw)
                else:
                    # radio cooldown between distinct packets
                    time.sleep(RETRY_DELAY)

            # requeue leftovers
            if requeue:
                # prepend requeued items at top so they go first next loop
                current = load_queue()
                save_queue(requeue + current)

    except KeyboardInterrupt:
        log("=== Mesh ACK Daemon stopping (SIGINT) ===")
    except Exception as e:
        log(f"[FATAL] {e}")
    finally:
        try:
            mesh.close()
        except Exception:
            pass

if __name__ == "__main__":
    main()
