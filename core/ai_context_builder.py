#!/usr/bin/env python3
"""
NetPet AI Context Builder
Aggregates all context (devices, networks, scans, location, lunar) for AI analysis
Supports learning loop: classifications get fed back to improve future suggestions
"""
import sqlite3
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from pathlib import Path

logger = logging.getLogger('netpet.ai_context')
DB_PATH = Path("/opt/netpet/db/grimoire.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def build_device_context(limit: int = 20) -> str:
    """Build device inventory context for AI"""
    conn = get_db()
    cursor = conn.execute("""
        SELECT d.uid, d.mac, d.ip, d.hostname, d.vendor,
               dc.device_type, dc.custom_name, dc.confidence,
               dt.trust_level,
               d.last_seen
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_trust dt ON d.id = dt.device_id
        ORDER BY d.last_seen DESC
        LIMIT ?
    """, (limit,))
    
    devices = []
    for row in cursor.fetchall():
        devices.append({
            'uid': row['uid'],
            'ip': row['ip'],
            'name': row['custom_name'] or row['hostname'] or row['vendor'] or 'unknown',
            'type': row['device_type'] or 'unclassified',
            'trust': row['trust_level'] or 5,
            'confidence': row['confidence'] or 0,
            'last_seen': row['last_seen']
        })
    conn.close()
    
    # Summarize by type
    by_type = {}
    for d in devices:
        t = d['type']
        by_type[t] = by_type.get(t, 0) + 1
    
    summary = f"DEVICE INVENTORY ({len(devices)} recent):\n"
    for dtype, count in sorted(by_type.items(), key=lambda x: -x[1]):
        summary += f"- {dtype}: {count}\n"
    
    unclassified = [d for d in devices if d['type'] == 'unclassified']
    if unclassified:
        summary += f"\nUNCLASSIFIED DEVICES ({len(unclassified)}):\n"
        for d in unclassified[:5]:
            summary += f"- {d['uid']}: {d['name']} @ {d['ip']}\n"
    
    return summary

def build_network_context() -> str:
    """Build network context for AI"""
    conn = get_db()
    cursor = conn.execute("""
        SELECT name, ssid, network_type, is_home_network, trust_level
        FROM networks ORDER BY last_seen DESC LIMIT 10
    """)
    
    networks = cursor.fetchall()
    conn.close()
    
    summary = "NETWORK STATUS:\n"
    home_net = next((n for n in networks if n['is_home_network']), None)
    if home_net:
        summary += f"- Home Network: {home_net['ssid']} ({home_net['network_type']})\n"
    
    summary += f"- Known networks: {len(networks)}\n"
    return summary

def build_location_context() -> str:
    """Build location context for AI"""
    try:
        from core.location_engine import get_current_location
        loc = get_current_location()
        return f"LOCATION: {loc['location']} (SSID: {loc['ssid']}, Home: {loc['is_home']})\n"
    except:
        return "LOCATION: Unknown\n"

def build_scan_context(scan_type: str = None, device_uid: str = None) -> str:
    """Build recent scan results context"""
    # TODO: Pull from scan_results table or recent investigation data
    return ""

def build_learning_context() -> str:
    """Build context about what the AI has learned from classifications"""
    conn = get_db()
    
    # Get recent classifications with high confidence
    cursor = conn.execute("""
        SELECT device_type, vendor, COUNT(*) as count, AVG(confidence) as avg_conf
        FROM device_classifications dc
        JOIN devices d ON dc.device_id = d.id
        WHERE dc.confidence > 0.7
        GROUP BY device_type, vendor
        HAVING count > 1
        ORDER BY count DESC LIMIT 10
    """)
    
    patterns = cursor.fetchall()
    conn.close()
    
    if not patterns:
        return ""
    
    summary = "LEARNED PATTERNS (from your classifications):\n"
    for p in patterns:
        summary += f"- {p['vendor']} devices are usually {p['device_type']} ({p['count']} seen, {p['avg_conf']:.0%} confidence)\n"
    return summary

def build_full_context(
    include_devices: bool = True,
    include_networks: bool = True,
    include_location: bool = True,
    include_lunar: bool = True,
    include_learning: bool = True,
    device_uid: str = None,
    scan_data: str = None
) -> str:
    """Build complete context for AI analysis"""
    
    parts = []
    
    if include_location:
        parts.append(build_location_context())
    
    if include_networks:
        parts.append(build_network_context())
    
    if include_devices:
        parts.append(build_device_context())
    
    if include_learning:
        learning = build_learning_context()
        if learning:
            parts.append(learning)
    
    if include_lunar:
        try:
            from scripts.ai_command import get_lunar_context
            parts.append(get_lunar_context())
        except:
            pass
    
    if scan_data:
        parts.append(f"SCAN DATA:\n{scan_data}\n")
    
    return "\n".join(parts)

def record_ai_classification(
    device_uid: str,
    suggested_type: str,
    user_accepted: bool,
    corrected_type: str = None
):
    """Record AI classification suggestion and user response for learning"""
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ai_learning_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_uid TEXT,
            suggested_type TEXT,
            user_accepted BOOLEAN,
            corrected_type TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        INSERT INTO ai_learning_log (device_uid, suggested_type, user_accepted, corrected_type)
        VALUES (?, ?, ?, ?)
    """, (device_uid, suggested_type, user_accepted, corrected_type))
    conn.commit()
    conn.close()

