#!/usr/bin/env python3
"""
/mesh command - Meshtastic integration

Stealth mode: Send sensitive data over LoRa mesh network (air-gapped, off-WiFi).

Uses existing infrastructure:
- mesh_daemon.py (queue-based ACK sender)
- mesh_responder.py (ACK listener)
- send_to_mesh_stdin.sh (CLI sender)
"""

import os
import subprocess
import sqlite3
import logging
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# Config - can be overridden via DB or env
DEFAULT_MESH_HOST = os.environ.get('MESH_HOST', '192.168.1.82')
DEFAULT_DEST_ID = os.environ.get('MESH_DEST', '!9ea0e908')
DEFAULT_CHANNEL = int(os.environ.get('MESH_CHANNEL', '1'))
QUEUE_FILE = '/opt/netpet/db/mesh_queue.txt'
DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_mesh(args: str, send_message) -> None:
    """Main entry point for /mesh command"""
    args = args.strip()

    if not args or args == 'status':
        _show_status(send_message)
    elif args == 'nodes' or args == 'list':
        _list_nodes(send_message)
    elif args.startswith('send '):
        msg = args[5:].strip()
        _send_message(msg, send_message)
    elif args.startswith('stealth '):
        msg = args[8:].strip()
        _stealth_send(msg, send_message)
    elif args == 'queue':
        _show_queue(send_message)
    elif args == 'config':
        _show_config(send_message)
    elif args.startswith('config '):
        _set_config(args[7:].strip(), send_message)
    else:
        _show_help(send_message)


def _show_status(send_message) -> None:
    """Show Meshtastic connection status"""
    # Check if meshtastic CLI is installed
    has_cli = os.path.exists('/usr/local/bin/meshtastic') or \
              subprocess.run(['which', 'meshtastic'], capture_output=True).returncode == 0

    # Check if daemon is running
    daemon_running = subprocess.run(
        ['pgrep', '-f', 'mesh_daemon.py'],
        capture_output=True
    ).returncode == 0

    # Check queue
    queue_count = 0
    if os.path.exists(QUEUE_FILE):
        with open(QUEUE_FILE, 'r') as f:
            queue_count = len([l for l in f.readlines() if l.strip()])

    # Try to ping mesh node
    mesh_reachable = False
    try:
        result = subprocess.run(
            ['ping', '-c', '1', '-W', '2', DEFAULT_MESH_HOST],
            capture_output=True, timeout=5
        )
        mesh_reachable = result.returncode == 0
    except:
        pass

    msg = f"""📡 <b>Meshtastic Status</b>

<b>Connection:</b>
{"🟢" if mesh_reachable else "🔴"} Node: {DEFAULT_MESH_HOST}
{"🟢" if has_cli else "🔴"} CLI: meshtastic
{"🟢" if daemon_running else "⚪"} Daemon: mesh_daemon

<b>Config:</b>
📍 Dest: <code>{DEFAULT_DEST_ID}</code>
📻 Channel: {DEFAULT_CHANNEL}

<b>Queue:</b> {queue_count} messages pending

<b>Commands:</b>
<code>/mesh send Hello!</code> - Send message
<code>/mesh stealth <msg></code> - Stealth mode
<code>/mesh nodes</code> - List known nodes
<code>/mesh queue</code> - View queue"""

    send_message(msg)


def _send_message(text: str, send_message) -> None:
    """Send a message via Meshtastic"""
    if not text:
        send_message("❌ Usage: /mesh send <message>")
        return

    # Truncate to 237 chars (Meshtastic limit)
    text = text[:237]

    try:
        # Queue the message for reliable delivery
        timestamp = int(datetime.now().timestamp())
        queue_line = f"{timestamp}|{DEFAULT_CHANNEL}|{text}\n"

        with open(QUEUE_FILE, 'a') as f:
            f.write(queue_line)

        send_message(f"📡 <b>Queued for mesh:</b>\n<code>{text[:100]}{'...' if len(text) > 100 else ''}</code>")

    except Exception as e:
        logger.error(f"Mesh send error: {e}")
        send_message(f"❌ Failed to queue: {e}")


def _stealth_send(text: str, send_message) -> None:
    """Stealth mode - send over mesh only (no WiFi/Internet)"""
    if not text:
        send_message("❌ Usage: /mesh stealth <message>")
        return

    text = text[:237]

    # Tag as stealth for logging
    stealth_msg = f"🔒 {text}"

    try:
        timestamp = int(datetime.now().timestamp())
        queue_line = f"{timestamp}|{DEFAULT_CHANNEL}|{stealth_msg}\n"

        with open(QUEUE_FILE, 'a') as f:
            f.write(queue_line)

        send_message(f"🔒 <b>Stealth queued</b>\n<i>Will transmit over LoRa only (air-gapped)</i>")

    except Exception as e:
        send_message(f"❌ Stealth send failed: {e}")



def _list_nodes(send_message) -> None:
    """List known Meshtastic nodes from DB"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        # Check if we have a mesh_nodes table
        cur.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='mesh_nodes'
        """)

        if not cur.fetchone():
            # No table yet - show default
            send_message(f"""📡 <b>Mesh Nodes</b>

<b>Default:</b>
📍 <code>{DEFAULT_DEST_ID}</code> (configured)

<i>Nodes will be auto-discovered when mesh_responder runs.</i>

<code>/mesh config dest !XXXXXXXX</code> - Set destination""")
            conn.close()
            return

        cur.execute("""
            SELECT node_id, name, last_seen, rssi
            FROM mesh_nodes
            ORDER BY last_seen DESC LIMIT 20
        """)
        rows = cur.fetchall()
        conn.close()

        if not rows:
            send_message("📡 No nodes discovered yet. Run mesh_responder to listen.")
            return

        msg = "📡 <b>Known Mesh Nodes</b>\n\n"
        for row in rows:
            rssi = row['rssi'] or '?'
            name = row['name'] or 'Unknown'
            msg += f"📍 <code>{row['node_id']}</code> {name} ({rssi} dBm)\n"

        send_message(msg)

    except Exception as e:
        send_message(f"❌ Error: {e}")


def _show_config(send_message) -> None:
    """Show current Meshtastic config"""
    send_message(f"""⚙️ <b>Mesh Config</b>

<b>Host:</b> <code>{DEFAULT_MESH_HOST}</code>
<b>Dest:</b> <code>{DEFAULT_DEST_ID}</code>
<b>Channel:</b> {DEFAULT_CHANNEL}
<b>Queue:</b> <code>{QUEUE_FILE}</code>

<b>Set config:</b>
<code>/mesh config host 192.168.1.82</code>
<code>/mesh config dest !9ea0e908</code>
<code>/mesh config channel 1</code>""")


def _set_config(config_str: str, send_message) -> None:
    """Set mesh config (stored in env/DB)"""
    # For now just show how to set env vars
    # In production, store in DB
    send_message(f"""⚙️ <b>Set Mesh Config</b>

Edit <code>/opt/netpet/scripts/mesh_command.py</code> or set env vars:

<code>export MESH_HOST=192.168.1.82</code>
<code>export MESH_DEST=!9ea0e908</code>
<code>export MESH_CHANNEL=1</code>

<i>DB-based config coming soon.</i>""")


def _show_help(send_message) -> None:
    """Show help"""
    send_message("""📡 <b>/mesh - Meshtastic</b>

<b>Basics:</b>
<code>/mesh</code> - Status
<code>/mesh send <msg></code> - Send message
<code>/mesh stealth <msg></code> - Air-gapped mode

<b>Management:</b>
<code>/mesh nodes</code> - Known nodes
<code>/mesh queue</code> - Pending messages
<code>/mesh config</code> - View config

<b>Stealth Mode:</b>
Messages sent via LoRa mesh only.
No WiFi/Internet. True air-gap.

<i>💡 Requires meshtastic pip package</i>""")



def _show_queue(send_message) -> None:
    """Show pending messages in queue"""
    if not os.path.exists(QUEUE_FILE):
        send_message("📭 Queue empty")
        return

    with open(QUEUE_FILE, 'r') as f:
        lines = [l.strip() for l in f.readlines() if l.strip()]

    if not lines:
        send_message("📭 Queue empty")
        return

    msg = f"📬 <b>Mesh Queue ({len(lines)} pending)</b>\n\n"
    for i, line in enumerate(lines[:10], 1):
        parts = line.split('|', 2)
        if len(parts) >= 3:
            text = parts[2][:50] + '...' if len(parts[2]) > 50 else parts[2]
            msg += f"{i}. {text}\n"

    if len(lines) > 10:
        msg += f"\n<i>...and {len(lines) - 10} more</i>"

    send_message(msg)

