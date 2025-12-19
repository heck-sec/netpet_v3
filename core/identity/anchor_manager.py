"""
Anchor Manager - CRUD operations for device anchors

The anchor is the permanent identity. MAC/IP are just attributes.
"""
import sqlite3
import hashlib
from datetime import datetime
from typing import Optional, Dict, List
import logging

logger = logging.getLogger(__name__)

DB_PATH = '/opt/netpet/db/grimoire.db'

def generate_uid(value: str) -> str:
    """Generate 4-char UID from any unique value"""
    return hashlib.md5(value.encode()).hexdigest()[:4].upper()

def create_anchor(
    anchor_type: str,
    anchor_value: str,
    device_class: str = 'unknown',
    friendly_name: str = None,
    emoji: str = None,
    profile_id: int = None,
    db_path: str = None
) -> Dict:
    """
    Create a new device anchor.
    
    anchor_type: 'usb_serial', 'ble_irk', 'composite', 'user_assigned'
    anchor_value: The actual anchor (serial number, fingerprint hash, etc.)
    """
    db = db_path or DB_PATH
    uid = generate_uid(anchor_value)
    
    conn = sqlite3.connect(db)
    cursor = conn.cursor()
    
    try:
        # Check if anchor already exists
        cursor.execute('SELECT id, uid FROM device_anchors WHERE anchor_value = ?', (anchor_value,))
        existing = cursor.fetchone()
        if existing:
            return {'status': 'exists', 'id': existing[0], 'uid': existing[1]}
        
        cursor.execute('''
            INSERT INTO device_anchors 
            (uid, anchor_type, anchor_value, device_class, friendly_name, emoji, profile_id, last_seen)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (uid, anchor_type, anchor_value, device_class, friendly_name, emoji, profile_id, datetime.now().isoformat()))
        
        anchor_id = cursor.lastrowid
        conn.commit()
        
        return {
            'status': 'created',
            'id': anchor_id,
            'uid': uid,
            'anchor_type': anchor_type,
            'anchor_value': anchor_value,
        }
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to create anchor: {e}")
        return {'status': 'error', 'error': str(e)}
    finally:
        conn.close()

def get_anchor_by_uid(uid: str, db_path: str = None) -> Optional[Dict]:
    """Get anchor by its 4-char UID"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM device_anchors WHERE uid = ?', (uid.upper(),))
    row = cursor.fetchone()
    conn.close()
    
    return dict(row) if row else None

def get_anchor_by_identifier(identifier_type: str, identifier_value: str, db_path: str = None) -> Optional[Dict]:
    """Get anchor by a linked identifier (MAC, IP, hostname, etc.)"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT a.* FROM device_anchors a
        JOIN device_identifiers di ON di.anchor_id = a.id
        WHERE di.identifier_type = ? AND LOWER(di.identifier_value) = LOWER(?)
    ''', (identifier_type, identifier_value))
    
    row = cursor.fetchone()
    conn.close()
    
    return dict(row) if row else None

def link_identifier_to_anchor(
    anchor_id: int,
    identifier_type: str,
    identifier_value: str,
    linked_by: str = 'auto',
    confidence: float = 0.8,
    db_path: str = None
) -> bool:
    """Link an identifier (MAC, IP, hostname) to an anchor"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT INTO device_identifiers 
            (anchor_id, identifier_type, identifier_value, linked_by, confidence, first_seen, last_seen)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(identifier_type, identifier_value) 
            DO UPDATE SET anchor_id = ?, last_seen = ?, seen_count = seen_count + 1
        ''', (
            anchor_id, identifier_type, identifier_value.upper(), linked_by, confidence,
            datetime.now().isoformat(), datetime.now().isoformat(),
            anchor_id, datetime.now().isoformat()
        ))
        conn.commit()
        return True
    except Exception as e:
        logger.error(f"Failed to link identifier: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()

def resolve_device_identity(mac: str = None, ip: str = None, hostname: str = None, db_path: str = None) -> Optional[Dict]:
    """
    Try to resolve a device to its anchor using any available identifier.
    Returns the anchor if found, None otherwise.
    """
    db = db_path or DB_PATH
    
    # Try each identifier in order of reliability
    for id_type, id_value in [('mac', mac), ('ip', ip), ('hostname', hostname)]:
        if id_value:
            anchor = get_anchor_by_identifier(id_type, id_value, db)
            if anchor:
                return anchor
    
    return None

def get_all_anchors(profile_id: int = None, device_class: str = None, db_path: str = None) -> List[Dict]:
    """Get all anchors, optionally filtered"""
    db = db_path or DB_PATH
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    query = 'SELECT * FROM device_anchors WHERE 1=1'
    params = []
    
    if profile_id:
        query += ' AND profile_id = ?'
        params.append(profile_id)
    if device_class:
        query += ' AND device_class = ?'
        params.append(device_class)
    
    query += ' ORDER BY last_seen DESC'
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    
    return [dict(row) for row in rows]

