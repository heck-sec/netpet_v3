#!/usr/bin/env python3
"""
NetPet Trust System Commands

Implements 5-level trust hierarchy:
- TRUSTED: Your personal devices (iPhone, laptop, PS5)
- ADOPTED: NetPet swarm devices (Pi Zero, Le Potato)
- ALLOWED: Guest/neighbor devices, monitored but not trusted
- IGNORED: Infrastructure you don't care about (docker, router)
- BLOCKED: Malicious/suspicious devices
"""

import sqlite3
from datetime import datetime
from typing import Optional, List, Dict
from pathlib import Path

DB_PATH = Path("/opt/netpet/db/grimoire.db")


def get_connection():
    """Get database connection"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def resolve_device(identifier: str) -> Optional[Dict]:
    """Resolve UID or MAC to device"""
    conn = get_connection()
    
    try:
        # Try as UID (4 chars)
        if len(identifier) == 4:
            cursor = conn.execute("""
                SELECT id, uid, mac, vendor, hostname, trust_status, is_presence_indicator
                FROM devices WHERE LOWER(uid) = LOWER(?)
            """, (identifier,))
        else:
            # Try as MAC
            cursor = conn.execute("""
                SELECT id, uid, mac, vendor, hostname, trust_status, is_presence_indicator
                FROM devices WHERE UPPER(REPLACE(mac, ':', '')) = UPPER(REPLACE(?, ':', ''))
            """, (identifier,))
        
        row = cursor.fetchone()
        return dict(row) if row else None
        
    finally:
        conn.close()


def trust_device(uid: str, username: str = "phenomenaut", enable_presence: bool = False) -> str:
    """
    Mark device as TRUSTED (your personal device)
    
    Args:
        uid: Device UID or MAC
        username: User performing action
        enable_presence: Enable presence tracking (-p flag)
    
    Returns:
        Success message
    """
    device = resolve_device(uid)
    
    if not device:
        return f"❌ Device {uid} not found"
    
    conn = get_connection()
    
    try:
        # Update device
        conn.execute("""
            UPDATE devices
            SET trust_status = 'trusted',
                ownership = 'personal',
                is_presence_indicator = ?,
                trusted_at = CURRENT_TIMESTAMP,
                trusted_by = ?
            WHERE id = ?
        """, (1 if enable_presence else device['is_presence_indicator'], username, device['id']))
        
        # Log to trust_events
        conn.execute("""
            INSERT INTO trust_events (device_id, event_type, reason, performed_by)
            VALUES (?, 'trusted', ?, ?)
        """, (device['id'], f"Marked as trusted personal device{' with presence tracking' if enable_presence else ''}", username))
        
        conn.commit()
        
        presence_note = " 🏠 Presence tracking enabled" if enable_presence else ""
        return f"✅ Trusted device [{device['uid']}] {device['vendor']} {device['hostname']}{presence_note}"
        
    finally:
        conn.close()


def adopt_device(uid: str, username: str = "phenomenaut") -> str:
    """
    Mark device as ADOPTED (NetPet swarm member)
    
    Args:
        uid: Device UID or MAC
        username: User performing action
    
    Returns:
        Success message
    """
    device = resolve_device(uid)
    
    if not device:
        return f"❌ Device {uid} not found"
    
    conn = get_connection()
    
    try:
        # Update device
        conn.execute("""
            UPDATE devices
            SET trust_status = 'adopted',
                ownership = 'netpet',
                device_type = 'netpet',
                trusted_at = CURRENT_TIMESTAMP,
                trusted_by = ?
            WHERE id = ?
        """, (username, device['id']))
        
        # Log to trust_events
        conn.execute("""
            INSERT INTO trust_events (device_id, event_type, reason, performed_by)
            VALUES (?, 'adopted', 'Added to NetPet swarm', ?)
        """, (device['id'], username))
        
        conn.commit()
        
        return f"✅ Adopted device [{device['uid']}] into NetPet swarm 🤖"
        
    finally:
        conn.close()


def allow_device(uid: str, username: str = "phenomenaut") -> str:
    """
    Mark device as ALLOWED (guest/neighbor)
    
    Args:
        uid: Device UID or MAC
        username: User performing action
    
    Returns:
        Success message
    """
    device = resolve_device(uid)
    
    if not device:
        return f"❌ Device {uid} not found"
    
    conn = get_connection()
    
    try:
        # Update device
        conn.execute("""
            UPDATE devices
            SET trust_status = 'allowed',
                ownership = 'guest',
                is_presence_indicator = 0,
                trusted_at = CURRENT_TIMESTAMP,
                trusted_by = ?
            WHERE id = ?
        """, (username, device['id']))
        
        # Log to trust_events
        conn.execute("""
            INSERT INTO trust_events (device_id, event_type, reason, performed_by)
            VALUES (?, 'allowed', 'Marked as guest/neighbor device', ?)
        """, (device['id'], username))
        
        conn.commit()
        
        return f"✅ Allowed device [{device['uid']}] {device['vendor']} (monitored, no presence tracking)"

    finally:
        conn.close()


def ignore_device(uids: List[str], username: str = "phenomenaut") -> str:
    """
    Mark device(s) as IGNORED (infrastructure)

    Args:
        uids: List of device UIDs or MACs
        username: User performing action

    Returns:
        Success message
    """
    conn = get_connection()
    ignored_count = 0
    ignored_devices = []

    try:
        for uid in uids:
            device = resolve_device(uid)

            if not device:
                continue

            # Update device
            conn.execute("""
                UPDATE devices
                SET trust_status = 'ignored',
                    ownership = 'infrastructure',
                    is_presence_indicator = 0,
                    trusted_at = CURRENT_TIMESTAMP,
                    trusted_by = ?
                WHERE id = ?
            """, (username, device['id']))

            # Log to trust_events
            conn.execute("""
                INSERT INTO trust_events (device_id, event_type, reason, performed_by)
                VALUES (?, 'ignored', 'Marked as infrastructure (no monitoring)', ?)
            """, (device['id'], username))

            ignored_count += 1
            ignored_devices.append(device['uid'])

        conn.commit()

        if ignored_count == 0:
            return "❌ No devices found"
        elif ignored_count == 1:
            return f"✅ Ignored device [{ignored_devices[0]}] (no monitoring)"
        else:
            return f"✅ Ignored {ignored_count} devices: {', '.join(ignored_devices)}"

    finally:
        conn.close()


def block_device(uid: str, reason: str = None, deauth: bool = False, username: str = "phenomenaut") -> str:
    """
    Mark device as BLOCKED (malicious)

    Args:
        uid: Device UID or MAC
        reason: Reason for blocking
        deauth: Deauth from network
        username: User performing action

    Returns:
        Success message
    """
    device = resolve_device(uid)

    if not device:
        return f"❌ Device {uid} not found"

    conn = get_connection()

    try:
        # Update device
        conn.execute("""
            UPDATE devices
            SET trust_status = 'blocked',
                ownership = 'threat',
                is_presence_indicator = 0,
                risk_level = 'high',
                trusted_at = CURRENT_TIMESTAMP,
                trusted_by = ?
            WHERE id = ?
        """, (username, device['id']))

        # Log to trust_events
        block_reason = reason or "Marked as malicious/suspicious device"
        conn.execute("""
            INSERT INTO trust_events (device_id, event_type, reason, performed_by)
            VALUES (?, 'blocked', ?, ?)
        """, (device['id'], block_reason, username))

        conn.commit()

        message = f"🚫 Blocked device [{device['uid']}] {device['vendor']}"

        if deauth:
            # TODO: Implement deauth functionality
            message += "\n⚠️  Deauth not yet implemented"

        return message

    finally:
        conn.close()


def link_devices(identifier1: str, identifier2: str, username: str = "phenomenaut") -> str:
    """
    Manually link two MACs to same device

    Args:
        identifier1: First device UID or MAC
        identifier2: Second device UID or MAC
        username: User performing action

    Returns:
        Success message
    """
    from core.device_linker import DeviceLinker

    linker = DeviceLinker()
    success = linker.link_devices_manually(identifier1, identifier2, link_type='same_device')

    if success:
        return f"✅ Linked {identifier1} and {identifier2} as same device"
    else:
        return f"❌ Failed to link devices (not found or already linked)"


def auto_ignore_infrastructure():
    """Auto-ignore docker containers and virtual interfaces"""
    conn = get_connection()

    try:
        # Auto-ignore docker containers (MAC starts with 02:42:)
        cursor = conn.execute("""
            UPDATE devices
            SET trust_status = 'ignored',
                ownership = 'infrastructure'
            WHERE (mac LIKE '02:42:%' OR hostname LIKE 'docker-%')
            AND trust_status = 'unknown'
        """)

        docker_count = cursor.rowcount

        conn.commit()

        if docker_count > 0:
            print(f"🐳 Auto-ignored {docker_count} docker containers")

    finally:
        conn.close()


def auto_adopt_netpet_devices():
    """Auto-adopt NetPet devices"""
    conn = get_connection()

    try:
        # Auto-adopt devices with device_type containing 'netpet'
        cursor = conn.execute("""
            UPDATE devices
            SET trust_status = 'adopted',
                ownership = 'netpet'
            WHERE device_type LIKE '%netpet%'
            AND trust_status = 'unknown'
        """)

        netpet_count = cursor.rowcount

        conn.commit()

        if netpet_count > 0:
            print(f"🤖 Auto-adopted {netpet_count} NetPet devices")

    finally:
        conn.close()

