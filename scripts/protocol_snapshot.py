#!/usr/bin/env python3
"""
NetPet Multi-Protocol Snapshot
Captures device signatures across all available protocols
"""
import os
import sys
import json
import sqlite3
import subprocess
from datetime import datetime
from typing import Dict, List

sys.path.insert(0, '/opt/netpet')
DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')
SNAPSHOT_DIR = '/opt/netpet/data/snapshots'


def ensure_snapshot_table():
    """Create snapshots table if not exists"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS protocol_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            protocol TEXT NOT NULL,
            device_count INTEGER,
            devices_json TEXT,
            duration_seconds REAL,
            notes TEXT
        )
    """)
    conn.commit()
    conn.close()


def wifi_snapshot() -> Dict:
    """Capture WiFi devices"""
    try:
        result = subprocess.run(
            ['sudo', 'arp-scan', '--localnet', '--plain'],
            capture_output=True, text=True, timeout=30
        )
        lines = [l for l in result.stdout.strip().split('\n') if l and '\t' in l]
        devices = []
        for line in lines:
            parts = line.split('\t')
            if len(parts) >= 2:
                devices.append({'mac': parts[1], 'ip': parts[0], 'vendor': parts[2] if len(parts) > 2 else ''})
        return {'protocol': 'wifi', 'count': len(devices), 'devices': devices}
    except Exception as e:
        return {'protocol': 'wifi', 'error': str(e)}


def ble_snapshot() -> Dict:
    """Capture BLE devices (quick scan)"""
    try:
        result = subprocess.run(
            ['timeout', '10', 'hcitool', 'lescan', '--duplicates'],
            capture_output=True, text=True, timeout=15
        )
        # Parse BLE scan output
        devices = []
        seen = set()
        for line in result.stdout.split('\n'):
            if ':' in line and len(line) > 17:
                parts = line.strip().split(' ', 1)
                mac = parts[0]
                if mac not in seen and ':' in mac:
                    seen.add(mac)
                    name = parts[1] if len(parts) > 1 else 'Unknown'
                    devices.append({'mac': mac, 'name': name})
        return {'protocol': 'ble', 'count': len(devices), 'devices': devices}
    except Exception as e:
        return {'protocol': 'ble', 'error': str(e)}


def save_snapshot(protocol: str, data: Dict):
    """Save snapshot to database"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        INSERT INTO protocol_snapshots (protocol, device_count, devices_json)
        VALUES (?, ?, ?)
    """, (protocol, data.get('count', 0), json.dumps(data.get('devices', []))))
    conn.commit()
    conn.close()


def take_full_snapshot() -> Dict:
    """Take snapshot of all available protocols"""
    ensure_snapshot_table()
    results = {}
    
    print("📡 Taking WiFi snapshot...")
    wifi = wifi_snapshot()
    results['wifi'] = wifi
    if 'error' not in wifi:
        save_snapshot('wifi', wifi)
        print(f"   Found {wifi['count']} devices")
    
    print("📶 Taking BLE snapshot...")
    ble = ble_snapshot()
    results['ble'] = ble
    if 'error' not in ble:
        save_snapshot('ble', ble)
        print(f"   Found {ble['count']} devices")
    
    return results


def get_snapshot_summary() -> str:
    """Get summary of recent snapshots"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT protocol, MAX(timestamp) as last_snapshot, 
               AVG(device_count) as avg_devices,
               COUNT(*) as total_snapshots
        FROM protocol_snapshots
        GROUP BY protocol
    """)
    
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        return "No snapshots yet"
    
    lines = ["📸 <b>Snapshot Summary</b>", ""]
    for r in rows:
        lines.append(f"<b>{r['protocol'].upper()}</b>")
        lines.append(f"  Last: {r['last_snapshot']}")
        lines.append(f"  Avg devices: {r['avg_devices']:.0f}")
        lines.append(f"  Total snapshots: {r['total_snapshots']}")
        lines.append("")
    
    return "\n".join(lines)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'summary':
        print(get_snapshot_summary())
    else:
        results = take_full_snapshot()
        print(f"\n✅ Snapshot complete: {json.dumps(results, indent=2)}")

