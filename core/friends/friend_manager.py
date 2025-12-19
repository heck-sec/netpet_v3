"""
Friend Manager - CRUD operations for hardware friends

Friends are standalone devices with their own UI/brain:
- Flipper Zero 🐬
- Bruce (T-Embed) 🦈  
- HackRF PortaPack 📡
- YARD Stick One 🦆

NOT friends (they're tools/appendages):
- USB WiFi adapters
- BLE sniffers
- GPS dongles
"""
import sqlite3
import json
from datetime import datetime
from typing import Optional, Dict, List
import logging

logger = logging.getLogger(__name__)

DB_PATH = '/opt/netpet/db/grimoire.db'

# Default capabilities per friend type
FRIEND_CAPABILITIES = {
    'flipper': ['subghz', 'nfc', 'rfid', 'ir', 'ble', 'gpio', 'badusb'],
    'bruce': ['subghz', 'wifi', 'ir', 'ble'],
    'hackrf': ['spectrum', 'replay', '1mhz_6ghz'],
    'yardstick': ['subghz', '300_928mhz'],
    'ubertooth': ['ble_sniff', 'spectrum'],
    'portapack': ['spectrum', 'replay', 'gps', 'ais'],
}

def pair_friend(
    usb_serial: str,
    friend_type: str,
    usb_vendor_id: str,
    usb_product_id: str,
    friendly_name: str = None,
    emoji: str = None,
    profile_id: int = None,
    db_path: str = None
) -> Dict:
    """
    Register a new hardware friend.
    USB serial is the permanent anchor - it NEVER changes.
    """
    from core.identity.anchor_manager import create_anchor, generate_uid
    
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    cursor = conn.cursor()
    
    try:
        # Check if already registered
        cursor.execute('SELECT id, anchor_id FROM friends WHERE usb_serial = ?', (usb_serial,))
        existing = cursor.fetchone()
        
        if existing:
            # Update last activity
            cursor.execute('''
                UPDATE friends SET is_connected = 1, last_activity = ? WHERE id = ?
            ''', (datetime.now().isoformat(), existing[0]))
            conn.commit()
            
            uid = generate_uid(usb_serial)
            return {'status': 'already_paired', 'id': existing[0], 'uid': uid}
        
        # Create device anchor first (USB serial = permanent identity)
        name = friendly_name or f"{friend_type.title()}"
        friend_emoji = emoji or _get_default_emoji(friend_type)
        
        anchor_result = create_anchor(
            anchor_type='usb_serial',
            anchor_value=usb_serial,
            device_class='friend',
            friendly_name=name,
            emoji=friend_emoji,
            profile_id=profile_id,
            db_path=db
        )
        
        if anchor_result.get('status') == 'error':
            return anchor_result
        
        anchor_id = anchor_result['id']
        uid = anchor_result['uid']
        
        # Create friend record
        capabilities = json.dumps(FRIEND_CAPABILITIES.get(friend_type, ['serial']))
        
        cursor.execute('''
            INSERT INTO friends (
                anchor_id, usb_serial, usb_vendor_id, usb_product_id,
                friend_type, capabilities, is_connected, last_activity
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
        ''', (
            anchor_id, usb_serial, usb_vendor_id, usb_product_id,
            friend_type, capabilities, datetime.now().isoformat()
        ))
        
        conn.commit()
        
        return {
            'status': 'paired',
            'id': cursor.lastrowid,
            'uid': uid,
            'anchor_id': anchor_id,
            'friend_type': friend_type,
            'name': name,
            'emoji': friend_emoji,
        }
        
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to pair friend: {e}")
        return {'status': 'error', 'error': str(e)}
    finally:
        conn.close()

def _get_default_emoji(friend_type: str) -> str:
    """Get default emoji for friend type"""
    return {
        'flipper': '🐬',
        'bruce': '🦈',
        'hackrf': '📡',
        'yardstick': '🦆',
        'ubertooth': '🦷',
        'portapack': '📻',
    }.get(friend_type, '🔧')

def get_friends(connected_only: bool = False, db_path: str = None) -> List[Dict]:
    """Get all registered friends"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    query = '''
        SELECT f.*, a.uid, a.friendly_name, a.emoji, a.profile_id
        FROM friends f
        JOIN device_anchors a ON f.anchor_id = a.id
    '''
    if connected_only:
        query += ' WHERE f.is_connected = 1'
    query += ' ORDER BY f.last_activity DESC'
    
    cursor.execute(query)
    friends = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return friends

def get_friend_by_name(name: str, db_path: str = None) -> Optional[Dict]:
    """Get friend by name, UID, or friend_type"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute('''
        SELECT f.*, a.uid, a.friendly_name, a.emoji
        FROM friends f
        JOIN device_anchors a ON f.anchor_id = a.id
        WHERE LOWER(a.friendly_name) = LOWER(?)
           OR LOWER(a.uid) = LOWER(?)
           OR LOWER(f.friend_type) = LOWER(?)
    ''', (name, name, name))

    row = cursor.fetchone()
    conn.close()

    return dict(row) if row else None

def rename_friend(name: str, new_name: str, db_path: str = None) -> bool:
    """Rename a friend"""
    db = db_path or DB_PATH
    friend = get_friend_by_name(name, db)
    if not friend:
        return False

    conn = sqlite3.connect(db)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE device_anchors SET friendly_name = ? WHERE id = ?
    ''', (new_name, friend['anchor_id']))
    conn.commit()
    conn.close()
    return True

def set_friend_emoji(name: str, emoji: str, db_path: str = None) -> bool:
    """Set friend's emoji"""
    db = db_path or DB_PATH
    friend = get_friend_by_name(name, db)
    if not friend:
        return False

    conn = sqlite3.connect(db)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE device_anchors SET emoji = ? WHERE id = ?
    ''', (emoji, friend['anchor_id']))
    conn.commit()
    conn.close()
    return True

def update_friend_connection(usb_serial: str, is_connected: bool, serial_port: str = None, db_path: str = None) -> bool:
    """Update friend connection status"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    cursor = conn.cursor()

    try:
        updates = ['is_connected = ?', 'last_activity = ?']
        params = [1 if is_connected else 0, datetime.now().isoformat()]

        if serial_port:
            updates.append('serial_port = ?')
            params.append(serial_port)

        params.append(usb_serial)

        cursor.execute(f'''
            UPDATE friends SET {', '.join(updates)} WHERE usb_serial = ?
        ''', params)
        conn.commit()
        return cursor.rowcount > 0
    except Exception as e:
        logger.error(f"Failed to update friend connection: {e}")
        return False
    finally:
        conn.close()

def forget_friend(name: str, db_path: str = None) -> bool:
    """Remove a friend (but keep anchor for re-pairing)"""
    db = db_path or DB_PATH
    friend = get_friend_by_name(name, db)
    if not friend:
        return False

    conn = sqlite3.connect(db)
    cursor = conn.cursor()
    cursor.execute('DELETE FROM friends WHERE id = ?', (friend['id'],))
    conn.commit()
    conn.close()
    return True


# =============================================================================
# FRIEND DETECTION - USB + BLE + WiFi
# =============================================================================

def get_friend_identifiers(friend_id: int, db_path: str = None) -> List[Dict]:
    """Get all identifiers for a friend (USB serial, BLE MAC, WiFi MAC, etc.)"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute('''
        SELECT * FROM friend_identifiers WHERE friend_id = ?
    ''', (friend_id,))

    result = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return result


def add_friend_identifier(
    friend_id: int,
    identifier_type: str,  # 'usb_serial', 'ble_mac', 'wifi_mac', 'hostname'
    identifier_value: str,
    is_primary: bool = False,
    confidence: float = 1.0,
    notes: str = None,
    db_path: str = None
) -> Dict:
    """Add a new identifier to a friend (e.g., BLE MAC for wireless detection)"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    cursor = conn.cursor()

    try:
        cursor.execute('''
            INSERT INTO friend_identifiers (friend_id, identifier_type, identifier_value, is_primary, confidence, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(friend_id, identifier_type, identifier_value) DO UPDATE SET
                confidence = ?,
                notes = COALESCE(?, notes),
                last_seen = CURRENT_TIMESTAMP
        ''', (friend_id, identifier_type, identifier_value, is_primary, confidence, notes, confidence, notes))
        conn.commit()
        return {'status': 'added', 'id': cursor.lastrowid}
    except Exception as e:
        return {'status': 'error', 'error': str(e)}
    finally:
        conn.close()


def find_friend_by_identifier(identifier_value: str, db_path: str = None) -> Optional[Dict]:
    """Find a friend by ANY identifier (USB serial, BLE MAC, WiFi MAC)"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Normalize MAC addresses (uppercase, with colons)
    normalized = identifier_value.upper().replace('-', ':')

    cursor.execute('''
        SELECT f.*, a.uid, a.friendly_name, a.emoji, fi.identifier_type, fi.identifier_value
        FROM friends f
        JOIN device_anchors a ON f.anchor_id = a.id
        JOIN friend_identifiers fi ON f.id = fi.friend_id
        WHERE UPPER(fi.identifier_value) = ?
           OR UPPER(REPLACE(fi.identifier_value, ':', '')) = ?
           OR f.usb_serial = ?
    ''', (normalized, normalized.replace(':', ''), identifier_value))

    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def detect_friends_live(db_path: str = None) -> List[Dict]:
    """
    Detect all currently connected friends via:
    1. USB (check lsusb for known friend serials)
    2. BLE (scan for known BLE MACs) - requires hcitool
    3. WiFi (check for known WiFi MACs in recent scans)

    Returns list of friends with connection_type: 'usb', 'ble', 'wifi', or 'offline'
    """
    from core.identity.usb_identity import USBIdentity

    db = db_path or DB_PATH
    friends = get_friends(db_path=db)

    # Get all USB friends currently connected
    usb_devices = USBIdentity.find_friends()
    usb_serials = {d.get('serial') for d in usb_devices if d.get('serial')}

    # Check each friend's connection status
    result = []
    for friend in friends:
        friend_data = dict(friend)
        friend_data['connection_type'] = 'offline'
        friend_data['connection_icon'] = '⚫'

        # Check USB first (highest priority)
        if friend.get('usb_serial') in usb_serials:
            friend_data['connection_type'] = 'usb'
            friend_data['connection_icon'] = '🟢'
            friend_data['is_connected'] = True
        else:
            # Check other identifiers (BLE, WiFi)
            identifiers = get_friend_identifiers(friend['id'], db)
            for ident in identifiers:
                if ident['identifier_type'] == 'ble_mac':
                    # Check if BLE MAC was seen recently (would need BLE scan)
                    # For now, mark as potential
                    pass
                elif ident['identifier_type'] == 'wifi_mac':
                    # Check if WiFi MAC was seen recently
                    pass

            friend_data['is_connected'] = False

        result.append(friend_data)

    return result


def get_friends_with_status(db_path: str = None) -> List[Dict]:
    """
    Get all friends with current connection status.
    This is the main function for /friend list
    """
    return detect_friends_live(db_path)

