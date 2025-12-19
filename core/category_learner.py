#!/usr/bin/env python3
"""
Category Learner - Self-learning device classification system

Flow:
1. Seed categories exist with initial patterns (drone, phone, tracker, etc.)
2. User classifies device → system extracts patterns
3. Patterns get confidence scores based on how many devices match
4. System auto-detects new devices using learned patterns
5. Works across /devices <category> and /target <category> find

Tables:
- device_categories: category definitions (builtin vs user-created)
- category_patterns: learned patterns per category
"""

import sqlite3
import json
import logging
import re
from typing import Dict, List, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

# Minimum samples before user-created category becomes "real"
MIN_SAMPLES_FOR_CATEGORY = 3

# Pattern types and their base weights
PATTERN_WEIGHTS = {
    'vendor': 0.25,        # Exact vendor match (e.g., "DJI")
    'vendor_keyword': 0.20, # Vendor contains keyword (e.g., "apple" in "Apple, Inc")
    'oui_prefix': 0.30,    # MAC prefix match (most reliable)
    'hostname_pattern': 0.25,  # Hostname wildcard (e.g., "*heltec*")
    'ble_name_pattern': 0.20,  # BLE name wildcard
    'ssid_pattern': 0.15,  # WiFi SSID pattern
    'port_signature': 0.10, # Open ports (e.g., 554 = RTSP camera)
}


def init_tables(conn: sqlite3.Connection) -> None:
    """Create category learning tables if they don't exist"""
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS device_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,          -- 'meshtastic', 'drone', etc.
            display_name TEXT,                  -- '📡 Meshtastic'
            is_builtin INTEGER DEFAULT 0,       -- 1 = seed, 0 = user-created
            min_samples INTEGER DEFAULT 3,      -- samples needed before auto-detect
            sample_count INTEGER DEFAULT 0,     -- how many devices user labeled
            description TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now'))
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS category_patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL,
            pattern_type TEXT NOT NULL,         -- 'vendor', 'oui_prefix', 'hostname_pattern', etc.
            pattern_value TEXT NOT NULL,        -- 'Espressif', '9C:13:9E', '*heltec*'
            confidence REAL DEFAULT 0.5,        -- learned weight (0.0 - 1.0)
            hit_count INTEGER DEFAULT 0,        -- times this pattern matched correctly
            miss_count INTEGER DEFAULT 0,       -- times pattern matched wrong category
            source TEXT DEFAULT 'learned',      -- 'seed' or 'learned'
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (category_id) REFERENCES device_categories(id),
            UNIQUE(category_id, pattern_type, pattern_value)
        )
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_patterns_category ON category_patterns(category_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_patterns_type ON category_patterns(pattern_type)")

    conn.commit()


def seed_builtin_categories(conn: sqlite3.Connection) -> None:
    """Seed initial categories with known patterns"""
    cursor = conn.cursor()

    SEED_CATEGORIES = {
        'drone': {
            'display': '🛸 Drone',
            'patterns': [
                ('oui_prefix', '60:60:1F'),  # DJI
                ('oui_prefix', '34:D2:62'),  # DJI
                ('vendor_keyword', 'dji'),
                ('vendor_keyword', 'parrot'),
                ('vendor_keyword', 'skydio'),
                ('hostname_pattern', '*mavic*'),
                ('hostname_pattern', '*phantom*'),
                ('ssid_pattern', 'DJI*'),
            ]
        },
        'phone': {
            'display': '📱 Phone',
            'patterns': [
                ('vendor_keyword', 'apple'),
                ('vendor_keyword', 'samsung'),
                ('vendor_keyword', 'google'),
                ('vendor_keyword', 'oneplus'),
                ('hostname_pattern', '*iphone*'),
                ('hostname_pattern', '*galaxy*'),
                ('hostname_pattern', '*pixel*'),
                ('ble_name_pattern', 'iPhone*'),
            ]
        },
        'tracker': {
            'display': '📍 Tracker',
            'patterns': [
                ('ble_name_pattern', 'AirTag*'),
                ('ble_name_pattern', 'Tile*'),
                ('ble_name_pattern', 'SmartTag*'),
                ('hostname_pattern', '*airtag*'),
            ]
        },
        'camera': {
            'display': '📷 Camera',
            'patterns': [
                ('vendor_keyword', 'wyze'),
                ('vendor_keyword', 'ring'),
                ('vendor_keyword', 'nest'),
                ('vendor_keyword', 'hikvision'),
                ('vendor_keyword', 'reolink'),
                ('hostname_pattern', '*cam*'),
                ('port_signature', '554'),  # RTSP
                ('port_signature', '8554'),
            ]
        },
        'meshtastic': {
            'display': '📡 Meshtastic',
            'patterns': [
                ('vendor_keyword', 'espressif'),
                ('vendor_keyword', 'heltec'),
                ('oui_prefix', '9C:13:9E'),  # Heltec
                ('hostname_pattern', '*heltec*'),
                ('hostname_pattern', '*meshtastic*'),
                ('hostname_pattern', '*lora*'),
                ('ble_name_pattern', 'Meshtastic*'),
            ]
        },
        'router': {
            'display': '🌐 Router',
            'patterns': [
                ('vendor_keyword', 'netgear'),
                ('vendor_keyword', 'tp-link'),
                ('vendor_keyword', 'asus'),
                ('vendor_keyword', 'linksys'),
                ('vendor_keyword', 'ubiquiti'),
                ('port_signature', '53'),  # DNS
                ('port_signature', '80'),
                ('port_signature', '443'),
            ]
        },
        'iot': {
            'display': '🔌 IoT',
            'patterns': [
                ('vendor_keyword', 'espressif'),
                ('vendor_keyword', 'tuya'),
                ('vendor_keyword', 'shenzhen'),
                ('vendor_keyword', 'smartthings'),
                ('hostname_pattern', '*esp*'),
                ('hostname_pattern', '*tasmota*'),
            ]
        },
    }

    for name, data in SEED_CATEGORIES.items():
        # Insert category
        cursor.execute("""
            INSERT OR IGNORE INTO device_categories (name, display_name, is_builtin, min_samples)
            VALUES (?, ?, 1, 0)
        """, (name, data['display']))

        # Get category ID
        cursor.execute("SELECT id FROM device_categories WHERE name = ?", (name,))
        row = cursor.fetchone()
        if row:
            cat_id = row[0]
            for pattern_type, pattern_value in data['patterns']:
                cursor.execute("""
                    INSERT OR IGNORE INTO category_patterns
                    (category_id, pattern_type, pattern_value, confidence, source)
                    VALUES (?, ?, ?, 0.7, 'seed')
                """, (cat_id, pattern_type, pattern_value))

    conn.commit()
    logger.info(f"Seeded {len(SEED_CATEGORIES)} builtin categories")


def get_all_categories(conn: sqlite3.Connection, include_inactive: bool = False) -> List[Dict]:
    """Get all categories that are active (builtin or have enough samples)"""
    cursor = conn.cursor()

    if include_inactive:
        cursor.execute("""
            SELECT id, name, display_name, is_builtin, min_samples, sample_count, description
            FROM device_categories ORDER BY is_builtin DESC, name
        """)
    else:
        # Only categories that are builtin OR have enough samples
        cursor.execute("""
            SELECT id, name, display_name, is_builtin, min_samples, sample_count, description
            FROM device_categories
            WHERE is_builtin = 1 OR sample_count >= min_samples
            ORDER BY is_builtin DESC, name
        """)

    return [
        {
            'id': row[0], 'name': row[1], 'display_name': row[2],
            'is_builtin': bool(row[3]), 'min_samples': row[4],
            'sample_count': row[5], 'description': row[6]
        }
        for row in cursor.fetchall()
    ]


def get_category_by_name(conn: sqlite3.Connection, name: str) -> Optional[Dict]:
    """Get a category by name (case-insensitive)"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, name, display_name, is_builtin, min_samples, sample_count
        FROM device_categories WHERE LOWER(name) = LOWER(?)
    """, (name,))
    row = cursor.fetchone()
    if row:
        return {
            'id': row[0], 'name': row[1], 'display_name': row[2],
            'is_builtin': bool(row[3]), 'min_samples': row[4], 'sample_count': row[5]
        }
    return None


def learn_from_classification(conn: sqlite3.Connection, device: Dict, category_name: str) -> Dict:
    """
    Extract patterns from a classified device and add to category.

    Called when user does /classify <uid> <type>
    Returns dict with patterns learned.
    """
    cursor = conn.cursor()

    # Get or create category
    cat = get_category_by_name(conn, category_name)
    if not cat:
        # User creating new category
        cursor.execute("""
            INSERT INTO device_categories (name, display_name, is_builtin, min_samples)
            VALUES (?, ?, 0, ?)
        """, (category_name.lower(), f"🏷️ {category_name.title()}", MIN_SAMPLES_FOR_CATEGORY))
        conn.commit()
        cat = get_category_by_name(conn, category_name)

    cat_id = cat['id']
    patterns_learned = []

    # Extract patterns from device
    vendor = device.get('vendor', '').lower()
    hostname = device.get('hostname', '').lower()
    mac = device.get('mac', '')
    custom_name = device.get('custom_name', '').lower()

    # Learn vendor keyword if meaningful
    if vendor and len(vendor) > 2 and vendor not in ['unknown', 'private']:
        # Extract first word of vendor as keyword
        vendor_keyword = vendor.split()[0] if ' ' in vendor else vendor
        if len(vendor_keyword) >= 3:
            _add_or_update_pattern(cursor, cat_id, 'vendor_keyword', vendor_keyword)
            patterns_learned.append(f"vendor_keyword: {vendor_keyword}")

    # Learn OUI prefix (first 3 octets)
    if mac and ':' in mac:
        oui = ':'.join(mac.split(':')[:3]).upper()
        if oui and not oui.startswith('00:00:00'):
            _add_or_update_pattern(cursor, cat_id, 'oui_prefix', oui)
            patterns_learned.append(f"oui_prefix: {oui}")

    # Learn hostname pattern if meaningful
    if hostname and len(hostname) > 2 and hostname not in ['unknown', 'localhost']:
        # Create wildcard pattern from hostname
        pattern = f"*{hostname}*"
        _add_or_update_pattern(cursor, cat_id, 'hostname_pattern', pattern)
        patterns_learned.append(f"hostname_pattern: {pattern}")

    # Increment sample count
    cursor.execute("""
        UPDATE device_categories
        SET sample_count = sample_count + 1, updated_at = datetime('now')
        WHERE id = ?
    """, (cat_id,))

    conn.commit()

    return {
        'category': category_name,
        'patterns_learned': patterns_learned,
        'sample_count': cat['sample_count'] + 1,
        'min_samples': cat['min_samples'],
        'is_active': cat['is_builtin'] or (cat['sample_count'] + 1 >= cat['min_samples'])
    }


def _add_or_update_pattern(cursor, cat_id: int, pattern_type: str, pattern_value: str) -> None:
    """Add new pattern or increase confidence if exists"""
    cursor.execute("""
        INSERT INTO category_patterns (category_id, pattern_type, pattern_value, confidence, hit_count, source)
        VALUES (?, ?, ?, 0.5, 1, 'learned')
        ON CONFLICT(category_id, pattern_type, pattern_value) DO UPDATE SET
            hit_count = hit_count + 1,
            confidence = MIN(0.95, confidence + 0.05),
            updated_at = datetime('now')
    """, (cat_id, pattern_type, pattern_value.lower()))



def match_device_to_categories(conn: sqlite3.Connection, device: Dict) -> List[Tuple[str, float]]:
    """
    Match a device against all category patterns.

    Returns list of (category_name, confidence_score) sorted by score descending.
    Used by /devices <category> and /target <category> find
    """
    cursor = conn.cursor()

    # Get device attributes for matching
    vendor = (device.get('vendor') or '').lower()
    hostname = (device.get('hostname') or '').lower()
    model = (device.get('model') or '').lower()
    custom_name = (device.get('custom_name') or '').lower()
    # Use best available name for hostname matching
    best_name = custom_name or model or hostname
    mac = (device.get('mac') or '').upper()
    oui = ':'.join(mac.split(':')[:3]) if mac and ':' in mac else ''

    # Get all active categories with their patterns
    cursor.execute("""
        SELECT c.id, c.name, c.display_name, c.is_builtin, c.min_samples, c.sample_count,
               p.pattern_type, p.pattern_value, p.confidence
        FROM device_categories c
        JOIN category_patterns p ON c.id = p.category_id
        WHERE c.is_builtin = 1 OR c.sample_count >= c.min_samples
    """)

    # Calculate scores per category
    category_scores = {}  # name -> {'score': float, 'matches': []}

    for row in cursor.fetchall():
        cat_name = row[1]
        pattern_type = row[6]
        pattern_value = row[7].lower()
        pattern_confidence = row[8]

        if cat_name not in category_scores:
            category_scores[cat_name] = {'score': 0.0, 'matches': [], 'display': row[2]}

        matched = False
        base_weight = PATTERN_WEIGHTS.get(pattern_type, 0.1)

        # Check pattern match
        if pattern_type == 'vendor_keyword':
            if pattern_value in vendor:
                matched = True
        elif pattern_type == 'oui_prefix':
            if oui and pattern_value.upper() == oui:
                matched = True
        elif pattern_type == 'hostname_pattern':
            # Check hostname, model, and custom_name
            if best_name and _wildcard_match(pattern_value, best_name):
                matched = True
        elif pattern_type == 'vendor':
            if vendor == pattern_value:
                matched = True
        elif pattern_type in ('ssid_pattern', 'ble_name_pattern'):
            # These need BLE/WiFi scan data, check hostname as fallback
            if hostname and _wildcard_match(pattern_value, hostname):
                matched = True
        elif pattern_type == 'port_signature':
            # Would need port scan data
            pass

        if matched:
            score_add = base_weight * pattern_confidence
            category_scores[cat_name]['score'] += score_add
            category_scores[cat_name]['matches'].append(pattern_type)

    # Sort by score and return
    results = [
        (name, data['score'], data['display'], data['matches'])
        for name, data in category_scores.items()
        if data['score'] > 0.1  # Minimum threshold
    ]
    results.sort(key=lambda x: x[1], reverse=True)

    return results


def _wildcard_match(pattern: str, text: str) -> bool:
    """Simple wildcard matching (* = any chars)"""
    import fnmatch
    return fnmatch.fnmatch(text.lower(), pattern.lower())


def get_devices_by_category(conn: sqlite3.Connection, category_name: str) -> List[Dict]:
    """
    Get all devices that match a category's patterns.

    This is the unified function for /devices <category> and /target <category> find
    """
    cursor = conn.cursor()

    # First check if category exists and is active
    cat = get_category_by_name(conn, category_name)
    if not cat:
        return []

    if not cat['is_builtin'] and cat['sample_count'] < cat['min_samples']:
        return []  # Category not active yet

    # Get all devices
    cursor.execute("""
        SELECT d.id, d.mac, d.ip, d.uid, d.vendor, d.last_seen,
               dd.hostname, dd.custom_name, dd.model,
               dc.device_type, dc.ownership
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
    """)

    devices = []
    for row in cursor.fetchall():
        device = {
            'id': row[0], 'mac': row[1], 'ip': row[2], 'uid': row[3],
            'vendor': row[4], 'last_seen': row[5], 'hostname': row[6],
            'custom_name': row[7], 'model': row[8], 'device_type': row[9],
            'ownership': row[10]
        }

        # Check if device matches this category
        matches = match_device_to_categories(conn, device)
        for match_cat, score, display, patterns in matches:
            if match_cat.lower() == category_name.lower() and score > 0.15:
                device['match_score'] = score
                device['match_patterns'] = patterns
                devices.append(device)
                break

    # Sort by match score
    devices.sort(key=lambda x: x.get('match_score', 0), reverse=True)
    return devices


def suggest_category(conn: sqlite3.Connection, device: Dict) -> Optional[Tuple[str, float, str]]:
    """
    Suggest the best category for an unclassified device.

    Returns (category_name, confidence, display_name) or None
    """
    matches = match_device_to_categories(conn, device)
    if matches and matches[0][1] > 0.3:  # Minimum confidence
        return (matches[0][0], matches[0][1], matches[0][2])
    return None


def get_category_patterns(conn: sqlite3.Connection, category_id: int) -> List[Dict]:
    """Get all patterns for a category"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pattern_type, pattern_value, confidence, hit_count, miss_count, source
        FROM category_patterns
        WHERE category_id = ?
        ORDER BY confidence DESC, hit_count DESC
    """, (category_id,))

    return [
        {
            'pattern_type': row[0],
            'pattern_value': row[1],
            'confidence': row[2],
            'hit_count': row[3],
            'miss_count': row[4],
            'source': row[5]
        }
        for row in cursor.fetchall()
    ]


def create_user_category(conn: sqlite3.Connection, name: str, display_name: str = None) -> bool:
    """Create a new user-defined category"""
    cursor = conn.cursor()

    # Check if exists
    cursor.execute("SELECT id FROM device_categories WHERE LOWER(name) = LOWER(?)", (name,))
    if cursor.fetchone():
        return False

    # Create with emoji prefix
    if not display_name:
        display_name = f"🏷️ {name.title()}"

    cursor.execute("""
        INSERT INTO device_categories (name, display_name, is_builtin, min_samples, sample_count)
        VALUES (?, ?, 0, ?, 0)
    """, (name.lower(), display_name, MIN_SAMPLES_FOR_CATEGORY))

    conn.commit()
    return True


def delete_user_category(conn: sqlite3.Connection, name: str) -> str:
    """
    Delete a user-created category (not builtins).

    Returns: 'deleted', 'builtin', or 'not_found'
    """
    cursor = conn.cursor()

    # Check if exists and is not builtin
    cursor.execute("""
        SELECT id, is_builtin FROM device_categories WHERE LOWER(name) = LOWER(?)
    """, (name,))
    row = cursor.fetchone()

    if not row:
        return 'not_found'

    if row[1]:  # is_builtin
        return 'builtin'

    category_id = row[0]

    # Delete patterns first
    cursor.execute("DELETE FROM category_patterns WHERE category_id = ?", (category_id,))

    # Delete category
    cursor.execute("DELETE FROM device_categories WHERE id = ?", (category_id,))

    conn.commit()
    return 'deleted'
