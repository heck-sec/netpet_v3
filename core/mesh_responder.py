#!/usr/bin/env python3
import json
import time
from meshtastic.tcp_interface import TCPInterface

MESH_HOST = "192.168.1.82"   # set to THIS receiver's radio (or leave same if same box)
ACK_CHANNEL = 1               # reply channel

def log(s: str):
    print(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), s, flush=True)

def on_receive(packet, iface):
    try:
        decoded = packet.get("decoded") or {}
        text = decoded.get("text")
        if not text:
            return

        # Expect JSON envelope: {"id":"<uuid>","msg":"<text>"}
        obj = json.loads(text)
        msg_id = obj.get("id")
        if not msg_id:
            return

        # Send ACK:<uuid>
        ack = f"ACK:{msg_id}"
        log(f"[RES] ACKing {msg_id}")
        iface.sendText(ack, channelIndex=ACK_CHANNEL)

    except Exception:
        # ignore malformed messages
        pass

def main():
    log("=== Mesh Responder starting ===")
    iface = TCPInterface(hostname=MESH_HOST)
    iface.onReceive = lambda p: on_receive(p, iface)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        log("Stopping")
    finally:
        try:
            iface.close()
        except Exception:
            pass

if __name__ == "__main__":
    main()
