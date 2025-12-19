"""
NetPet Watch Command - Network monitoring and alerts
/watch - Show active watches
/watch new - Alert on new devices
/watch ports <uid> - Alert on port changes
/watch off - Disable all watches
/watch status - Show watch status
"""
import sqlite3
import json
from typing import List, Callable, Any
from datetime import datetime

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_watch_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Main handler for /watch command"""
    if not args:
        return _show_watches(send_msg, get_db)

    subcmd = args[0].lower()
    remaining = args[1:]

    if subcmd == 'new':
        return _watch_new_devices(send_msg, get_db, remaining)
    elif subcmd == 'ports':
        return _watch_ports(send_msg, get_db, remaining)
    elif subcmd == 'off' or subcmd == 'stop':
        return _stop_watches(send_msg, get_db, remaining)
    elif subcmd == 'status':
        return _show_watches(send_msg, get_db)
    elif subcmd == 'clear':
        return _clear_alerts(send_msg, get_db)
    else:
        return _show_help(send_msg)


def _show_help(send_msg: Callable):
    """Show watch command help"""
    send_msg(
        "👁️ <b>Watch Commands</b>\n\n"
        "<b>Monitor:</b>\n"
        "/watch new - Alert on new devices\n"
        "/watch ports &lt;uid&gt; - Watch for port changes\n\n"
        "<b>Manage:</b>\n"
        "/watch - Show active watches\n"
        "/watch off - Disable all watches\n"
        "/watch off &lt;id&gt; - Disable specific watch\n"
        "/watch clear - Clear alert history\n"
    )


def _show_watches(send_msg: Callable, get_db: Callable):
    """Show active watches and recent alerts"""
    try:
        conn = get_db()
        if not conn:
            send_msg("❌ Database unavailable")
            return

        cursor = conn.cursor()

        # Ensure table exists
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS network_watches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                watch_type TEXT NOT NULL,
                target TEXT,
                config TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_triggered TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS watch_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                watch_id INTEGER,
                alert_type TEXT,
                message TEXT,
                data TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                acknowledged INTEGER DEFAULT 0
            )
        """)
        conn.commit()

        # Get active watches
        cursor.execute("SELECT id, watch_type, target, is_active FROM network_watches WHERE is_active = 1")
        watches = cursor.fetchall()

        # Get recent alerts
        cursor.execute("""
            SELECT alert_type, message, created_at FROM watch_alerts
            WHERE acknowledged = 0
            ORDER BY created_at DESC LIMIT 5
        """)
        alerts = cursor.fetchall()
        conn.close()

        msg = "👁️ <b>Network Watch Status</b>\n\n"

        if watches:
            msg += f"<b>Active Watches ({len(watches)}):</b>\n"
            for w in watches:
                wid, wtype, target, active = w
                emoji = "🟢" if active else "⚪"
                target_str = f" → {target}" if target else ""
                msg += f"{emoji} #{wid} {wtype}{target_str}\n"
        else:
            msg += "No active watches\n"
            msg += "<i>Use /watch new to start monitoring</i>\n"

        if alerts:
            msg += f"\n<b>Recent Alerts ({len(alerts)}):</b>\n"
            for a in alerts:
                atype, message, created = a
                msg += f"⚠️ {message}\n"

        send_msg(msg)

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _watch_new_devices(send_msg: Callable, get_db: Callable, args: List[str]):
    """Enable new device monitoring"""
    try:
        conn = get_db()
        cursor = conn.cursor()

        # Check if already watching
        cursor.execute("SELECT id FROM network_watches WHERE watch_type = 'new_device' AND is_active = 1")
        existing = cursor.fetchone()

        if existing:
            send_msg("👁️ Already watching for new devices\n\nUse /watch off to disable")
            conn.close()
            return

        # Create watch
        cursor.execute("""
            INSERT INTO network_watches (watch_type, target, config)
            VALUES ('new_device', NULL, '{}')
        """)
        conn.commit()
        watch_id = cursor.lastrowid
        conn.close()

        send_msg(
            f"👁️ <b>New Device Watch Enabled</b>\n\n"
            f"Watch ID: #{watch_id}\n"
            f"You'll be alerted when new devices join the network.\n\n"
            f"<i>Scans run automatically based on stance</i>"
        )

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _watch_ports(send_msg: Callable, get_db: Callable, args: List[str]):
    """Watch a device for port changes"""
    if not args:
        send_msg("❌ Usage: /watch ports &lt;uid|ip&gt;")
        return

    target = args[0]

    try:
        conn = get_db()
        cursor = conn.cursor()

        # Resolve device
        cursor.execute("""
            SELECT uid, ip FROM devices
            WHERE uid = UPPER(?) OR UPPER(mac) = UPPER(?) OR ip = ?
        """, (target, target, target))
        device = cursor.fetchone()

        if not device:
            send_msg(f"❌ Device {target} not found")
            conn.close()
            return

        uid, ip = device

        # Check if already watching this device
        cursor.execute("""
            SELECT id FROM network_watches
            WHERE watch_type = 'port_change' AND target = ? AND is_active = 1
        """, (uid,))
        existing = cursor.fetchone()

        if existing:
            send_msg(f"👁️ Already watching {uid} for port changes")
            conn.close()
            return

        # Do initial port scan to establish baseline
        import subprocess
        result = subprocess.run(
            ['nmap', '-sT', '--open', '-p-', '--max-retries', '1', ip],
            capture_output=True, text=True, timeout=120
        )

        # Parse ports
        import re
        ports = []
        for line in result.stdout.split('\n'):
            match = re.match(r'^(\d+)/(tcp|udp)\s+open', line)
            if match:
                ports.append(int(match.group(1)))

        config = json.dumps({'baseline_ports': ports, 'ip': ip})

        cursor.execute("""
            INSERT INTO network_watches (watch_type, target, config)
            VALUES ('port_change', ?, ?)
        """, (uid, config))
        conn.commit()
        watch_id = cursor.lastrowid
        conn.close()

        send_msg(
            f"👁️ <b>Port Watch Enabled</b>\n\n"
            f"Device: {uid} ({ip})\n"
            f"Baseline: {len(ports)} open ports\n"
            f"Watch ID: #{watch_id}\n\n"
            f"You'll be alerted if ports open/close."
        )

    except subprocess.TimeoutExpired:
        send_msg(f"⏱️ Initial scan timed out")
    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _stop_watches(send_msg: Callable, get_db: Callable, args: List[str]):
    """Stop watches"""
    try:
        conn = get_db()
        cursor = conn.cursor()

        if args:
            # Stop specific watch
            watch_id = args[0].replace('#', '')
            cursor.execute("UPDATE network_watches SET is_active = 0 WHERE id = ?", (watch_id,))
            if cursor.rowcount > 0:
                send_msg(f"✅ Watch #{watch_id} disabled")
            else:
                send_msg(f"❌ Watch #{watch_id} not found")
        else:
            # Stop all watches
            cursor.execute("UPDATE network_watches SET is_active = 0")
            send_msg(f"✅ All watches disabled ({cursor.rowcount} total)")

        conn.commit()
        conn.close()

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _clear_alerts(send_msg: Callable, get_db: Callable):
    """Clear alert history"""
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("UPDATE watch_alerts SET acknowledged = 1")
        count = cursor.rowcount
        conn.commit()
        conn.close()
        send_msg(f"✅ Cleared {count} alerts")
    except Exception as e:
        send_msg(f"❌ Error: {e}")

