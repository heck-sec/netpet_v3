#!/usr/bin/env python3
"""
Centralized Device Query Helper

ALL device queries should use these functions to ensure correct JOINs.

Schema reminder:
- devices: mac, ip, vendor, uid, timestamps
- device_details: hostname, custom_name, model (JOIN on device_id)
- device_classifications: device_type, ownership, confidence (JOIN on device_id)
- device_trust: trust_level, pentest_allowed (JOIN on device_id)
"""

import sqlite3
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta

DB_PATH = '/opt/netpet/db/grimoire.db'

# Standard SELECT with all device info
DEVICE_SELECT = """
SELECT 
    d.id, d.mac, d.ip, d.vendor, d.uid, d.first_seen, d.last_seen,
    d.signal_strength, d.protocol, d.scan_count, d.is_presence_indicator,
    dd.hostname, dd.custom_name, dd.model, dd.label, dd.notes as detail_notes,
    dd.purpose, dd.oui, dd.location as detail_location,
    dc.device_type, dc.confidence, dc.ownership, dc.relationship,
    dc.classified_by, dc.notes as class_notes, dc.is_locked,
    dt.trust_level, dt.trust_status, dt.risk_level, dt.pentest_allowed
FROM devices d
LEFT JOIN device_details dd ON d.id = dd.device_id
LEFT JOIN device_classifications dc ON d.id = dc.device_id
LEFT JOIN device_trust dt ON d.id = dt.device_id
"""


def get_db():
    """Get database connection"""
    return sqlite3.connect(DB_PATH)


def dict_factory(cursor, row):
    """Convert row to dict"""
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


def get_all_devices(
    online_only: bool = False,
    offline_only: bool = False,
    ownership: str = None,
    device_type: str = None,
    exclude_containers: bool = True,
    limit: int = 100
) -> List[Dict]:
    """
    Get devices with all related info properly joined.
    
    Args:
        online_only: Only devices seen in last 10 minutes
        offline_only: Only devices NOT seen in last 10 minutes
        ownership: Filter by ownership (personal, work, friend, enemy)
        device_type: Filter by type (mobile, computer, iot, router, etc)
        exclude_containers: Hide docker/container devices (default True)
        limit: Max results
    """
    conn = get_db()
    conn.row_factory = dict_factory
    cursor = conn.cursor()
    
    where_clauses = []
    params = []
    
    # Online/offline filtering (10 min threshold)
    now = datetime.now()
    threshold = (now - timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')
    
    if online_only:
        where_clauses.append("d.last_seen >= ?")
        params.append(threshold)
    elif offline_only:
        where_clauses.append("(d.last_seen < ? OR d.last_seen IS NULL)")
        params.append(threshold)
    
    if ownership:
        where_clauses.append("dc.ownership = ?")
        params.append(ownership)
    
    if device_type:
        where_clauses.append("dc.device_type = ?")
        params.append(device_type)
    
    if exclude_containers:
        where_clauses.append("dc.device_type NOT IN ('container', 'virtual')")
    
    query = DEVICE_SELECT
    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)
    query += " ORDER BY d.last_seen DESC LIMIT ?"
    params.append(limit)
    
    cursor.execute(query, params)
    results = cursor.fetchall()
    conn.close()
    return results


def get_device_by_uid(uid: str) -> Optional[Dict]:
    """Get single device by 4-char UID (case insensitive)"""
    conn = get_db()
    conn.row_factory = dict_factory
    cursor = conn.cursor()
    
    query = DEVICE_SELECT + " WHERE UPPER(d.uid) = UPPER(?)"
    cursor.execute(query, (uid,))
    result = cursor.fetchone()
    conn.close()
    return result


def get_device_by_mac(mac: str) -> Optional[Dict]:
    """Get single device by MAC address"""
    conn = get_db()
    conn.row_factory = dict_factory
    cursor = conn.cursor()
    
    # Normalize MAC
    mac = mac.upper().replace('-', ':')
    query = DEVICE_SELECT + " WHERE UPPER(d.mac) = ?"
    cursor.execute(query, (mac,))
    result = cursor.fetchone()
    conn.close()
    return result


def search_devices(search: str, limit: int = 20) -> List[Dict]:
    """Search devices by hostname, custom_name, vendor, or MAC"""
    conn = get_db()
    conn.row_factory = dict_factory
    cursor = conn.cursor()
    
    search_pattern = f"%{search}%"
    query = DEVICE_SELECT + """
    WHERE dd.hostname LIKE ? 
       OR dd.custom_name LIKE ?
       OR d.vendor LIKE ?
       OR d.mac LIKE ?
       OR d.uid LIKE ?
    ORDER BY d.last_seen DESC LIMIT ?
    """
    cursor.execute(query, (search_pattern,) * 5 + (limit,))
    results = cursor.fetchall()
    conn.close()
    return results


def get_devices_by_type(device_type: str, limit: int = 50) -> List[Dict]:
    """Get all devices of a specific type"""
    return get_all_devices(device_type=device_type, limit=limit)


def get_display_name(device: Dict) -> str:
    """Get best display name for a device"""
    return (
        device.get('custom_name') or
        device.get('hostname') or
        device.get('model') or
        device.get('vendor') or
        'Unknown'
    )

