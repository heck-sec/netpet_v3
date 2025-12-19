#!/usr/bin/env python3
"""
NetPet BLE Monitor - Continuous BLE Device Detection
Scans for nearby Bluetooth LE devices and stores them in grimoire.db
CRITICAL: This service detects phones and other BLE devices near your location
"""
import os
import sys
import time
import asyncio
import sqlite3
from datetime import datetime
from pathlib import Path

sys.path.insert(0, '/opt/netpet')
DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')
LOG_FILE = '/opt/netpet/logs/ble_monitor.log'
SCAN_INTERVAL = 60  # Scan every 60 seconds
SCAN_DURATION = 10  # 10 second scan window

# BLE lock to prevent conflicts with stance_scanner
BLE_LOCK_FILE = Path("/tmp/netpet_ble.lock")


def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_msg = f"[{ts}] {msg}"
    print(log_msg)
    sys.stdout.flush()
    try:
        with open(LOG_FILE, 'a') as f:
            f.write(log_msg + '\n')
    except:
        pass


def is_random_mac(mac: str) -> bool:
    """Check if MAC is randomized (bit 1 of first octet set)"""
    try:
        first_byte = int(mac.split(':')[0], 16)
        return bool(first_byte & 0x02)
    except:
        return False


def get_device_type(name: str, is_random: bool) -> str:
    """Infer device type from name and MAC randomization"""
    if not name or name == '(unknown)':
        return 'phone' if is_random else None
    name_lower = name.lower()
    if any(x in name_lower for x in ['iphone', 'ipad', 'apple', 'airpods', 'watch']):
        return 'mobile'
    if any(x in name_lower for x in ['samsung', 'galaxy', 'pixel', 'oneplus', 'android']):
        return 'mobile'
    if any(x in name_lower for x in ['jbl', 'bose', 'sony', 'beats', 'headphone', 'speaker', 'buds']):
        return 'audio'
    if any(x in name_lower for x in ['tv', 'roku', 'firestick', 'chromecast']):
        return 'entertainment'
    if is_random:
        return 'phone'  # Random MACs are usually phones
    return None


def store_ble_device(mac: str, name: str, rssi: int):
    """Store BLE device in database"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        uid = mac.replace(':', '')[-4:].upper()
        # Use SQLite-compatible datetime format (space separator, not T)
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        is_random = is_random_mac(mac)
        device_type = get_device_type(name, is_random)
        
        # Check if device exists
        cursor.execute("SELECT id FROM devices WHERE UPPER(REPLACE(mac, ':', ''))=UPPER(REPLACE(?, ':', ''))", (mac,))
        row = cursor.fetchone()
        
        if row:
            # Update existing device
            cursor.execute("""
                UPDATE devices SET last_seen=?, signal_strength=?, protocol='ble', updated_at=?
                WHERE id=?
            """, (timestamp, rssi, timestamp, row[0]))
            device_id = row[0]
        else:
            # Insert new device (no created_at in schema)
            cursor.execute("""
                INSERT INTO devices (mac, uid, protocol, signal_strength, first_seen, last_seen, updated_at)
                VALUES (?, ?, 'ble', ?, ?, ?, ?)
            """, (mac, uid, rssi, timestamp, timestamp, timestamp))
            device_id = cursor.lastrowid
            
            # Insert classification if we have a type
            if device_type:
                cursor.execute("""
                    INSERT OR IGNORE INTO device_classifications (device_id, device_type, confidence, classified_by)
                    VALUES (?, ?, 0.3, 'ble_monitor')
                """, (device_id, device_type))
            
            # Insert trust record
            cursor.execute("INSERT OR IGNORE INTO device_trust (device_id) VALUES (?)", (device_id,))
            
            # Insert details with BLE-specific info
            cursor.execute("""
                INSERT OR IGNORE INTO device_details (device_id, hostname, custom_name)
                VALUES (?, ?, ?)
            """, (device_id, name if name else None, None))
            
            log(f"📱 NEW BLE DEVICE: {name or mac} [{uid}] RSSI:{rssi} {'[RANDOM]' if is_random else ''}")
        
        conn.commit()
        conn.close()
        return device_id
    except Exception as e:
        log(f"DB error: {e}")
        return None


async def ble_scan():
    """Perform BLE scan using bleak"""
    try:
        from bleak import BleakScanner
        
        BLE_LOCK_FILE.touch()
        try:
            devices = await BleakScanner.discover(timeout=SCAN_DURATION)
            log(f"🔵 BLE scan found {len(devices)} devices")
            
            for device in devices:
                rssi = getattr(device, 'rssi', -100) or -100
                store_ble_device(device.address, device.name, rssi)
            
            return len(devices)
        finally:
            BLE_LOCK_FILE.unlink(missing_ok=True)
    except Exception as e:
        log(f"BLE scan error: {e}")
        BLE_LOCK_FILE.unlink(missing_ok=True)
        return 0


def main():
    log("🔵 NetPet BLE Monitor starting...")
    log(f"   Scan interval: {SCAN_INTERVAL}s")
    log(f"   Scan duration: {SCAN_DURATION}s")
    
    scan_count = 0
    while True:
        try:
            count = asyncio.run(ble_scan())
            scan_count += 1
            log(f"💤 Sleeping {SCAN_INTERVAL}s until next BLE scan (#{scan_count} complete)")
            time.sleep(SCAN_INTERVAL)
        except KeyboardInterrupt:
            log("⚠️  Shutdown requested")
            break
        except Exception as e:
            log(f"Error: {e}")
            time.sleep(30)


if __name__ == "__main__":
    main()

