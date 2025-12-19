#!/usr/bin/env python3
"""
NetPet Visitor Tagging System
Tag devices with #cleaners #guest #maid etc for pattern learning
"""
import os
import sys
import sqlite3
from datetime import datetime
from typing import List, Dict, Optional

sys.path.insert(0, '/opt/netpet')
DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')


def ensure_visitor_tables():
    """Create visitor tables"""
    conn = sqlite3.connect(DB_PATH)
    
    # Visitor tags
    conn.execute("""
        CREATE TABLE IF NOT EXISTS visitor_tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tag_name TEXT UNIQUE NOT NULL,
            description TEXT,
            expected_frequency TEXT,
            color TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Device-tag associations
    conn.execute("""
        CREATE TABLE IF NOT EXISTS device_visitor_tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            tagged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            tagged_by TEXT,
            notes TEXT,
            UNIQUE(device_id, tag_id)
        )
    """)
    
    # Visit log - when tagged devices appear
    conn.execute("""
        CREATE TABLE IF NOT EXISTS visit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id INTEGER NOT NULL,
            tag_id INTEGER,
            arrived_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            departed_at TIMESTAMP,
            duration_minutes INTEGER
        )
    """)
    
    # Seed common tags
    conn.execute("INSERT OR IGNORE INTO visitor_tags (tag_name, description, expected_frequency) VALUES ('cleaners', 'Cleaning service', 'monthly')")
    conn.execute("INSERT OR IGNORE INTO visitor_tags (tag_name, description, expected_frequency) VALUES ('guest', 'Friends/Family', 'sporadic')")
    conn.execute("INSERT OR IGNORE INTO visitor_tags (tag_name, description, expected_frequency) VALUES ('maid', 'Individual cleaner', 'weekly')")
    conn.execute("INSERT OR IGNORE INTO visitor_tags (tag_name, description, expected_frequency) VALUES ('neighbor', 'Neighbor device', 'constant')")
    conn.execute("INSERT OR IGNORE INTO visitor_tags (tag_name, description, expected_frequency) VALUES ('delivery', 'Delivery driver', 'sporadic')")
    conn.execute("INSERT OR IGNORE INTO visitor_tags (tag_name, description, expected_frequency) VALUES ('contractor', 'Repair/service', 'rare')")
    
    conn.commit()
    conn.close()


def tag_device(device_uid: str, tag_name: str, notes: str = None) -> bool:
    """Tag a device with a visitor category"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get device ID
    cursor.execute("SELECT id FROM devices WHERE uid = ?", (device_uid.upper(),))
    device = cursor.fetchone()
    if not device:
        conn.close()
        return False
    
    # Get or create tag
    cursor.execute("SELECT id FROM visitor_tags WHERE tag_name = ?", (tag_name.lower(),))
    tag = cursor.fetchone()
    if not tag:
        cursor.execute("INSERT INTO visitor_tags (tag_name) VALUES (?)", (tag_name.lower(),))
        tag_id = cursor.lastrowid
    else:
        tag_id = tag[0]
    
    # Tag the device
    cursor.execute("""
        INSERT OR REPLACE INTO device_visitor_tags (device_id, tag_id, notes, tagged_at)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
    """, (device[0], tag_id, notes))
    
    conn.commit()
    conn.close()
    return True


def get_device_tags(device_uid: str) -> List[str]:
    """Get all tags for a device"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT vt.tag_name
        FROM device_visitor_tags dvt
        JOIN visitor_tags vt ON dvt.tag_id = vt.id
        JOIN devices d ON dvt.device_id = d.id
        WHERE d.uid = ?
    """, (device_uid.upper(),))
    
    tags = [row[0] for row in cursor.fetchall()]
    conn.close()
    return tags


def get_devices_by_tag(tag_name: str) -> List[Dict]:
    """Get all devices with a specific tag"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT d.uid, d.mac, dd.custom_name, dd.hostname, dvt.notes, dvt.tagged_at
        FROM device_visitor_tags dvt
        JOIN devices d ON dvt.device_id = d.id
        JOIN visitor_tags vt ON dvt.tag_id = vt.id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE vt.tag_name = ?
    """, (tag_name.lower(),))
    
    devices = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return devices


def log_visit(device_id: int, tag_id: int = None):
    """Log device arrival"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        INSERT INTO visit_log (device_id, tag_id)
        VALUES (?, ?)
    """, (device_id, tag_id))
    conn.commit()
    conn.close()


def get_visit_history(tag_name: str = None, days: int = 30) -> List[Dict]:
    """Get visit history"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    if tag_name:
        cursor.execute("""
            SELECT vl.arrived_at, d.uid, dd.custom_name, vt.tag_name
            FROM visit_log vl
            JOIN devices d ON vl.device_id = d.id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN visitor_tags vt ON vl.tag_id = vt.id
            WHERE vt.tag_name = ? AND vl.arrived_at > datetime('now', ?)
            ORDER BY vl.arrived_at DESC
        """, (tag_name.lower(), f'-{days} days'))
    else:
        cursor.execute("""
            SELECT vl.arrived_at, d.uid, dd.custom_name, vt.tag_name
            FROM visit_log vl
            JOIN devices d ON vl.device_id = d.id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN visitor_tags vt ON vl.tag_id = vt.id
            WHERE vl.arrived_at > datetime('now', ?)
            ORDER BY vl.arrived_at DESC
        """, (f'-{days} days',))
    
    visits = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return visits


def list_tags() -> List[Dict]:
    """List all visitor tags"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT vt.tag_name, vt.description, vt.expected_frequency,
               COUNT(dvt.id) as device_count
        FROM visitor_tags vt
        LEFT JOIN device_visitor_tags dvt ON vt.id = dvt.tag_id
        GROUP BY vt.id
    """)
    
    tags = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return tags


if __name__ == '__main__':
    ensure_visitor_tables()
    print("Tags:", list_tags())

