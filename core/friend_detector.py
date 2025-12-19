#!/usr/bin/env python3
"""
NetPet Friend Detector - Detect wireless friends (Flipper Zero, Bruce, etc)

Friends are standalone devices with their own UI/brain that NetPet can
collaborate with wirelessly (BLE, Meshtastic, etc).

Key insight: These devices have UNIQUE BLE service UUIDs that identify them
regardless of MAC randomization.
"""

import asyncio
import sqlite3
import json
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass

try:
    from bleak import BleakScanner
    HAS_BLEAK = True
except ImportError:
    HAS_BLEAK = False

DB_PATH = '/opt/netpet/db/grimoire.db'

# Known friend BLE signatures
# These UUIDs are unique to each device type and don't change with MAC
FRIEND_BLE_SIGNATURES = {
    'flipper_zero': {
        'name_patterns': ['Flipper', 'flipper'],
        'service_uuids': [
            '00003082-0000-1000-8000-00805f9b34fb',  # Flipper Serial Service
            '00003081-0000-1000-8000-00805f9b34fb',  # Flipper RPC
        ],
        'type': 'friend',
        'protocols': ['subghz', 'ir', 'nfc', 'rfid', 'ble'],
        'icon': '🐬',
    },
    'bruce_lilygo': {
        'name_patterns': ['Bruce', 'BRUCE', 'T-Embed'],
        'service_uuids': [
            '6e400001-b5a3-f393-e0a9-e50e24dcca9e',  # Nordic UART (common for ESP32)
        ],
        'manufacturer_data': {0x02e5: b''},  # Espressif
        'type': 'friend',
        'protocols': ['subghz', 'ir', 'wifi', 'ble'],
        'icon': '🦇',
    },
    'meshtastic': {
        'name_patterns': ['Meshtastic', 'T-Echo', 'T-Beam', 'Heltec'],
        'service_uuids': [
            '6ba1b218-15a8-461f-9fa8-5dcae273eafd',  # Meshtastic service
        ],
        'type': 'friend',
        'protocols': ['lora', 'mesh'],
        'icon': '📡',
    },
    'hackrf_portapack': {
        'name_patterns': ['PortaPack', 'HackRF'],
        'service_uuids': [],  # Usually USB only
        'type': 'friend',
        'protocols': ['sdr', 'subghz'],
        'icon': '📻',
    },
}


@dataclass
class DetectedFriend:
    """A detected friend device"""
    key: str  # e.g., 'flipper_zero'
    name: str  # BLE advertised name
    address: str  # BLE MAC (may be random)
    rssi: int
    protocols: List[str]
    icon: str
    confidence: float  # 0.0 - 1.0


async def scan_for_friends(duration: float = 5.0) -> List[DetectedFriend]:
    """Scan for friend devices via BLE"""
    if not HAS_BLEAK:
        return []
    
    friends = []
    devices = await BleakScanner.discover(timeout=duration, return_adv=True)
    
    for device, adv in devices.values():
        friend = identify_friend(device.name, device.address, adv.rssi, adv.service_uuids)
        if friend:
            friends.append(friend)
    
    return friends


def identify_friend(name: str, address: str, rssi: int, service_uuids: List[str]) -> Optional[DetectedFriend]:
    """Identify if a BLE device is a known friend"""
    if not name:
        return None
    
    for key, sig in FRIEND_BLE_SIGNATURES.items():
        confidence = 0.0
        
        # Check name patterns
        for pattern in sig['name_patterns']:
            if pattern.lower() in name.lower():
                confidence += 0.5
                break
        
        # Check service UUIDs (strong indicator)
        for uuid in sig['service_uuids']:
            if uuid in service_uuids:
                confidence += 0.4
                break
        
        if confidence >= 0.5:
            return DetectedFriend(
                key=key,
                name=name,
                address=address,
                rssi=rssi,
                protocols=sig['protocols'],
                icon=sig['icon'],
                confidence=min(confidence, 1.0)
            )
    
    return None


def register_friend(friend: DetectedFriend, device_id: str) -> bool:
    """Register a detected friend in the database"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    # Check if already registered (by key, not address due to MAC randomization)
    cur.execute("""
        SELECT id FROM netpet_hardware 
        WHERE device_id = ? AND short_name = ?
    """, (device_id, friend.key))
    
    existing = cur.fetchone()
    now = datetime.now().isoformat()
    
    if existing:
        cur.execute("""
            UPDATE netpet_hardware 
            SET status = 'active', last_seen = ?, name = ?
            WHERE id = ?
        """, (now, friend.name, existing[0]))
    else:
        cur.execute("""
            INSERT INTO netpet_hardware 
            (device_id, usb_id, name, short_name, protocol, capabilities, status, first_seen, last_seen)
            VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)
        """, (device_id, f"ble:{friend.address}", friend.name, friend.key, 
              'ble', json.dumps(friend.protocols), now, now))
    
    conn.commit()
    conn.close()
    return True


# CLI testing
if __name__ == "__main__":
    print("🔍 Scanning for friends...")
    friends = asyncio.run(scan_for_friends(10.0))
    
    if friends:
        for f in friends:
            print(f"{f.icon} {f.name} ({f.key}) - {f.rssi}dBm - {f.confidence:.0%}")
    else:
        print("No friends found. Make sure Flipper/Bruce BLE is discoverable.")

