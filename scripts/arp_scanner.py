#!/usr/bin/env python3
"""
NetPet ARP Scanner
Discovers ALL devices on local network and auto-fingerprints them

Uses:
- DeviceResolver for device identity (new/existing detection, MAC linking)
- classification_writer for safe classification writes (respects locks)
"""

import subprocess
import re
import sys
import sqlite3
from datetime import datetime

sys.path.insert(0, '/opt/netpet')
from core.oui_manager import OUIManager
from core.device_classifier import DeviceClassifier
from core.identity.device_resolver import resolve_device
from core.classification_writer import write_classification

DB_PATH = "/opt/netpet/db/grimoire.db"

def run_arp_scan():
    """
    Run arp-scan and return list of devices

    Returns:
        [{'ip': '192.168.1.100', 'mac': 'AA:BB:CC:DD:EE:FF', 'vendor': 'Apple Inc.'}, ...]
    """
    try:
        # Run WITHOUT --quiet to get vendor names
        result = subprocess.run(
            ['sudo', 'arp-scan', '--localnet'],
            capture_output=True,
            text=True,
            timeout=10
        )

        devices = []
        for line in result.stdout.split('\n'):
            # Parse: 192.168.1.100	aa:bb:cc:dd:ee:ff	Apple Inc.
            # OR:    192.168.1.100	aa:bb:cc:dd:ee:ff (no vendor)
            match = re.match(r'(\d+\.\d+\.\d+\.\d+)\s+([0-9a-f:]+)(?:\s+(.*))?', line, re.IGNORECASE)
            if match:
                ip, mac, vendor = match.groups()
                devices.append({
                    'ip': ip,
                    'mac': mac.upper(),
                    'vendor': vendor.strip() if vendor and vendor.strip() else 'Unknown'
                })

        return devices
    except Exception as e:
        print(f"❌ ARP scan failed: {e}")
        return []

def update_device_database(devices):
    """
    Update database with discovered devices.

    Uses DeviceResolver for identity and classification_writer for safe writes.
    """
    oui = OUIManager()
    classifier = DeviceClassifier()

    # Import vendor resolver for smart vendor lookup
    try:
        from core.vendor_resolver import resolve_vendor
        has_vendor_resolver = True
    except ImportError:
        has_vendor_resolver = False

    new_count = 0
    updated_count = 0

    for device in devices:
        mac = device['mac']
        ip = device['ip']
        vendor = device['vendor']

        # Enhance vendor using vendor_resolver
        if not vendor or vendor == 'Unknown' or vendor.startswith('(Unknown'):
            if has_vendor_resolver:
                resolved_vendor, _ = resolve_vendor(mac)
                vendor = resolved_vendor
            else:
                vendor = oui.lookup(mac)

        # Get classification candidates
        candidates = classifier.classify_multi(mac=mac, ip=ip, vendor=vendor)
        best_type = candidates[0]['type'] if candidates else None
        best_confidence = candidates[0]['confidence'] if candidates else 0.0

        # Use DeviceResolver - handles new vs existing, MAC linking, profile assignment
        device_id, is_new = resolve_device(
            mac=mac,
            ip=ip,
            vendor=vendor,
            protocol='WiFi'
        )

        uid = mac.replace(':', '')[-4:].upper()

        if is_new:
            new_count += 1
            # Initialize related tables for new devices
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("INSERT OR IGNORE INTO device_details (device_id) VALUES (?)", (device_id,))
            cursor.execute("INSERT OR IGNORE INTO device_trust (device_id) VALUES (?)", (device_id,))
            cursor.execute("INSERT OR IGNORE INTO device_game_stats (device_id) VALUES (?)", (device_id,))
            conn.commit()
            conn.close()
            print(f"🆕 New device [{uid}]: {vendor or 'Unknown'}")
        else:
            updated_count += 1

        # Write classification via classification_writer (respects locks, blocks 'unknown')
        if best_type and best_type.lower() != 'unknown':
            write_classification(
                device_id=device_id,
                device_type=best_type,
                confidence=best_confidence,
                source='arp_scanner'
            )

    print(f"\n✅ Scanned {len(devices)} devices ({new_count} new, {updated_count} updated)")

if __name__ == "__main__":
    print("🔍 Starting ARP scan...")
    devices = run_arp_scan()
    
    if devices:
        print(f"📡 Found {len(devices)} devices")
        update_device_database(devices)
    else:
        print("❌ No devices found")

