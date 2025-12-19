#!/usr/bin/env python3
"""
NetPet Location Engine - Smart location awareness without constant GPS polling
Triggers: Network change, IP change, periodic GPS, manual set
"""
import subprocess
import sqlite3
import logging
import re
from datetime import datetime
from typing import Dict, Optional, List, Tuple
from pathlib import Path

logger = logging.getLogger('netpet.location')
DB_PATH = Path("/opt/netpet/db/grimoire.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_location_tables():
    """Ensure location tracking tables exist"""
    conn = get_db()
    conn.executescript("""
        -- NetPet's current state
        CREATE TABLE IF NOT EXISTS netpet_state (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        -- Device location history (seen across multiple locations)
        CREATE TABLE IF NOT EXISTS device_location_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id INTEGER,
            location_id TEXT,
            location_name TEXT,
            ssid TEXT,
            first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            signal_count INTEGER DEFAULT 1,
            UNIQUE(device_id, location_id)
        );
    """)
    conn.commit()
    conn.close()

def get_current_ssid() -> Optional[str]:
    """Get current WiFi SSID from system"""
    try:
        result = subprocess.run(['iwconfig'], capture_output=True, text=True, stderr=subprocess.STDOUT)
        match = re.search(r'ESSID:"([^"]+)"', result.stdout)
        if match:
            return match.group(1)
    except:
        pass
    return None

def get_current_gateway() -> Optional[str]:
    """Get current default gateway"""
    try:
        result = subprocess.run(['ip', 'route'], capture_output=True, text=True)
        match = re.search(r'default via (\S+)', result.stdout)
        if match:
            return match.group(1)
    except:
        pass
    return None

def set_state(key: str, value: str):
    """Update netpet_state"""
    conn = get_db()
    conn.execute("""
        INSERT OR REPLACE INTO netpet_state (key, value, updated_at)
        VALUES (?, ?, ?)
    """, (key, value, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_state(key: str) -> Optional[str]:
    """Get value from netpet_state"""
    conn = get_db()
    cursor = conn.execute("SELECT value FROM netpet_state WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    return row['value'] if row else None

def detect_location() -> Dict:
    """Detect current location from network/GPS context"""
    init_location_tables()
    
    result = {
        'location_id': None,
        'location_name': None,
        'ssid': None,
        'is_home': False,
        'is_known': False,
        'detection_method': None
    }
    
    # 1. Get current SSID
    ssid = get_current_ssid()
    result['ssid'] = ssid
    
    conn = get_db()
    
    # 2. Check if SSID matches a known network with location
    if ssid:
        cursor = conn.execute("""
            SELECT n.id, n.is_home_network, n.typical_location, pl.id as loc_id, pl.name as loc_name
            FROM networks n
            LEFT JOIN profile_locations pl ON n.typical_location = pl.name OR pl.primary_ssid = n.ssid
            WHERE n.ssid = ?
        """, (ssid,))
        row = cursor.fetchone()
        
        if row:
            result['is_known'] = True
            if row['is_home_network']:
                result['is_home'] = True
                result['location_name'] = 'home'
                result['detection_method'] = 'ssid_home'
            elif row['loc_name']:
                result['location_name'] = row['loc_name']
                result['location_id'] = row['loc_id']
                result['detection_method'] = 'ssid_location'
    
    # 3. Fallback: Check if we're on home subnet
    if not result['is_known']:
        gateway = get_current_gateway()
        if gateway and gateway.startswith('192.168.1.'):
            result['is_home'] = True
            result['location_name'] = 'home'
            result['detection_method'] = 'subnet'
    
    conn.close()
    
    # Update state
    set_state('current_ssid', ssid or '')
    set_state('current_location', result['location_name'] or 'unknown')
    set_state('user_is_home', '1' if result['is_home'] else '0')
    set_state('last_location_check', datetime.now().isoformat())
    
    return result

def get_current_location() -> Dict:
    """Get cached current location"""
    return {
        'location': get_state('current_location') or 'unknown',
        'ssid': get_state('current_ssid'),
        'is_home': get_state('user_is_home') == '1',
        'last_check': get_state('last_location_check')
    }

def record_device_at_location(device_id: int, location_name: str = None, ssid: str = None):
    """Record that a device was seen at a location"""
    if not location_name:
        loc = get_current_location()
        location_name = loc['location']
        ssid = loc['ssid']
    
    conn = get_db()
    conn.execute("""
        INSERT INTO device_location_history (device_id, location_name, ssid, last_seen_at, signal_count)
        VALUES (?, ?, ?, ?, 1)
        ON CONFLICT(device_id, location_id) DO UPDATE SET
            last_seen_at = excluded.last_seen_at,
            signal_count = signal_count + 1
    """, (device_id, location_name, ssid, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_devices_from_other_locations() -> List[Dict]:
    """Get devices that were discovered elsewhere but seen here now"""
    current_loc = get_state('current_location') or 'unknown'
    conn = get_db()
    # Placeholder - needs devices.discovered_location field
    conn.close()
    return []


# Location → Stance mapping (user can customize in DB later)
LOCATION_STANCE_MAP = {
    'home': 'ambient',      # Relaxed at home
    'work': 'attentive',    # Alert at work
    'mobile': 'vigilant',   # Careful when mobile
    'unknown': 'attentive', # Unknown = be alert
    'hostile': 'guardian',  # Enemy territory
}


def check_location_changed() -> Optional[Dict]:
    """
    Check if location changed since last check.
    Returns dict with old/new location if changed, None otherwise.
    """
    old_location = get_state('current_location')
    old_ssid = get_state('current_ssid')

    # Detect current
    new_loc = detect_location()

    if old_location != new_loc['location_name'] or old_ssid != new_loc['ssid']:
        return {
            'changed': True,
            'old_location': old_location,
            'new_location': new_loc['location_name'],
            'old_ssid': old_ssid,
            'new_ssid': new_loc['ssid'],
            'is_home': new_loc['is_home']
        }
    return None


def get_suggested_stance(location_name: str) -> str:
    """Get the suggested stance for a location"""
    return LOCATION_STANCE_MAP.get(location_name, 'attentive')


def on_location_change(change_info: Dict, notify_func=None) -> Dict:
    """
    Handle a location change - auto-adjust stance, notify user.

    Args:
        change_info: Dict from check_location_changed()
        notify_func: Optional callback to send notifications

    Returns:
        Dict with actions taken
    """
    actions = {'stance_changed': False, 'notifications': []}

    new_loc = change_info['new_location'] or 'unknown'
    old_loc = change_info['old_location'] or 'unknown'
    suggested_stance = get_suggested_stance(new_loc)

    # Check current stance
    conn = get_db()
    cursor = conn.execute("SELECT name FROM stances WHERE is_active = 1 LIMIT 1")
    row = cursor.fetchone()
    current_stance = row['name'] if row else 'ambient'

    # Build notification
    msg = f"📍 Location changed: {old_loc} → {new_loc}\n"
    if change_info['new_ssid']:
        msg += f"🌐 Network: {change_info['new_ssid']}\n"

    # Suggest stance change if different
    if current_stance != suggested_stance:
        msg += f"\n💡 Suggested stance: {suggested_stance}\n"
        msg += f"Current: {current_stance}\n"
        msg += f"Use /stance set {suggested_stance} to change"
        actions['suggested_stance'] = suggested_stance

    actions['notifications'].append(msg)

    # Auto-log the change
    logger.info(f"Location change detected: {old_loc} -> {new_loc}")

    conn.close()

    # Send notification if callback provided
    if notify_func and actions['notifications']:
        for n in actions['notifications']:
            try:
                notify_func(n)
            except:
                pass

    return actions


def monitor_location_changes(notify_func=None) -> Optional[Dict]:
    """
    Call this periodically to detect and handle location changes.
    Good for stance_scanner or cron.
    """
    change = check_location_changed()
    if change:
        return on_location_change(change, notify_func)
    return None
