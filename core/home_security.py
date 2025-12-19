#!/usr/bin/env python3
"""
NetPet Home Security Module
- Home location management
- Device presence tracking
- Security mode (armed/disarmed)
- Activity history
"""
import os
import sqlite3
import json
from datetime import datetime, timedelta

DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')


def get_home_location(profile_id: int = None) -> dict:
    """Get home location for profile"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    if profile_id:
        cursor.execute("""
            SELECT * FROM profile_locations 
            WHERE location_type='home' AND profile_id=?
        """, (profile_id,))
    else:
        cursor.execute("""
            SELECT * FROM profile_locations 
            WHERE location_type='home' LIMIT 1
        """)
    
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_devices_at_home() -> dict:
    """Get all devices currently at home (seen in last 10 min on home network)"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Get home SSID
    home = get_home_location()
    if not home:
        return {'error': 'No home location configured'}
    
    # Devices seen recently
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
        ORDER BY d.last_seen DESC
    """)
    
    devices = [dict(row) for row in cursor.fetchall()]
    
    # Categorize
    personal = [d for d in devices if d.get('trust_level') == 'personal']
    known = [d for d in devices if d.get('trust_level') in ('friend', 'allowlist')]
    unknown = [d for d in devices if d.get('trust_level') not in ('personal', 'friend', 'allowlist', 'netpet') and d.get('device_type') != 'netpet']
    netpet = [d for d in devices if d.get('trust_level') == 'netpet' or d.get('device_type') == 'netpet']
    
    conn.close()
    return {
        'total': len(devices),
        'personal': personal,
        'known': known,
        'unknown': unknown,
        'netpet': netpet,
        'home_ssid': home.get('primary_ssid')
    }


def get_home_activity(hours: int = 24) -> list:
    """Get device activity at home for the last N hours"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT d.uid, d.mac, dd.custom_name, dd.hostname, d.vendor,
               dc.device_type, dt.trust_level,
               d.first_seen, d.last_seen,
               COUNT(s.id) as sighting_count
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_trust dt ON d.id = dt.device_id
        LEFT JOIN sightings s ON d.id = s.device_id 
            AND s.timestamp > datetime('now', ?)
        WHERE d.last_seen > datetime('now', ?)
           OR d.first_seen > datetime('now', ?)
        GROUP BY d.id
        ORDER BY d.last_seen DESC
    """, (f'-{hours} hours', f'-{hours} hours', f'-{hours} hours'))
    
    activity = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return activity


def format_home_dashboard() -> str:
    """Format home security dashboard for Telegram"""
    devices = get_devices_at_home()
    
    if 'error' in devices:
        return f"❌ {devices['error']}"
    
    lines = ["🏠 <b>Home Security Dashboard</b>", ""]
    
    # Summary
    lines.append(f"📡 Network: <code>{devices['home_ssid']}</code>")
    lines.append(f"📊 {devices['total']} devices online")
    lines.append("")
    
    # Unknown devices - MOST IMPORTANT
    if devices['unknown']:
        lines.append("⚠️ <b>UNKNOWN DEVICES</b>")
        for d in devices['unknown'][:5]:
            name = d.get('custom_name') or d.get('hostname') or d.get('vendor') or 'Unknown'
            lines.append(f"  • {name} [{d['uid']}]")
        lines.append("")
    
    # Personal devices
    if devices['personal']:
        lines.append(f"👤 <b>Personal</b> ({len(devices['personal'])})")
        for d in devices['personal'][:5]:
            name = d.get('custom_name') or d.get('hostname') or d.get('vendor') or 'Unknown'
            lines.append(f"  • {name}")
        lines.append("")
    
    # Known devices
    if devices['known']:
        lines.append(f"✅ <b>Known</b> ({len(devices['known'])})")
    
    # NetPet devices
    if devices['netpet']:
        lines.append(f"🐾 <b>NetPet</b> ({len(devices['netpet'])})")
    
    return "\n".join(lines)

