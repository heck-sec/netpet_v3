#!/usr/bin/env python3
"""
NetPet Baseline Learning System
Learns normal device patterns at home for anomaly detection
"""
import os
import sys
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Optional

sys.path.insert(0, '/opt/netpet')
DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')


def ensure_baseline_tables():
    """Create baseline tables if not exist"""
    conn = sqlite3.connect(DB_PATH)
    
    # Device activity patterns
    conn.execute("""
        CREATE TABLE IF NOT EXISTS device_patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id INTEGER NOT NULL,
            day_of_week INTEGER,
            hour_of_day INTEGER,
            avg_duration_minutes REAL,
            frequency INTEGER DEFAULT 0,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(device_id, day_of_week, hour_of_day)
        )
    """)
    
    # Baseline snapshots - what "normal" looks like
    conn.execute("""
        CREATE TABLE IF NOT EXISTS baseline_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            location_id TEXT,
            device_count INTEGER,
            personal_count INTEGER,
            known_count INTEGER,
            unknown_count INTEGER,
            devices_json TEXT
        )
    """)
    
    # Anomaly log
    conn.execute("""
        CREATE TABLE IF NOT EXISTS anomaly_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            anomaly_type TEXT,
            severity TEXT,
            device_id INTEGER,
            description TEXT,
            acknowledged INTEGER DEFAULT 0
        )
    """)
    
    conn.commit()
    conn.close()


def record_device_activity(device_id: int):
    """Record device activity for pattern learning"""
    conn = sqlite3.connect(DB_PATH)
    now = datetime.now()
    dow = now.weekday()
    hour = now.hour
    
    conn.execute("""
        INSERT INTO device_patterns (device_id, day_of_week, hour_of_day, frequency)
        VALUES (?, ?, ?, 1)
        ON CONFLICT(device_id, day_of_week, hour_of_day)
        DO UPDATE SET frequency = frequency + 1, last_updated = CURRENT_TIMESTAMP
    """, (device_id, dow, hour))
    
    conn.commit()
    conn.close()


def take_baseline_snapshot(location_id: str = 'home') -> Dict:
    """Capture current state as baseline reference"""
    import json
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Get devices seen in last 10 min
    cursor.execute("""
        SELECT d.id, d.uid, d.mac, dd.custom_name, dc.device_type, dt.trust_level
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_trust dt ON d.id = dt.device_id
        WHERE d.last_seen > datetime('now', '-10 minutes')
    """)
    
    devices = [dict(row) for row in cursor.fetchall()]
    
    personal = [d for d in devices if d.get('trust_level') == 'personal']
    known = [d for d in devices if d.get('trust_level') in ('friend', 'allowlist')]
    unknown = [d for d in devices if d.get('trust_level') not in ('personal', 'friend', 'allowlist', 'netpet')]
    
    # Save snapshot
    cursor.execute("""
        INSERT INTO baseline_snapshots 
        (location_id, device_count, personal_count, known_count, unknown_count, devices_json)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (location_id, len(devices), len(personal), len(known), len(unknown), 
          json.dumps([d['uid'] for d in devices])))
    
    conn.commit()
    conn.close()
    
    return {
        'total': len(devices),
        'personal': len(personal),
        'known': len(known),
        'unknown': len(unknown)
    }


def get_baseline_average(location_id: str = 'home', days: int = 7) -> Dict:
    """Get average baseline over last N days"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT 
            AVG(device_count) as avg_devices,
            AVG(personal_count) as avg_personal,
            AVG(known_count) as avg_known,
            AVG(unknown_count) as avg_unknown,
            COUNT(*) as samples
        FROM baseline_snapshots
        WHERE location_id = ?
        AND timestamp > datetime('now', ?)
    """, (location_id, f'-{days} days'))
    
    row = cursor.fetchone()
    conn.close()
    
    if row and row[4] > 0:
        return {
            'avg_devices': row[0] or 0,
            'avg_personal': row[1] or 0,
            'avg_known': row[2] or 0,
            'avg_unknown': row[3] or 0,
            'samples': row[4]
        }
    return {'avg_devices': 0, 'avg_personal': 0, 'avg_known': 0, 'avg_unknown': 0, 'samples': 0}


def detect_anomalies(current: Dict, baseline: Dict) -> List[Dict]:
    """Compare current state to baseline, return anomalies"""
    anomalies = []
    
    if baseline['samples'] < 10:
        return []  # Not enough data
    
    # Too many unknown devices
    if current['unknown'] > baseline['avg_unknown'] * 2 + 2:
        anomalies.append({
            'type': 'unknown_spike',
            'severity': 'high',
            'desc': f"Unknown devices: {current['unknown']} (baseline: {baseline['avg_unknown']:.1f})"
        })
    
    # Missing personal devices during expected hours
    if current['personal'] < baseline['avg_personal'] * 0.5 and baseline['avg_personal'] > 1:
        anomalies.append({
            'type': 'personal_missing',
            'severity': 'medium',
            'desc': f"Personal devices: {current['personal']} (expected: {baseline['avg_personal']:.1f})"
        })
    
    return anomalies


def log_anomaly(anomaly_type: str, severity: str, description: str, device_id: int = None):
    """Log an anomaly"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        INSERT INTO anomaly_log (anomaly_type, severity, device_id, description)
        VALUES (?, ?, ?, ?)
    """, (anomaly_type, severity, device_id, description))
    conn.commit()
    conn.close()


if __name__ == '__main__':
    ensure_baseline_tables()
    snapshot = take_baseline_snapshot()
    print(f"Snapshot: {snapshot}")
    baseline = get_baseline_average()
    print(f"Baseline avg: {baseline}")

