#!/usr/bin/env python3
"""
NetPet /home Command Handler
Home security dashboard and management
"""
import os
import sys
import sqlite3
from datetime import datetime, timedelta

sys.path.insert(0, '/opt/netpet')
DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')


def get_home_devices():
    """Get all devices currently at home (seen in last 10 min)"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT d.id, d.mac, d.uid, d.ip, d.vendor, d.first_seen, d.last_seen,
               dd.hostname, dd.custom_name,
               dc.device_type, dc.confidence,
               dt.trust_level
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_trust dt ON d.id = dt.device_id
        WHERE d.last_seen > datetime('now', '-10 minutes')
          AND (dc.device_type IS NULL OR dc.device_type != 'container')
        ORDER BY d.last_seen DESC
    """)
    
    devices = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    # Categorize
    personal = [d for d in devices if d.get('trust_level') == 'personal']
    known = [d for d in devices if d.get('trust_level') in ('friend', 'allowlist')]
    unknown = [d for d in devices if d.get('trust_level') not in ('personal', 'friend', 'allowlist', 'netpet') and d.get('device_type') != 'netpet']
    netpet_devs = [d for d in devices if d.get('trust_level') == 'netpet' or d.get('device_type') == 'netpet']
    
    return {
        'total': len(devices),
        'personal': personal,
        'known': known,
        'unknown': unknown,
        'netpet': netpet_devs
    }


def format_device(d):
    """Format device for display"""
    name = d.get('custom_name') or d.get('hostname') or d.get('vendor') or 'Unknown'
    return f"{name} [{d['uid']}]"


def handle_home_command(args):
    """Handle /home command"""
    if not args:
        return show_home_dashboard()
    
    subcmd = args[0].lower()
    if subcmd == 'history':
        hours = int(args[1]) if len(args) > 1 else 24
        return show_home_history(hours)
    elif subcmd == 'unknown':
        return show_unknown_devices()
    elif subcmd == 'arm':
        return arm_home()
    elif subcmd == 'disarm':
        return disarm_home()
    else:
        return show_home_dashboard()


def show_home_dashboard():
    """Main home security dashboard"""
    devices = get_home_devices()
    
    lines = ["🏠 <b>Home Security</b>", ""]
    
    # Summary
    lines.append(f"📊 <b>{devices['total']}</b> devices online")
    
    # Unknown - PRIORITY
    if devices['unknown']:
        lines.append("")
        lines.append(f"⚠️ <b>Unknown</b> ({len(devices['unknown'])})")
        for d in devices['unknown'][:5]:
            lines.append(f"   • {format_device(d)}")
        if len(devices['unknown']) > 5:
            lines.append(f"   ... +{len(devices['unknown'])-5} more")
    
    # Personal
    if devices['personal']:
        lines.append("")
        lines.append(f"👤 <b>Personal</b> ({len(devices['personal'])})")
        for d in devices['personal'][:5]:
            lines.append(f"   • {format_device(d)}")
    
    # Known
    if devices['known']:
        lines.append("")
        lines.append(f"✅ <b>Known</b> ({len(devices['known'])})")
    
    # NetPet
    if devices['netpet']:
        lines.append("")
        lines.append(f"🐾 <b>NetPet</b> ({len(devices['netpet'])})")
    
    lines.append("")
    lines.append("<code>/home history</code> - 24h activity")
    lines.append("<code>/home unknown</code> - unknown devices")
    
    return "\n".join(lines)


def show_unknown_devices():
    """Show all unknown devices with details"""
    devices = get_home_devices()
    unknown = devices['unknown']
    
    if not unknown:
        return "✅ No unknown devices at home"
    
    lines = [f"⚠️ <b>{len(unknown)} Unknown Devices</b>", ""]
    for d in unknown:
        lines.append(f"• <b>{format_device(d)}</b>")
        lines.append(f"  MAC: <code>{d['mac']}</code>")
        lines.append(f"  IP: {d['ip'] or 'N/A'}")
        lines.append(f"  First: {d['first_seen']}")
        lines.append("")
    
    return "\n".join(lines)


def show_home_history(hours: int = 24):
    """Show device activity history"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT d.uid, dd.custom_name, dd.hostname, d.vendor, d.first_seen
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE d.first_seen > datetime('now', ?)
        ORDER BY d.first_seen DESC
        LIMIT 20
    """, (f'-{hours} hours',))
    
    new_devices = cursor.fetchall()
    conn.close()
    
    lines = [f"📜 <b>Last {hours}h Activity</b>", ""]
    
    if new_devices:
        lines.append("<b>New Devices:</b>")
        for d in new_devices:
            name = d['custom_name'] or d['hostname'] or d['vendor'] or 'Unknown'
            lines.append(f"• {name} [{d['uid']}] - {d['first_seen']}")
    else:
        lines.append("No new devices in last {hours}h")
    
    return "\n".join(lines)


def arm_home():
    return "🔒 Home armed (not yet implemented)"


def disarm_home():
    return "🔓 Home disarmed (not yet implemented)"


def handle_home(args: list, send_msg, get_db) -> None:
    """Wrapper for standard command signature"""
    result = handle_home_command(args)
    send_msg(result)


if __name__ == '__main__':
    args = sys.argv[1:] if len(sys.argv) > 1 else []
    print(handle_home_command(args))
