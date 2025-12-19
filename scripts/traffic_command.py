"""
NetPet Traffic Command - DNS query analysis from Pi-hole
/traffic - Show top domains across all devices (last hour)
/traffic <uid|ip> - Show traffic for specific device
/traffic blocked - Show blocked queries
/traffic trackers - Show tracker domains
"""
import subprocess
import re
from typing import List, Callable, Any
from datetime import datetime

# Pi-hole FTL database on Pi Zero
PIHOLE_DB = '/home/phenomenaut/pihole/etc-pihole/pihole-FTL.db'
PI_HOST = 'phenomenaut@100.117.227.81'
PI_PASS = '0pH@n1m'


def _run_pihole_query(sql: str) -> str:
    """Run SQL query on Pi-hole database via SSH"""
    try:
        cmd = f'sshpass -p "{PI_PASS}" ssh -o StrictHostKeyChecking=no {PI_HOST} "sqlite3 {PIHOLE_DB} \\"{sql}\\""'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
        return result.stdout.strip()
    except subprocess.TimeoutExpired:
        return ""
    except Exception as e:
        return f"ERROR: {e}"


def handle_traffic_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Main handler for /traffic command"""
    if not args:
        return _show_top_traffic(send_msg)

    subcmd = args[0].lower()
    remaining = args[1:]

    if subcmd == 'blocked':
        return _show_blocked(send_msg, remaining)
    elif subcmd == 'trackers':
        return _show_trackers(send_msg, remaining)
    elif subcmd == 'help':
        return _show_help(send_msg)
    else:
        # Assume it's a device UID or IP
        return _show_device_traffic(send_msg, get_db, subcmd)


def _show_help(send_msg: Callable):
    """Show traffic command help"""
    send_msg(
        "📊 <b>Traffic Commands</b>\n\n"
        "/traffic - Top domains (last hour)\n"
        "/traffic &lt;uid|ip&gt; - Device traffic\n"
        "/traffic blocked - Blocked queries\n"
        "/traffic trackers - Tracker domains\n"
    )


def _show_top_traffic(send_msg: Callable):
    """Show top DNS traffic across all devices"""
    sql = """
        SELECT client, domain, COUNT(*) as cnt
        FROM queries
        WHERE timestamp > strftime('%s', 'now') - 3600
        GROUP BY client, domain
        ORDER BY cnt DESC LIMIT 15
    """
    result = _run_pihole_query(sql)

    if not result or result.startswith("ERROR"):
        send_msg(f"❌ Failed to query Pi-hole: {result}")
        return

    msg = "📊 <b>DNS Traffic (Last Hour)</b>\n\n"

    # Group by device
    devices = {}
    for line in result.split('\n'):
        if '|' in line:
            parts = line.split('|')
            if len(parts) >= 3:
                ip, domain, count = parts[0], parts[1], parts[2]
                if ip not in devices:
                    devices[ip] = []
                devices[ip].append((domain, int(count)))

    for ip, domains in list(devices.items())[:5]:
        # Get device name from local DB if possible
        short_ip = ip.split('.')[-1]
        msg += f"<b>📱 {ip}</b>\n"
        for domain, count in domains[:4]:
            # Truncate long domains
            d = domain[:35] + '..' if len(domain) > 37 else domain
            msg += f"  {count}× {d}\n"
        msg += "\n"

    send_msg(msg)


def _show_device_traffic(send_msg: Callable, get_db: Callable, target: str):
    """Show traffic for specific device"""
    # Try to resolve UID to IP
    ip = target
    device_name = target

    if get_db:
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT uid, ip, hostname FROM devices
                WHERE uid = UPPER(?) OR UPPER(mac) = UPPER(?) OR ip = ?
            """, (target, target, target))
            device = cursor.fetchone()
            conn.close()
            if device:
                device_name = device[0] or device[2] or target
                ip = device[1]
        except:
            pass

    sql = f"""
        SELECT domain, COUNT(*) as cnt,
               SUM(CASE WHEN status IN (2,3,4,5,6,7,8,9,10,11) THEN 1 ELSE 0 END) as blocked
        FROM queries
        WHERE client = '{ip}' AND timestamp > strftime('%s', 'now') - 3600
        GROUP BY domain ORDER BY cnt DESC LIMIT 20
    """
    result = _run_pihole_query(sql)

    if not result or result.startswith("ERROR"):
        send_msg(f"❌ No traffic found for {target}")
        return

    msg = f"📊 <b>Traffic: {device_name}</b> ({ip})\n<i>Last hour</i>\n\n"

    total = 0
    blocked = 0
    for line in result.split('\n'):
        if '|' in line:
            parts = line.split('|')
            if len(parts) >= 3:
                domain, count, blk = parts[0], int(parts[1]), int(parts[2])
                total += count
                blocked += blk
                emoji = "🚫" if blk > 0 else "✓"
                d = domain[:33] + '..' if len(domain) > 35 else domain
                msg += f"{emoji} {count}× {d}\n"

    msg += f"\n<b>Total:</b> {total} queries, {blocked} blocked"
    send_msg(msg)


def _show_blocked(send_msg: Callable, args: List[str]):
    """Show blocked queries"""
    # Status codes 2-11 are blocked in Pi-hole FTL
    sql = """
        SELECT client, domain, COUNT(*) as cnt
        FROM queries
        WHERE status IN (2,3,4,5,6,7,8,9,10,11)
          AND timestamp > strftime('%s', 'now') - 3600
        GROUP BY client, domain
        ORDER BY cnt DESC LIMIT 20
    """
    result = _run_pihole_query(sql)

    if not result or result.startswith("ERROR"):
        send_msg("❌ Failed to query blocked traffic")
        return

    msg = "🚫 <b>Blocked Queries (Last Hour)</b>\n\n"

    total = 0
    for line in result.split('\n'):
        if '|' in line:
            parts = line.split('|')
            if len(parts) >= 3:
                ip, domain, count = parts[0], parts[1], int(parts[2])
                total += count
                short_ip = ip.split('.')[-1]
                d = domain[:30] + '..' if len(domain) > 32 else domain
                msg += f"🚫 .{short_ip} → {d} ({count}×)\n"

    if total == 0:
        msg += "✅ No blocked queries\n"
    else:
        msg += f"\n<b>Total blocked:</b> {total}"

    send_msg(msg)


def _show_trackers(send_msg: Callable, args: List[str]):
    """Show known tracker domains"""
    # Common tracker patterns
    tracker_patterns = [
        'facebook.com', 'doubleclick', 'analytics', 'tracking',
        'telemetry', 'ads.', 'ad.', 'pixel', 'beacon',
        'crashlytics', 'segment.io', 'mparticle', 'braze',
        'appsflyer', 'amplitude', 'mixpanel', 'sentry'
    ]

    pattern_sql = " OR ".join([f"domain LIKE '%{p}%'" for p in tracker_patterns[:8]])

    sql = f"""
        SELECT client, domain, COUNT(*) as cnt
        FROM queries
        WHERE ({pattern_sql})
          AND timestamp > strftime('%s', 'now') - 3600
        GROUP BY client, domain
        ORDER BY cnt DESC LIMIT 20
    """
    result = _run_pihole_query(sql)

    if not result or result.startswith("ERROR"):
        send_msg("❌ Failed to query tracker traffic")
        return

    msg = "🕵️ <b>Tracker Traffic (Last Hour)</b>\n\n"

    total = 0
    devices = set()
    for line in result.split('\n'):
        if '|' in line:
            parts = line.split('|')
            if len(parts) >= 3:
                ip, domain, count = parts[0], parts[1], int(parts[2])
                total += count
                devices.add(ip)
                short_ip = ip.split('.')[-1]
                d = domain[:30] + '..' if len(domain) > 32 else domain
                msg += f"📡 .{short_ip} → {d} ({count}×)\n"

    if total == 0:
        msg += "✅ No tracker traffic detected\n"
    else:
        msg += f"\n<b>Stats:</b> {total} queries from {len(devices)} devices"

    send_msg(msg)

