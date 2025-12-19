#!/usr/bin/env python3
"""
NetPet Signal Linker - Correlate WiFi + BLE + RF to same physical device
Auto-links signals when confidence is high enough
"""
import sqlite3
import logging
from datetime import datetime
from typing import Dict, Optional, List, Tuple
from pathlib import Path

logger = logging.getLogger('netpet.signal_linker')
DB_PATH = Path("/opt/netpet/db/grimoire.db")

# Correlation signals and their weights
CORRELATION_WEIGHTS = {
    'vendor_match': 0.3,        # Same vendor (Apple + Apple)
    'timing_match': 0.25,       # Appeared/disappeared together
    'signal_proximity': 0.2,    # Similar signal strength patterns
    'hostname_match': 0.4,      # Hostname matches device type
    'user_confirmed': 1.0,      # User said "these are same device"
    'oui_prefix_match': 0.15,   # First 6 chars of MAC similar
}

AUTO_LINK_THRESHOLD = 0.7  # Auto-link when confidence >= this


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_signal_tables():
    """Ensure signal linking tables exist"""
    conn = get_db()
    conn.executescript("""
        -- Device signals (multiple MACs per device)
        CREATE TABLE IF NOT EXISTS device_signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id INTEGER NOT NULL,
            signal_type TEXT NOT NULL,  -- 'wifi', 'ble', 'rf', 'zigbee', 'zwave'
            mac_or_id TEXT NOT NULL,    -- MAC address or RF identifier
            first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            link_confidence REAL DEFAULT 0.0,
            link_method TEXT,           -- How we linked this
            FOREIGN KEY (device_id) REFERENCES devices(id),
            UNIQUE(device_id, signal_type, mac_or_id)
        );
        
        -- Correlation candidates (pending links)
        CREATE TABLE IF NOT EXISTS signal_correlations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            signal1_type TEXT NOT NULL,
            signal1_mac TEXT NOT NULL,
            signal2_type TEXT NOT NULL,
            signal2_mac TEXT NOT NULL,
            correlation_score REAL DEFAULT 0.0,
            evidence TEXT,              -- JSON of why we think they're linked
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            reviewed BOOLEAN DEFAULT 0,
            linked BOOLEAN DEFAULT 0,
            UNIQUE(signal1_mac, signal2_mac)
        );
        
        CREATE INDEX IF NOT EXISTS idx_signals_device ON device_signals(device_id);
        CREATE INDEX IF NOT EXISTS idx_signals_mac ON device_signals(mac_or_id);
    """)
    conn.commit()
    conn.close()


def normalize_mac(mac: str) -> str:
    """Normalize MAC to uppercase with colons"""
    mac = mac.upper().replace('-', ':').replace('.', ':')
    if ':' not in mac and len(mac) == 12:
        mac = ':'.join(mac[i:i+2] for i in range(0, 12, 2))
    return mac


def get_device_by_signal(signal_type: str, mac_or_id: str) -> Optional[int]:
    """Find device_id from any signal type"""
    mac_or_id = normalize_mac(mac_or_id)
    conn = get_db()
    
    # Check device_signals table
    cursor = conn.execute("""
        SELECT device_id FROM device_signals 
        WHERE signal_type = ? AND mac_or_id = ?
    """, (signal_type, mac_or_id))
    row = cursor.fetchone()
    
    if row:
        conn.close()
        return row['device_id']
    
    # Fallback: check devices table directly (legacy)
    if signal_type in ('wifi', 'ble'):
        cursor = conn.execute("SELECT id FROM devices WHERE mac = ?", (mac_or_id,))
        row = cursor.fetchone()
        if row:
            conn.close()
            return row['id']
    
    conn.close()
    return None


def link_signal_to_device(device_id: int, signal_type: str, mac_or_id: str, 
                          confidence: float = 0.5, method: str = 'auto'):
    """Link a signal (MAC/ID) to a device"""
    init_signal_tables()
    mac_or_id = normalize_mac(mac_or_id)
    
    conn = get_db()
    conn.execute("""
        INSERT INTO device_signals (device_id, signal_type, mac_or_id, link_confidence, link_method, last_seen)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(device_id, signal_type, mac_or_id) DO UPDATE SET
            link_confidence = MAX(link_confidence, excluded.link_confidence),
            last_seen = excluded.last_seen
    """, (device_id, signal_type, mac_or_id, confidence, method, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    
    logger.info(f"Linked {signal_type}:{mac_or_id} to device {device_id} (conf={confidence})")


def get_all_device_signals(device_id: int) -> List[Dict]:
    """Get all signals linked to a device"""
    conn = get_db()
    cursor = conn.execute("""
        SELECT signal_type, mac_or_id, link_confidence, link_method, last_seen
        FROM device_signals WHERE device_id = ?
    """, (device_id,))
    signals = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return signals


def find_correlation_candidates() -> List[Dict]:
    """Find signals that might belong to the same device based on timing/vendor"""
    init_signal_tables()
    conn = get_db()
    
    # Find devices seen within 30 seconds of each other with matching vendors
    cursor = conn.execute("""
        SELECT 
            d1.mac as mac1, d1.protocol as type1, d1.vendor as vendor1, d1.last_seen as seen1,
            d2.mac as mac2, d2.protocol as type2, d2.vendor as vendor2, d2.last_seen as seen2
        FROM devices d1
        JOIN devices d2 ON d1.id < d2.id
        WHERE d1.vendor = d2.vendor
          AND d1.vendor IS NOT NULL
          AND d1.protocol != d2.protocol
          AND ABS(julianday(d1.last_seen) - julianday(d2.last_seen)) < 0.0003  -- ~30 seconds
        LIMIT 20
    """)
    candidates = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return candidates

