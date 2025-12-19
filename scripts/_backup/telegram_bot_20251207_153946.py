#!/usr/bin/env python3
"""
NetPet Telegram Bot V5 - Extended with AI Assistant
Automatically adapts commands based on detected hardware capabilities
Includes AI assistant, profile management, and intelligent journaling
"""

import os
import sys
import sqlite3
import json
import subprocess
from datetime import datetime
from typing import List, Dict, Optional
import requests

# Import modular system
sys.path.insert(0, os.path.dirname(__file__))
try:
    from hardware_detector import (
        determine_capabilities, 
        load_capabilities, 
        save_capabilities,
        get_telegram_status
    )
    from module_loader import (
        load_modules,
        CommandRouter,
        generate_telegram_help,
        get_system_status
    )
    MODULAR_SYSTEM_AVAILABLE = True
except ImportError:
    print("⚠️  Modular system not found, running in legacy mode")
    MODULAR_SYSTEM_AVAILABLE = False

# Import NetPet core modules
sys.path.insert(0, '/opt/netpet')
try:
    from core.registry import DeviceRegistry
    from core.location import LocationManager
    from core.alert_modes import AlertManager
    from core.capture_manager import CaptureManager
    from core.protocol_handlers.wifi_handler import WiFiHandler
    from core.protocol_handlers.ble_handler import BLEHandler
    from core.journal import Journal
    from core.daily_report import DailyReportGenerator
    CORE_MODULES_AVAILABLE = True
    from core.investigation_suite import InvestigationSuite
    INVESTIGATION_AVAILABLE = True
    from core.stance_engine import StanceEngine
    STANCE_AVAILABLE = True
except ImportError:
    print("⚠️  Core modules not found, location/presence features disabled")
    CORE_MODULES_AVAILABLE = False
    INVESTIGATION_AVAILABLE = False

# Import trust system
try:
    from scripts.trust_commands import (
        trust_device, adopt_device, allow_device,
        ignore_device, block_device, link_devices
    )
    TRUST_SYSTEM_AVAILABLE = True
except ImportError:
    print("⚠️  Trust system not found")
    TRUST_SYSTEM_AVAILABLE = False

# =====================================================
#  CONFIGURATION
# =====================================================
DB_PATH = "/opt/netpet/db/grimoire.db"
CAPABILITIES_PATH = "/opt/netpet/data/capabilities.json"
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
    print("❌ TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")
    sys.exit(1)

# Classification system
SAFE_CLASSIFICATIONS = ['personal', 'netpet']
ALL_CLASSIFICATIONS = ['personal', 'mesh', 'gaming', 'pentest', 'netpet', 'infrastructure', 'router', 'unknown', 'blocked']

# Global capabilities and router
CAPABILITIES = None
COMMAND_ROUTER = None

# AI Plugin (will be initialized after send_telegram_message is defined)
AI_PLUGIN_AVAILABLE = False
ai_plugin = None

# =====================================================
#  INITIALIZATION
# =====================================================
def initialize_modular_system():
    """Initialize hardware detection and module loading"""
    global CAPABILITIES, COMMAND_ROUTER
    
    if not MODULAR_SYSTEM_AVAILABLE:
        return False
    
    try:
        # Try to load saved capabilities
        CAPABILITIES = load_capabilities(CAPABILITIES_PATH)
        
        # If not found, scan hardware
        if not CAPABILITIES:
            print("📡 No saved capabilities, scanning hardware...")
            CAPABILITIES = determine_capabilities()
            save_capabilities(CAPABILITIES, CAPABILITIES_PATH)
        
        # Load modules based on capabilities
        modules = load_modules(CAPABILITIES)
        COMMAND_ROUTER = CommandRouter(modules)
        
        print(f"✅ Modular system initialized")
        print(f"   WiFi adapters: {len(CAPABILITIES.wifi_adapters)}")
        print(f"   BLE adapters: {len(CAPABILITIES.ble_adapters)}")
        print(f"   BLE sniffers: {len(CAPABILITIES.ble_sniffers)}")
        
        return True
    except Exception as e:
        print(f"⚠️  Failed to initialize modular system: {e}")
        return False

# Initialize on module load
MODULAR_ENABLED = initialize_modular_system()

# =====================================================
#  TELEGRAM FUNCTIONS
# =====================================================
def send_telegram_message(text: str):
    """Send message to Telegram"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML"
    }

    try:
        response = requests.post(url, json=payload, timeout=10)
        response.raise_for_status()
        return True
    except Exception as e:
        print(f"Failed to send message: {e}")
        return False

# Initialize AI Plugin after send_telegram_message is defined
try:
    from core.ai_plugin import AIPlugin
    ai_plugin = AIPlugin(DB_PATH, send_message_func=send_telegram_message)
    AI_PLUGIN_AVAILABLE = ai_plugin.is_available()
    if AI_PLUGIN_AVAILABLE:
        print("✅ AI Plugin available")
    else:
        print("⚠️  AI Plugin loaded but not available (check dependencies)")
except ImportError as e:
    print(f"⚠️  AI Plugin import failed: {e}")
    AI_PLUGIN_AVAILABLE = False
    ai_plugin = None
except Exception as e:
    print(f"⚠️  AI Plugin initialization failed: {e}")
    import traceback
    traceback.print_exc()
    AI_PLUGIN_AVAILABLE = False
    ai_plugin = None

# =====================================================
#  DATABASE FUNCTIONS
# =====================================================
def get_db_connection():
    """Get database connection"""
    try:
        return sqlite3.connect(DB_PATH)
    except Exception as e:
        print(f"❌ Database connection error: {e}")
        return None


# =====================================================
#  DEVICE QUERY HELPERS (RESTORED)
# =====================================================

DEVICE_WITH_CLASSIFICATION_QUERY = """
    SELECT d.id, d.mac, d.ip, d.vendor, d.uid, d.first_seen, d.last_seen,
           dm.tags,
           COALESCE(m.hostname, dm.custom_name) as hostname,
           m.label, m.notes, dm.custom_name as device_name,
           COALESCE(dc.device_type, 'unknown') as device_type,
           COALESCE(dc.confidence, 0.0) as confidence,
           dc.ownership, dc.relationship
    FROM devices d
    LEFT JOIN device_classifications dc ON d.id = dc.device_id
    LEFT JOIN device_details m ON d.id = m.device_id
    LEFT JOIN device_metadata dm ON d.id = dm.device_id
"""


def row_to_device_dict(row) -> Dict:
    """Convert a database row to a device dictionary."""
    if not row:
        return None
    return {
        "id": row[0],
        "mac": row[1],
        "ip": row[2],
        "vendor": row[3],
        "uid": row[4],
        "first_seen": row[5],
        "last_seen": row[6],
        "tags": row[7],
        "hostname": row[8],
        "label": row[9],
        "notes": row[10],
        "device_name": row[11],
        "device_type": row[12] or 'unknown',
        "classification_confidence": row[13] or 0.0,
        "ownership": row[14],
        "relationship": row[15] or 'unknown',
        "classification": row[12] or 'unknown',
        "confidence": row[13] or 0.0,
    }


def get_device_by_uid(uid: str) -> Optional[Dict]:
    """Get device by UID (last 4 chars of MAC)"""
    conn = get_db_connection()
    if not conn:
        return None
    cursor = conn.cursor()
    cursor.execute(f"""
        {DEVICE_WITH_CLASSIFICATION_QUERY}
        WHERE UPPER(d.uid) = UPPER(?)
    """, (uid,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return row_to_device_dict(row)
    return None


def get_device_by_mac(mac: str) -> Optional[Dict]:
    """Get device by MAC address"""
    conn = get_db_connection()
    if not conn:
        return None
    cursor = conn.cursor()
    cursor.execute(f"""
        {DEVICE_WITH_CLASSIFICATION_QUERY}
        WHERE UPPER(d.mac) = UPPER(?)
    """, (mac,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return row_to_device_dict(row)
    return None


def resolve_device(identifier: str) -> Optional[Dict]:
    """
    Universal device resolver - accepts UID, MAC, or friendly name
    """
    if not identifier:
        return None

    clean_input = identifier.replace(':', '').replace('-', '').strip()

    # Try UID (4 chars)
    if len(clean_input) == 4:
        return get_device_by_uid(clean_input.upper())

    # Try MAC (12 chars)
    elif len(clean_input) == 12:
        device = get_device_by_mac(identifier)
        if device:
            return device
        uid = clean_input[-4:].upper()
        return get_device_by_uid(uid)

    # Try friendly name
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT d.*
        FROM devices d
        JOIN device_relationships dr ON d.id = dr.device_id
        WHERE LOWER(dr.friendly_name) = LOWER(?)
    """, (identifier,))
    row = cursor.fetchone()
    if row:
        conn.close()
        return dict(row)

    cursor.execute("""
        SELECT d.* FROM devices d
        JOIN device_details m ON d.id = m.device_id
        WHERE LOWER(m.custom_name) = LOWER(?)
    """, (identifier,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return dict(row)

    return None


def get_devices_by_classification(classification: str, limit=50, offset=0) -> List[Dict]:
    """Get devices by classification"""
    conn = get_db_connection()
    if not conn:
        return []

    cursor = conn.cursor()

    if classification == 'trusted':
        placeholders = ','.join('?' * len(SAFE_CLASSIFICATIONS))
        cursor.execute(f"""
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen, uid,
                    device_type, ownership, purpose, classification_confidence
            FROM devices
            WHERE classification IN ({placeholders})
            ORDER BY classification, last_seen DESC
            LIMIT ? OFFSET ?
        """, (*SAFE_CLASSIFICATIONS, limit, offset))
    elif classification == 'all':
        cursor.execute("""
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen, uid,
                    device_type, ownership, purpose, classification_confidence
            FROM devices
            ORDER BY
                CASE classification
                    WHEN 'personal' THEN 1
                    WHEN 'infrastructure' THEN 2
                    WHEN 'netpet' THEN 3
                    WHEN 'unknown' THEN 4
                    WHEN 'blocked' THEN 5
                    ELSE 6
                END,
                last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
    else:
        cursor.execute("""
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen, uid,
                    device_type, ownership, purpose, classification_confidence
            FROM devices
            WHERE classification = ?
            ORDER BY last_seen DESC
            LIMIT ? OFFSET ?
        """, (classification, limit, offset))

    devices = []
    for row in cursor.fetchall():
        devices.append({
            "id": row[0],
            "mac": row[1],
            "ip": row[2],
            "vendor": row[3],
            "hostname": row[4],
            "classification": row[5],
            "label": row[6],
            "last_seen": row[7],
            "uid": row[8],
            "device_type": row[9] if len(row) > 9 else 'unknown',
            "ownership": row[10] if len(row) > 10 else None,
            "purpose": row[11] if len(row) > 11 else None,
            "classification_confidence": row[12] if len(row) > 12 else 0.0
        })

    conn.close()
    return devices

def get_device_count(classification=None) -> int:
    """Get total device count"""
    conn = get_db_connection()
    if not conn:
        return 0
    
    cursor = conn.cursor()
    
    if classification == 'trusted':
        placeholders = ','.join('?' * len(SAFE_CLASSIFICATIONS))
        cursor.execute(f"SELECT COUNT(*) FROM devices WHERE classification IN ({placeholders})", SAFE_CLASSIFICATIONS)
    elif classification:
        cursor.execute("SELECT COUNT(*) FROM devices WHERE classification = ?", (classification,))
    else:
        cursor.execute("SELECT COUNT(*) FROM devices")
    
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_device_details(mac: str) -> Optional[Dict]:
    """Get detailed information about a specific device"""
    conn = get_db_connection()
    if not conn:
        return None

    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, mac, ip, vendor, hostname, classification, label,
                first_seen, last_seen, oui, notes, uid,
                device_type, ownership, purpose, classification_confidence
        FROM devices
        WHERE UPPER(mac) = UPPER(?)
    """, (mac,))

    device_row = cursor.fetchone()
    if not device_row:
        conn.close()
        return None

    device = {
        "id": device_row[0],
        "mac": device_row[1],
        "ip": device_row[2],
        "vendor": device_row[3],
        "hostname": device_row[4],
        "classification": device_row[5],
        "label": device_row[6],
        "first_seen": device_row[7],
        "last_seen": device_row[8],
        "oui": device_row[9] if len(device_row) > 9 else None,
        "notes": device_row[10] if len(device_row) > 10 else None,
        "uid": device_row[11] if len(device_row) > 11 else None,
        "device_type": device_row[12] if len(device_row) > 12 else 'unknown',
        "ownership": device_row[13] if len(device_row) > 13 else None,
        "purpose": device_row[14] if len(device_row) > 14 else None,
        "classification_confidence": device_row[15] if len(device_row) > 15 else 0.0
    }

    # Get sighting count
    cursor.execute("""
        SELECT COUNT(*), MIN(seen_at), MAX(seen_at)
        FROM sightings
        WHERE device_id = ?
    """, (device["id"],))

    sighting_row = cursor.fetchone()
    if sighting_row:
        device["sighting_count"] = sighting_row[0]
        device["first_sighting"] = sighting_row[1]
        device["last_sighting"] = sighting_row[2]

    conn.close()
    return device

def get_network_stats() -> Dict:
    """Get overall network statistics"""
    conn = get_db_connection()
    if not conn:
        return {}
    
    cursor = conn.cursor()
    stats = {}
    
    cursor.execute("SELECT COUNT(*) FROM devices")
    stats["total_devices"] = cursor.fetchone()[0]
    
    for classification in ALL_CLASSIFICATIONS:
        cursor.execute("SELECT COUNT(*) FROM devices WHERE classification = ?", (classification,))
        stats[f"{classification}_count"] = cursor.fetchone()[0]
    
    placeholders = ','.join('?' * len(SAFE_CLASSIFICATIONS))
    cursor.execute(f"SELECT COUNT(*) FROM devices WHERE classification IN ({placeholders})", SAFE_CLASSIFICATIONS)
    stats["safe_count"] = cursor.fetchone()[0]
    
    cursor.execute("""
        SELECT COUNT(DISTINCT device_id)
        FROM sightings
        WHERE seen_at > datetime('now', '-24 hours')
    """)
    stats["active_24h"] = cursor.fetchone()[0]
    
    conn.close()
    return stats

def classify_device(mac: str, classification: str, label: Optional[str] = None) -> bool:
    """Classify a device"""
    if classification not in ALL_CLASSIFICATIONS:
        return False

    conn = get_db_connection()
    if not conn:
        return False

    cursor = conn.cursor()

    try:
        # Always update classification
        if label:
            cursor.execute("""
                UPDATE devices
                SET classification = ?, hostname = ?
                WHERE UPPER(REPLACE(REPLACE(mac, ':', ''), '-', '')) = UPPER(REPLACE(REPLACE(?, ':', ''), '-', ''))
            """, (classification, label, mac))
        else:
            cursor.execute("""
                UPDATE devices
                SET classification = ?
                WHERE UPPER(REPLACE(REPLACE(mac, ':', ''), '-', '')) = UPPER(REPLACE(REPLACE(?, ':', ''), '-', ''))
            """, (classification, mac))

        conn.commit()
        success = cursor.rowcount > 0
        conn.close()
        return success
    except Exception as e:
        print(f"Error classifying device: {e}")
        conn.close()
        return False

# =====================================================
#  EXISTING COMMAND HANDLERS (keeping all from v3)
# =====================================================

def handle_logs_command(args: List[str]):
    """
    Show real-time command execution logs and errors

    Usage:
        /logs              → Last 20 log entries
        /logs 50           → Last 50 entries
        /logs error        → Only errors
        /logs investigate  → Filter by command
    """
    import subprocess

    count = 20
    filter_type = None
    filter_cmd = None

    if args:
        if args[0].isdigit():
            count = min(int(args[0]), 100)
        elif args[0] == 'error':
            filter_type = 'error'
        else:
            filter_cmd = args[0].lower()

    # Get logs from journalctl and telegram_polling.log
    logs = []

    # Get telegram polling logs
    try:
        result = subprocess.run(
            ['tail', '-n', str(count * 2), '/opt/netpet/logs/telegram_polling.log'],
            capture_output=True, text=True, timeout=5
        )
        for line in result.stdout.split('\n'):
            if line.strip():
                logs.append(line)
    except:
        pass

    # Filter logs
    if filter_type == 'error':
        logs = [l for l in logs if '❌' in l or 'ERROR' in l or 'Failed' in l]
    elif filter_cmd:
        logs = [l for l in logs if filter_cmd in l.lower()]

    # Take last N entries
    logs = logs[-count:]

    if not logs:
        send_telegram_message("📋 No logs found")
        return

    message = f"📋 <b>NetPet Logs</b> (last {len(logs)})\n\n"
    message += "<code>"
    for log in logs:
        # Truncate long lines
        if len(log) > 100:
            log = log[:97] + "..."
        message += log + "\n"
    message += "</code>"

    send_telegram_message(message)

def handle_devices_command(args: List[str]):
    """Delegate to scripts/devices_command.py"""
    try:
        from scripts.devices_command import handle_devices_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Devices command error: {e}")
        send_telegram_message(f"❌ Devices error: {str(e)[:100]}")


def handle_devices_history(args: List[str]):
    """
    Handle /devices history command - search devices by date/time

    Usage:
        /devices history                    → Today's new devices
        /devices history yesterday          → Yesterday's new devices
        /devices history 2025-11-20         → Specific date
        /devices history --since "10:00"    → Since time today
        /devices history --range "10:00" "14:00"  → Time range today
    """
    from datetime import datetime, timedelta

    conn = get_db_connection()
    if not conn:
        send_telegram_message("❌ Database connection failed")
        return

    # Parse arguments
    if not args:
        # Default: today's new devices
        date_filter = datetime.now().strftime('%Y-%m-%d')
        query = """
            SELECT * FROM devices
            WHERE DATE(first_seen) = ?
            ORDER BY first_seen DESC
        """
        params = (date_filter,)
        title = "📅 Today's New Devices"

    elif args[0].lower() == 'yesterday':
        # Yesterday's devices
        yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        query = """
            SELECT * FROM devices
            WHERE DATE(first_seen) = ?
            ORDER BY first_seen DESC
        """
        params = (yesterday,)
        title = "📅 Yesterday's New Devices"

    elif args[0].startswith('--since'):
        # Since specific time today
        if len(args) < 2:
            send_telegram_message("❌ Usage: /devices history --since \"10:00\"")
            return

        time_str = args[1].strip('"')
        today = datetime.now().strftime('%Y-%m-%d')
        since_time = f"{today} {time_str}:00"

        query = """
            SELECT * FROM devices
            WHERE first_seen >= ?
            ORDER BY first_seen DESC
        """
        params = (since_time,)
        title = f"📅 Devices Since {time_str}"

    elif args[0].startswith('--range'):
        # Time range today
        if len(args) < 3:
            send_telegram_message("❌ Usage: /devices history --range \"10:00\" \"14:00\"")
            return

        start_time = args[1].strip('"')
        end_time = args[2].strip('"')
        today = datetime.now().strftime('%Y-%m-%d')
        start_dt = f"{today} {start_time}:00"
        end_dt = f"{today} {end_time}:00"

        query = """
            SELECT * FROM devices
            WHERE first_seen BETWEEN ? AND ?
            ORDER BY first_seen DESC
        """
        params = (start_dt, end_dt)
        title = f"📅 Devices {start_time}-{end_time}"

    else:
        # Specific date (YYYY-MM-DD)
        date_filter = args[0]
        query = """
            SELECT * FROM devices
            WHERE DATE(first_seen) = ?
            ORDER BY first_seen DESC
        """
        params = (date_filter,)
        title = f"📅 Devices on {date_filter}"

    # Execute query
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(query, params)
    devices = [dict(row) for row in cursor.fetchall()]
    conn.close()

    if not devices:
        send_telegram_message(f"{title}\n\n❌ No devices found")
        return

    # Build message
    message = f"<b>{title}</b>\n"
    message += f"Found {len(devices)} device(s)\n\n"

    for device in devices:
        uid = str(device.get('uid', '????')).upper()
        mac = device.get('mac', 'unknown')
        vendor = get_vendor_name(mac, device.get('vendor'))
        hostname = device.get('hostname', 'unknown')
        device_name = device.get('device_name', '')
        first_seen = device.get('first_seen', 'Unknown')
        signal = device.get('signal_strength', 'N/A')

        # Get classification
        device_type = device.get('device_type', 'unknown')
        ownership = device.get('ownership', '')
        purpose = device.get('purpose', '')

        # Build classification label
        if ownership and purpose:
            classification = f"{device_type}/{ownership}/{purpose}"
        elif device_type != 'unknown':
            classification = device_type
        else:
            classification = "unclassified"

        # Use device_name if available, otherwise hostname
        name = device_name if device_name else hostname

        message += f"🔖 <b>UID:</b> <code>{uid}</code>\n"
        message += f"📍 <b>MAC:</b> <code>{mac}</code>\n"
        message += f"🏷️ <b>Name:</b> {name}\n"
        message += f"🏢 <b>Vendor:</b> {vendor}\n"
        message += f"📂 <b>Type:</b> {classification}\n"
        message += f"🕐 <b>First Seen:</b> {first_seen}\n"
        if signal != 'N/A':
            message += f"📡 <b>Signal:</b> {signal} dBm\n"
        message += f"\n<code>/investigate {uid}</code> | <code>/classify {uid}</code>\n\n"

    send_telegram_message(message)

def handle_info_command(args: List[str]):
    """Handle /info command - supports UID or MAC"""
    if not args:
        send_telegram_message("❌ Usage: /info &lt;uid|mac&gt;\n\n"
                            "Example: <code>/info e10d</code> or <code>/info AA:BB:CC:DD:EE:FF</code>")
        return

    identifier = args[0]
    device = resolve_device(identifier)

    if not device:
        send_telegram_message(f"❌ Device <code>{identifier}</code> not found")
        return

    # Get NEW classification system data
    device_type = device.get('device_type', 'unknown')
    ownership = device.get('ownership')
    purpose = device.get('purpose')
    confidence = device.get('classification_confidence', 0.0)

    # Fallback to legacy classification if device_type is unknown
    legacy_class = device.get('classification', 'unknown')
    if device_type == 'unknown' and legacy_class != 'unknown':
        device_type = legacy_class

    mac = device['mac']
    uid = str(device.get('uid', '????')).upper()

    # Device type emoji map
    device_type_emoji = {
        'laptop': '💻', 'desktop': '🖥️', 'computer': '💻',
        'mobile': '📱', 'phone': '📱', 'tablet': '📱',
        'iot': '🔌', 'network': '🌐', 'infrastructure': '🏗️',
        'gaming': '🎮', 'netpet': '🤖', 'scout': '🤖',
        'virtual': '🖥️', 'unknown': '❓'
    }
    status_emoji = device_type_emoji.get(device_type, '❓')

    # Get proper vendor name with OUI lookup fallback
    vendor = get_vendor_name(mac, device.get('vendor'))

    message = f"<b>{status_emoji} Device Information</b>\n\n"
    message += f"<b>UID:</b> <code>{uid}</code>\n"
    message += f"<b>MAC:</b> <code>{mac}</code>\n"
    message += f"<b>IP:</b> {device['ip']}\n"
    message += f"<b>Vendor:</b> {vendor}\n"
    message += f"<b>Hostname:</b> {device['hostname']}\n"

    if device.get('label'):
        message += f"<b>Label:</b> {device['label']}\n"

    # Show NEW classification format
    classification_parts = [device_type] if device_type else []
    if ownership:
        classification_parts.append(ownership)
    if purpose:
        classification_parts.append(purpose)
    # Filter out None values
    classification_parts = [p for p in classification_parts if p]
    classification_str = '/'.join(classification_parts) if classification_parts else 'unknown'

    if confidence > 0:
        message += f"<b>Classification:</b> {classification_str} ({int(confidence*100)}% confidence)\n\n"
    else:
        message += f"<b>Classification:</b> {classification_str}\n\n"

    message += f"<b>Timeline:</b>\n"
    message += f"First seen: {device['first_seen']}\n"
    message += f"Last seen: {device['last_seen']}\n"
    message += f"Total sightings: {device.get('sighting_count', 0)}\n\n"

    # Add DNS intelligence
    dns_info = get_device_dns_intelligence(device.get('id'))
    if dns_info and dns_info['query_count'] > 0:
        message += f"<b>🌐 DNS Activity:</b>\n"
        message += f"Total queries: {dns_info['query_count']}\n"
        if dns_info['top_domain']:
            message += f"Top domain: <code>{dns_info['top_domain']}</code>\n"
        if dns_info['recent_domains']:
            message += f"\nRecent domains:\n"
            for domain in dns_info['recent_domains'][:3]:
                message += f"  • <code>{domain}</code>\n"
        message += "\n"

    message += "<i>Quick Actions:</i>\n"
    message += f"<code>/classify {uid} laptop personal</code>\n"
    message += f"<code>/classify {uid} network personal router</code>\n"
    message += f"<code>/classify {uid} iot netpet</code>\n"

    if MODULAR_ENABLED and COMMAND_ROUTER and COMMAND_ROUTER.is_command_available('/investigate'):
        message += f"<code>/investigate {uid}</code>\n"

    send_telegram_message(message)

def handle_classify_command(args: List[str]):
    """
    Handle /classify command - FLEXIBLE order, learns patterns

    Usage:
        /classify <uid|mac> <device_type> [ownership] [purpose]
        /classify <device_type> <uid|mac> [ownership] [purpose]  (flexible!)

    Examples:
        /classify e10d laptop personal
        /classify laptop e10d personal
        /classify e10d iot netpet Heltec Router
        /classify infrastructure d601 router
    """
    if len(args) < 2:
        send_telegram_message(
            "❌ Usage: /classify &lt;uid|mac&gt; &lt;device_type&gt; [ownership] [purpose]\n\n"
            "<b>Device Types:</b>\n"
            "• <code>laptop</code> 💻 - Laptops\n"
            "• <code>desktop</code> 🖥️ - Desktop computers\n"
            "• <code>mobile</code> 📱 - Phones\n"
            "• <code>tablet</code> 📱 - Tablets\n"
            "• <code>iot</code> 🔌 - IoT devices\n"
            "• <code>infrastructure</code> 🌐 - Routers/switches\n"
            "• <code>gaming</code> 🎮 - Gaming consoles\n"
            "• <code>virtual</code> 🖥️ - VMs/containers\n"
            "• <code>unknown</code> ❓ - Reset classification\n\n"
            "<b>Ownership (optional):</b>\n"
            "• <code>personal</code> - Your devices\n"
            "• <code>work</code> - Work devices\n"
            "• <code>guest</code> - Guest devices\n"
            "• <code>infrastructure</code> - Network equipment\n\n"
            "<b>Examples:</b>\n"
            "<code>/classify e10d laptop personal</code>\n"
            "<code>/classify laptop e10d personal</code> (flexible order!)\n"
            "<code>/classify e10d iot netpet Heltec Router</code>\n"
            "<code>/classify infrastructure d601 router</code>"
        )
        return

    # Parse arguments flexibly - identifier can be anywhere
    identifier = None
    device_type = None
    ownership = None
    purpose_parts = []

    valid_types = ['laptop', 'desktop', 'mobile', 'tablet', 'iot', 'network', 'infrastructure',
                   'gaming', 'virtual', 'computer', 'phone', 'netpet', 'scout', 'unknown']
    valid_ownership = ['personal', 'work', 'guest', 'netpet', 'public']

    for arg in args:
        arg_lower = arg.lower()

        # Check if it's a UID (4 hex chars) or MAC
        if not identifier:
            if len(arg) == 4 and all(c in '0123456789ABCDEFabcdef' for c in arg):
                identifier = arg.upper()
                continue
            elif ':' in arg:  # MAC address
                identifier = arg.upper()
                continue

        # Check if it's a device type
        if not device_type and arg_lower in valid_types:
            device_type = arg_lower
            continue

        # Check if it's ownership
        if not ownership and arg_lower in valid_ownership:
            ownership = arg_lower
            continue

        # Everything else is purpose
        purpose_parts.append(arg)

    purpose = " ".join(purpose_parts) if purpose_parts else None

    # Validate we have minimum required fields
    if not identifier:
        send_telegram_message("❌ No device identifier found\nProvide a UID (e.g., e10d) or MAC address")
        return

    if not device_type:
        send_telegram_message("❌ No device type specified\nValid types: laptop, desktop, mobile, tablet, iot, infrastructure, gaming, virtual")
        return

    # Resolve device
    device = resolve_device(identifier)
    if not device:
        send_telegram_message(f"❌ Device <code>{identifier}</code> not found")
        return

    mac = device['mac']

    # Build classification dict
    classification = {
        'device_type': device_type,
        'ownership': ownership,
        'purpose': purpose
    }

    # Update device in database
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        cursor.execute("""
            UPDATE devices
            SET device_type = ?,
                ownership = ?,
                purpose = ?,
                classification_confidence = 1.0,
                last_classified_at = CURRENT_TIMESTAMP
            WHERE mac = ?
        """, (device_type, ownership, purpose, mac))
        conn.commit()

        # Extract pattern and find similar devices (if pattern engine available)
        try:
            from core.pattern_engine import PatternEngine
            pattern_engine = PatternEngine(DB_PATH)

            # Extract pattern from this classification
            pattern = pattern_engine.extract_pattern(device, classification)

            # Find similar devices
            similar = pattern_engine.find_similar_devices(pattern, min_score=0.6)

            # Build success message
            emoji = {
                'laptop': '💻', 'desktop': '🖥️', 'mobile': '📱', 'tablet': '📱',
                'iot': '🔌', 'infrastructure': '🌐', 'gaming': '🎮', 'virtual': '🖥️',
                'computer': '💻', 'phone': '📱', 'router': '🌐', 'unknown': '❓'
            }.get(device_type, '✅')

            msg = f"{emoji} <b>Device Classified</b>\n\n"
            msg += f"<b>UID:</b> <code>{device['uid']}</code>\n"
            msg += f"<b>Type:</b> {device_type}\n"
            if ownership:
                msg += f"<b>Ownership:</b> {ownership}\n"
            if purpose:
                msg += f"<b>Purpose:</b> {purpose}\n"

            # Show similar devices found
            if similar and len(similar) > 1:  # More than just this device
                msg += f"\n🔍 <b>Pattern Detected!</b>\n"
                msg += f"Found {len(similar)-1} similar device(s):\n"
                for sim_device, score in similar[:4]:  # Show top 3
                    if sim_device['mac'] != mac:  # Don't show the device we just classified
                        msg += f"  • [{sim_device['uid']}] {sim_device.get('hostname', 'unknown')} ({int(score*100)}% match)\n"

                if len(similar) > 4:
                    msg += f"  • ...and {len(similar)-4} more\n"

                msg += f"\n💡 Use <code>/review</code> to classify similar devices"

            send_telegram_message(msg)

        except ImportError:
            # Pattern engine not available, just show basic success
            emoji = {
                'laptop': '💻', 'desktop': '🖥️', 'mobile': '📱', 'tablet': '📱',
                'iot': '🔌', 'infrastructure': '🌐', 'gaming': '🎮', 'virtual': '🖥️'
            }.get(device_type, '✅')

            msg = f"{emoji} Device <code>{identifier}</code> classified as <b>{device_type}</b>"
            if ownership:
                msg += f" ({ownership})"
            if purpose:
                msg += f" - {purpose}"
            send_telegram_message(msg)

    except Exception as e:
        conn.rollback()
        send_telegram_message(f"❌ Failed to classify device: {str(e)}")
    finally:
        conn.close()

def handle_stats_command():
    """Handle /stats command"""
    stats = get_network_stats()
    
    if not stats:
        send_telegram_message("❌ Unable to retrieve statistics")
        return
    
    message = "<b>📊 Network Statistics</b>\n\n"
    message += f"<b>Total Devices:</b> {stats.get('total_devices', 0)}\n\n"
    message += f"<b>By Category:</b>\n"
    message += f"📱 Personal: {stats.get('personal_count', 0)}\n"
    message += f"🏗️ Infrastructure: {stats.get('infrastructure_count', 0)}\n"
    message += f"🤖 NetPet: {stats.get('netpet_count', 0)}\n"
    message += f"❓ Unknown: {stats.get('unknown_count', 0)}\n"
    message += f"⛔ Blocked: {stats.get('blocked_count', 0)}\n\n"
    message += f"<b>Summary:</b>\n"
    message += f"✅ Safe devices: {stats.get('safe_count', 0)}\n"
    message += f"🔍 Active (24h): {stats.get('active_24h', 0)}\n"
    
    send_telegram_message(message)

def handle_scan_command(args: List[str]):
    """Handle /scan command with subcommands"""

    # No args or starts with - = network scan with flags
    if not args or (args and args[0].startswith('-')):
        return handle_scan_network(args)

    # Subcommand mode (ports, services, os, vulns, range)
    subcommand = args[0].lower()
    remaining_args = args[1:]

    if subcommand == 'network':
        return handle_scan_network(remaining_args)
    elif subcommand == 'ports':
        return handle_scan_ports(remaining_args)
    elif subcommand == 'services':
        return handle_scan_services(remaining_args)
    elif subcommand == 'os':
        return handle_scan_os(remaining_args)
    elif subcommand == 'vulns' or subcommand == 'vuln':
        return handle_scan_vulns(remaining_args)
    elif subcommand == 'range':
        return handle_scan_range(remaining_args)
    else:
        send_telegram_message(
            "❌ Unknown scan type\n\n"
            "<b>Network Scans:</b>\n"
            "/scan - ⚡ Quick (passive: DNS/mDNS/ARP)\n"
            "/scan -v - 🔍 Verbose (+ nmap)\n"
            "/scan -a - 🚀 Advanced (+ masscan)\n\n"
            "<b>Device Scans:</b>\n"
            "/scan ports &lt;uid&gt; [-a] - Port scan\n"
            "/scan services &lt;uid&gt; - Service detection\n"
            "/scan os &lt;uid&gt; - OS fingerprinting\n"
            "/scan vulns &lt;uid&gt; [-a] - Vulnerability scan\n"
            "/scan range &lt;cidr&gt; [-a] - Scan IP range\n\n"
            "<i>Use -a flag for advanced/comprehensive scans</i>"
        )

def handle_scan_network(args: List[str]):
    """
    Handle network scan using intelligence engine

    Modes:
        /scan           → Quick passive scan (DNS/mDNS/ARP)
        /scan -v        → Verbose scan (+ nmap)
        /scan -a        → Advanced scan (+ masscan)
    """
    # Parse flags
    verbose = '-v' in args or '--verbose' in args
    advanced = '-a' in args or '--advanced' in args

    # Determine scan mode
    if advanced:
        mode = 'advanced'
        mode_emoji = '🚀'
        mode_name = 'Advanced'
    elif verbose:
        mode = 'verbose'
        mode_emoji = '🔍'
        mode_name = 'Verbose'
    else:
        mode = 'quick'
        mode_emoji = '⚡'
        mode_name = 'Quick'

    send_telegram_message(f"{mode_emoji} <b>{mode_name} Network Scan</b>\n\n<i>Collecting intelligence...</i>")

    try:
        sys.path.insert(0, '/opt/netpet/core')
        from intelligence_engine import IntelligenceEngine

        engine = IntelligenceEngine()

        # Collect passive intelligence (always)
        intel = engine.collect_passive_intel()

        dns_count = len(intel.get('dns', []))
        mdns_count = len(intel.get('mdns', []))
        arp_count = len(intel.get('arp', []))

        message = f"{mode_emoji} <b>Scan Results</b>\n\n"
        message += f"<b>Passive Intelligence:</b>\n"
        message += f"• DNS queries: {dns_count}\n"
        message += f"• mDNS devices: {mdns_count}\n"
        message += f"• ARP cache: {arp_count}\n"

        # Process and store devices
        devices_found = engine.process_passive_intel(intel)
        message += f"\n<b>Devices processed:</b> {devices_found}\n"

        # Verbose mode: Add nmap scan
        if verbose or advanced:
            message += f"\n<i>Running nmap scan...</i>"
            send_telegram_message(message)

            # TODO: Implement nmap integration
            # nmap_results = engine.scan_network(method='nmap')
            message += f"\n⚠️ nmap integration coming soon!"

        # Advanced mode: Add masscan
        if advanced:
            message += f"\n<i>Running masscan...</i>"
            # TODO: Implement masscan integration
            # masscan_results = engine.scan_network(method='masscan')
            message += f"\n⚠️ masscan integration coming soon!"

        message += f"\n\n✅ Scan complete! Use /devices to see results."
        send_telegram_message(message)

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        send_telegram_message(f"❌ Scan failed: {e}\n\n<code>{error_details[:500]}</code>")

def handle_scan_ports(args: List[str]):
    """Handle /scan ports <uid> [flags]"""
    if not args:
        send_telegram_message("❌ Usage: /scan ports &lt;uid&gt; [-f|-s|-u|-a]")
        return

    uid_or_mac = args[0]
    flags = args[1:] if len(args) > 1 else []

    # Check for advanced flag
    advanced = '-a' in flags or '--advanced' in flags
    if advanced:
        flags = [f for f in flags if f not in ['-a', '--advanced']]

    # Get device from database
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Try UID first (stored in uid column), then MAC
    cursor.execute("""
        SELECT mac, ip, vendor, classification
        FROM devices
        WHERE uid = UPPER(?) OR UPPER(mac) = UPPER(?)
    """, (uid_or_mac, uid_or_mac))

    device = cursor.fetchone()
    conn.close()

    if not device:
        send_telegram_message(f"❌ Device {uid_or_mac} not found")
        return

    mac, ip, vendor, classification = device
    uid = mac[-5:].upper().replace(':', '')

    if not ip:
        send_telegram_message(f"❌ Device {uid} has no IP address")
        return

    # Determine scan type from flags (advanced = comprehensive)
    if advanced:
        scan_type = 'comprehensive'
    else:
        scan_type = 'quick'

    udp = False

    for flag in flags:
        if flag in ['-f', '--full']:
            scan_type = 'full'
        elif flag in ['-s', '--stealth']:
            scan_type = 'stealth'
        elif flag in ['-u', '--udp']:
            udp = True

    # Start scan
    protocol = 'UDP' if udp else 'TCP'
    send_telegram_message(
        f"🔍 <b>Port Scanning</b>\n\n"
        f"<b>Device:</b> {uid} ({mac})\n"
        f"<b>IP:</b> {ip}\n"
        f"<b>Type:</b> {scan_type}\n"
        f"<b>Protocol:</b> {protocol}\n\n"
        f"⏳ This may take a few minutes..."
    )

    try:
        from core.port_scanner import PortScanner
        scanner = PortScanner()

        result = scanner.scan_ports(
            target_ip=ip,
            scan_type=scan_type,
            udp=udp
        )

        if not result['success']:
            send_telegram_message(f"❌ Scan failed: {result.get('error', 'Unknown error')}")
            return

        # Format results
        open_ports = result['open_ports']

        message = f"🔍 <b>Port Scan Complete</b>\n\n"
        message += f"<b>Device:</b> {uid} ({mac})\n"
        message += f"<b>IP:</b> {ip}\n"
        message += f"<b>Scan Type:</b> {scan_type}\n"
        message += f"<b>Tool:</b> {result['tool']}\n"
        message += f"<b>Duration:</b> {result['duration']:.1f}s\n\n"

        if open_ports:
            message += f"<b>Open Ports:</b>\n"
            for port_info in open_ports[:20]:  # Limit to 20
                port = port_info['port']
                service = port_info['service']
                message += f"  {port}/{port_info['protocol']}   {service}\n"

            if len(open_ports) > 20:
                message += f"\n... and {len(open_ports) - 20} more\n"
        else:
            message += "❌ No open ports found\n"

        message += f"\n<b>Closed:</b> {result['closed_count']} ports\n"
        message += f"<b>Filtered:</b> {result['filtered_count']} ports\n\n"

        message += "💡 <b>Next steps:</b>\n"
        message += f"  /scan services {uid} - Detect versions\n"
        message += f"  /scan os {uid} - OS fingerprinting\n"

        send_telegram_message(message)

        # Save to investigations table
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            # Get device_id
            cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
            device_row = cursor.fetchone()
            device_id = device_row[0] if device_row else None

            if device_id:
                import json
                findings = {
                    'scan_type': 'port_scan',
                    'tool': result['tool'],
                    'duration': result['duration'],
                    'open_ports': open_ports,
                    'closed_count': result['closed_count'],
                    'filtered_count': result['filtered_count']
                }

                cursor.execute("""
                    INSERT INTO investigations
                    (device_id, mac, investigation_type, status, findings, started_at, completed_at)
                    VALUES (?, ?, 'port_scan', 'complete', ?, datetime('now'), datetime('now'))
                """, (device_id, mac, json.dumps(findings)))

                conn.commit()
            conn.close()
        except Exception as db_error:
            # Don't fail if DB save fails
            pass

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")

def handle_scan_services(args: List[str]):
    """Handle /scan services <uid>"""
    if not args:
        send_telegram_message("❌ Usage: /scan services &lt;uid&gt;")
        return

    uid_or_mac = args[0]

    # Get device
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT mac, ip FROM devices
        WHERE uid = UPPER(?) OR UPPER(mac) = UPPER(?)
    """, (uid_or_mac, uid_or_mac))
    device = cursor.fetchone()
    conn.close()

    if not device:
        send_telegram_message(f"❌ Device {uid_or_mac} not found")
        return

    mac, ip = device
    uid = mac[-5:].upper().replace(':', '')

    if not ip:
        send_telegram_message(f"❌ Device {uid} has no IP address")
        return

    send_telegram_message(
        f"🔍 <b>Service Detection</b>\n\n"
        f"<b>Device:</b> {uid} ({mac})\n"
        f"<b>IP:</b> {ip}\n\n"
        f"⏳ Detecting service versions..."
    )

    try:
        from core.port_scanner import PortScanner
        scanner = PortScanner()
        result = scanner.scan_services(target_ip=ip)

        if not result['success']:
            send_telegram_message(f"❌ Scan failed: {result.get('error', 'Unknown')}")
            return

        services = result['services']

        message = f"🔍 <b>Service Detection Complete</b>\n\n"
        message += f"<b>Device:</b> {uid} ({mac})\n"
        message += f"<b>IP:</b> {ip}\n\n"

        if services:
            message += f"<b>Services Found:</b>\n"
            for svc in services[:15]:
                message += f"  {svc['port']}/{svc['protocol']}   {svc['service']}\n"
                if svc.get('version'):
                    message += f"    → {svc['version']}\n"

            if len(services) > 15:
                message += f"\n... and {len(services) - 15} more\n"
        else:
            message += "❌ No services detected\n"

        send_telegram_message(message)

        # Save to investigations
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
            device_row = cursor.fetchone()
            device_id = device_row[0] if device_row else None

            if device_id:
                import json
                findings = {'scan_type': 'service_detection', 'services': services}
                cursor.execute("""
                    INSERT INTO investigations
                    (device_id, mac, investigation_type, status, findings, started_at, completed_at)
                    VALUES (?, ?, 'service_scan', 'complete', ?, datetime('now'), datetime('now'))
                """, (device_id, mac, json.dumps(findings)))
                conn.commit()
            conn.close()
        except:
            pass

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")

def handle_scan_os(args: List[str]):
    """Handle /scan os <uid>"""
    if not args:
        send_telegram_message("❌ Usage: /scan os &lt;uid&gt;")
        return

    uid_or_mac = args[0]

    # Get device
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT mac, ip FROM devices
        WHERE uid = UPPER(?) OR UPPER(mac) = UPPER(?)
    """, (uid_or_mac, uid_or_mac))
    device = cursor.fetchone()
    conn.close()

    if not device:
        send_telegram_message(f"❌ Device {uid_or_mac} not found")
        return

    mac, ip = device
    uid = mac[-5:].upper().replace(':', '')

    if not ip:
        send_telegram_message(f"❌ Device {uid} has no IP address")
        return

    send_telegram_message(
        f"🔍 <b>OS Fingerprinting</b>\n\n"
        f"<b>Device:</b> {uid} ({mac})\n"
        f"<b>IP:</b> {ip}\n\n"
        f"⏳ Detecting operating system..."
    )

    try:
        from core.port_scanner import PortScanner
        scanner = PortScanner()
        result = scanner.scan_os(target_ip=ip)

        if not result['success']:
            send_telegram_message(f"❌ Scan failed: {result.get('error', 'Unknown')}")
            return

        os_matches = result['os_matches']

        message = f"🔍 <b>OS Detection Complete</b>\n\n"
        message += f"<b>Device:</b> {uid} ({mac})\n"
        message += f"<b>IP:</b> {ip}\n\n"

        if os_matches:
            message += f"<b>OS Matches:</b>\n"
            for os_match in os_matches[:5]:
                message += f"  • {os_match}\n"
        else:
            message += "❌ Could not determine OS\n"

        send_telegram_message(message)

        # Save to investigations
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
            device_row = cursor.fetchone()
            device_id = device_row[0] if device_row else None

            if device_id:
                import json
                findings = {'scan_type': 'os_detection', 'os_matches': os_matches}
                cursor.execute("""
                    INSERT INTO investigations
                    (device_id, mac, investigation_type, status, findings, started_at, completed_at)
                    VALUES (?, ?, 'os_scan', 'complete', ?, datetime('now'), datetime('now'))
                """, (device_id, mac, json.dumps(findings)))
                conn.commit()
            conn.close()
        except:
            pass

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")

def handle_scan_vulns(args: List[str]):
    """Handle /scan vulns <uid> [-a]"""
    if not args:
        send_telegram_message("❌ Usage: /scan vulns &lt;uid&gt; [-a for advanced]")
        return

    uid_or_mac = args[0]
    advanced = '-a' in args or '--advanced' in args

    # Get device
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT mac, ip FROM devices
        WHERE uid = UPPER(?) OR UPPER(mac) = UPPER(?)
    """, (uid_or_mac, uid_or_mac))

    device = cursor.fetchone()
    conn.close()

    if not device:
        send_telegram_message(f"❌ Device {uid_or_mac} not found")
        return

    mac, ip = device
    uid = mac[-5:].upper().replace(':', '')

    if not ip:
        send_telegram_message(f"❌ Device {uid} has no IP address")
        return

    try:
        send_telegram_message(f"🔍 Scanning {uid} for vulnerabilities...\n<i>This may take 2-5 minutes</i>")

        from core.port_scanner import PortScanner
        scanner = PortScanner()

        severity = 'critical,high,medium' if not advanced else 'critical,high,medium,low,info'
        result = scanner.scan_vulnerabilities(ip, severity=severity)

        scan_level = "Advanced (all severities)" if advanced else "Standard (critical/high/medium)"

        message = f"🔍 <b>Vulnerability Scan Complete</b>\n\n"
        message += f"<b>Device:</b> {uid} ({mac})\n"
        message += f"<b>IP:</b> {ip}\n"
        message += f"<b>Scan Level:</b> {scan_level}\n"
        message += f"<b>Duration:</b> {result['duration']}\n\n"

        if result['vulnerabilities']:
            message += f"<b>Found {len(result['vulnerabilities'])} vulnerabilities:</b>\n\n"
            for vuln in result['vulnerabilities'][:10]:
                message += f"🔴 <b>{vuln['name']}</b>\n"
                message += f"   Severity: {vuln['severity']}\n"
                if vuln.get('cve'):
                    message += f"   CVE: {vuln['cve']}\n"
                message += "\n"

            if len(result['vulnerabilities']) > 10:
                message += f"<i>...and {len(result['vulnerabilities']) - 10} more</i>\n"
        else:
            message += "✅ No vulnerabilities found\n"

        send_telegram_message(message)

        # Save to investigations
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
            device_row = cursor.fetchone()
            device_id = device_row[0] if device_row else None

            if device_id:
                import json
                findings = {
                    'scan_type': 'vulnerability_scan',
                    'severity_filter': severity,
                    'vulnerabilities': result['vulnerabilities']
                }
                cursor.execute("""
                    INSERT INTO investigations
                    (device_id, mac, investigation_type, status, findings, started_at, completed_at)
                    VALUES (?, ?, 'vuln_scan', 'complete', ?, datetime('now'), datetime('now'))
                """, (device_id, mac, json.dumps(findings)))
                conn.commit()
            conn.close()
        except:
            pass

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")

def handle_scan_range(args: List[str]):
    """Handle /scan range <cidr> [-a]"""
    if not args:
        send_telegram_message("❌ Usage: /scan range &lt;cidr&gt; (e.g., 192.168.1.0/24)")
        return

    cidr = args[0]
    advanced = '-a' in args or '--advanced' in args

    try:
        send_telegram_message(f"🔍 Scanning range {cidr}...\n<i>This may take 1-2 minutes</i>")

        from core.port_scanner import PortScanner
        scanner = PortScanner()

        scan_type = 'comprehensive' if advanced else 'quick'
        result = scanner.scan_range(cidr, scan_type=scan_type)

        message = f"🔍 <b>Range Scan Complete</b>\n\n"
        message += f"<b>Range:</b> {cidr}\n"
        message += f"<b>Scan Type:</b> {scan_type}\n"
        message += f"<b>Duration:</b> {result['duration']}\n"
        message += f"<b>Hosts Found:</b> {len(result['hosts'])}\n\n"

        if result['hosts']:
            message += "<b>Active Hosts:</b>\n"
            for host in result['hosts'][:20]:
                message += f"• {host['ip']}"
                if host.get('hostname'):
                    message += f" ({host['hostname']})"
                if host.get('open_ports'):
                    message += f" - {len(host['open_ports'])} ports"
                message += "\n"

            if len(result['hosts']) > 20:
                message += f"\n<i>...and {len(result['hosts']) - 20} more hosts</i>\n"
        else:
            message += "❌ No active hosts found\n"

        message += f"\n💡 Use /devices to see all discovered devices"

        send_telegram_message(message)

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")

def handle_capabilities_command():
    """Handle /capabilities command"""
    if not MODULAR_ENABLED or not CAPABILITIES:
        send_telegram_message("⚠️  Modular system not available")
        return
    
    message = get_telegram_status(CAPABILITIES)
    send_telegram_message(message)

def handle_status_command():
    """Handle /status command - Enhanced with health monitoring"""
    msg = "📊 <b>System Status</b>\n\n"

    # Get health info
    try:
        from scripts.health_monitor import get_health_status
        health = get_health_status()

        # Uptime
        msg += f"⏱️ <b>Uptime:</b> {health['uptime']['uptime_human']}\n"
        msg += f"🔄 <b>Boot:</b> {health['uptime']['boot_time']}\n\n"

        # Peer status
        peer = health['peer']
        peer_emoji = "🟢" if peer['healthy'] else "🔴"
        msg += f"{peer_emoji} <b>Peer ({peer['peer']}):</b> "
        if peer['healthy']:
            msg += "Online"
            if peer['local_reachable']:
                msg += " (local)"
            else:
                msg += " (Tailscale)"
        else:
            msg += "OFFLINE"
        msg += "\n\n"

        # Services
        msg += "<b>Services:</b>\n"
        for svc, active in health['services'].items():
            emoji = "🟢" if active else "🔴"
            msg += f"  {emoji} {svc}\n"
        msg += "\n"

    except Exception as e:
        msg += f"<i>Health monitor not available: {e}</i>\n\n"

    # Module status (original functionality)
    if MODULAR_ENABLED and CAPABILITIES and COMMAND_ROUTER:
        from module_loader import load_modules
        modules = load_modules(CAPABILITIES)
        msg += f"<b>Hardware:</b>\n"
        msg += f"  📶 WiFi: {len(CAPABILITIES.wifi_adapters)}\n"
        msg += f"  📡 BLE: {len(CAPABILITIES.ble_adapters)}\n"
        msg += f"  🔍 Sniffers: {len(CAPABILITIES.ble_sniffers)}\n"
    else:
        msg += "⚠️ Modular system not available\n"

    send_telegram_message(msg)

def handle_reload_command():
    """Handle /reload command"""
    send_telegram_message("📡 Rescanning hardware...")
    
    try:
        new_caps = determine_capabilities()
        save_capabilities(new_caps, CAPABILITIES_PATH)
        
        global CAPABILITIES, COMMAND_ROUTER
        CAPABILITIES = new_caps
        modules = load_modules(CAPABILITIES)
        COMMAND_ROUTER = CommandRouter(modules)
        
        send_telegram_message(
            "✅ Hardware rescanned!\n\n"
            f"WiFi: {len(new_caps.wifi_adapters)}\n"
            f"BLE: {len(new_caps.ble_adapters)}\n"
            f"BLE Sniffers: {len(new_caps.ble_sniffers)}\n\n"
            "Use <code>/capabilities</code> to see details"
        )
    except Exception as e:
        send_telegram_message(f"❌ Failed to reload: {e}")

# =====================================================
#  NEW LOCATION COMMANDS
# =====================================================

def handle_location_command(args: List[str]):
    """Route /location subcommands"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Core modules not available. Install registry.py, location.py, alert_modes.py to /opt/netpet/core/")
        return
    
    if not args:
        send_telegram_message(
            "<b>📍 Location Commands:</b>\n\n"
            "<code>/location add &lt;name&gt;</code> - Create baseline\n"
            "<code>/location compare &lt;name&gt;</code> - Check current vs expected\n"
            "<code>/location list</code> - Show all locations\n\n"
            "<i>Locations help NetPet know what devices belong where</i>"
        )
        return
    
    subcommand = args[0].lower()
    subargs = args[1:]
    
    if subcommand == 'add':
        handle_location_add_command(subargs)
    elif subcommand == 'compare':
        handle_location_compare_command(subargs)
    elif subcommand == 'list':
        handle_location_list_command()
    else:
        send_telegram_message(
            f"❌ Unknown location command: {subcommand}\n\n"
            "Valid: <code>add</code>, <code>compare</code>, <code>list</code>"
        )

def handle_location_add_command(args: List[str]):
    """Create a location baseline"""
    if not args:
        send_telegram_message(
            "❌ Usage: /location add &lt;name&gt; [description]\n\n"
            "<b>Examples:</b>\n"
            "<code>/location add home</code>\n"
            "<code>/location add work Office 5th floor</code>"
        )
        return
    
    location_name = args[0]
    description = " ".join(args[1:]) if len(args) > 1 else ""
    
    try:
        manager = LocationManager()
        
        if manager.get_location(location_name):
            send_telegram_message(f"❌ Location '{location_name}' already exists\n\nUse /location list to see all locations")
            return
        
        send_telegram_message(f"📡 Mapping location '{location_name}'...\n\n<i>Scanning all devices currently present...</i>")
        
        location_id = manager.create_location(location_name, description)
        location = manager.get_location(location_name)
        
        send_telegram_message(
            f"✅ Location '<b>{location_name}</b>' mapped!\n\n"
            f"📊 <b>Baseline:</b>\n"
            f"  • {location['expected_devices']} devices detected\n"
            f"  • Confidence: 1.0 (baseline)\n"
            f"  • Created: {location.get('created_at', 'just now')}\n\n"
            f"<i>Use <code>/location compare {location_name}</code> to check current state</i>"
        )
        
    except Exception as e:
        send_telegram_message(f"❌ Error creating location: {e}")

def handle_location_compare_command(args: List[str]):
    """Compare current to baseline"""
    if not args:
        send_telegram_message("❌ Usage: /location compare &lt;name&gt;")
        return
    
    location_name = args[0]
    
    try:
        manager = LocationManager()
        
        if not manager.get_location(location_name):
            send_telegram_message(f"❌ Location '{location_name}' not found\n\nUse <code>/location list</code> to see available locations")
            return
        
        comparison = manager.compare_to_baseline(location_name)
        
        msg = f"📍 Location: <b>{location_name}</b>\n\n"
        msg += f"<b>Summary:</b>\n"
        msg += f"  Expected: {comparison['expected_count']}\n"
        msg += f"  Current: {comparison['current_count']}\n"
        msg += f"  Matched: {len(comparison['matched'])} ✅\n"
        
        if comparison['new']:
            msg += f"  New: {len(comparison['new'])} 🚨\n"
        if comparison['missing']:
            msg += f"  Missing: {len(comparison['missing'])} ⚠️\n"
        msg += "\n"
        
        if comparison['new']:
            msg += f"<b>🚨 New Devices ({len(comparison['new'])}):</b>\n"
            for device in comparison['new'][:5]:
                vendor = device.get('vendor', 'Unknown')
                hostname = device.get('hostname', 'unknown')
                msg += f"  • <code>{device['mac']}</code>\n"
                msg += f"    {vendor} | {hostname}\n"
            if len(comparison['new']) > 5:
                msg += f"  <i>...and {len(comparison['new']) - 5} more</i>\n"
            msg += "\n"
        
        if comparison['missing']:
            msg += f"<b>⚠️ Missing Devices ({len(comparison['missing'])}):</b>\n"
            for device in comparison['missing'][:5]:
                hostname = device.get('hostname', 'unknown')
                msg += f"  • {hostname}\n"
            if len(comparison['missing']) > 5:
                msg += f"  <i>...and {len(comparison['missing']) - 5} more</i>\n"
        
        if comparison['new']:
            msg += f"\n<i>Use <code>/info &lt;mac&gt;</code> to investigate</i>"
        
        send_telegram_message(msg)
        
    except Exception as e:
        send_telegram_message(f"❌ Error comparing location: {e}")

def handle_location_list_command():
    """List all locations"""
    try:
        manager = LocationManager()
        locations = manager.list_locations()
        
        if not locations:
            send_telegram_message(
                "📍 No locations mapped yet\n\n"
                "Use <code>/location add &lt;name&gt;</code> to create one"
            )
            return
        
        msg = "<b>📍 Mapped Locations:</b>\n\n"
        
        for loc in locations:
            msg += f"<b>{loc['name']}</b>\n"
            msg += f"  • Devices: {loc.get('device_count', 0)}\n"
            msg += f"  • Created: {loc.get('created_at', 'unknown')}\n"
            msg += f"  • <code>/location compare {loc['name']}</code>\n\n"
        
        send_telegram_message(msg)
        
    except Exception as e:
        send_telegram_message(f"❌ Error listing locations: {e}")

# =====================================================
#  NEW ALERT MODE COMMANDS
# =====================================================

def handle_mode_command(args: List[str]):
    """Set or view alert mode"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Core modules not available")
        return
    
    try:
        manager = AlertManager()
        
        if not args:
            current_mode = manager.get_current_mode()
            description = manager.get_mode_description(current_mode)
            
            msg = f"<b>🔔 Current Alert Mode:</b>\n{description}\n\n"
            msg += "<b>Available Modes:</b>\n"
            
            for mode in ['silent', 'away', 'presence', 'always']:
                desc = manager.get_mode_description(mode)
                msg += f"  {desc}\n"
            
            msg += f"\n<i>Use <code>/mode &lt;name&gt;</code> to change</i>"
            send_telegram_message(msg)
            return
        
        new_mode = args[0].lower()
        
        if new_mode in ['silent', 'away', 'presence', 'always', 'custom']:
            if manager.set_mode(new_mode):
                description = manager.get_mode_description(new_mode)
                send_telegram_message(f"✅ Alert mode changed to:\n{description}")
            else:
                send_telegram_message(f"❌ Failed to set mode: {new_mode}")
        else:
            send_telegram_message(
                f"❌ Invalid mode: {new_mode}\n\n"
                "Valid: <code>silent</code>, <code>away</code>, <code>presence</code>, <code>always</code>"
            )
    
    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")

# =====================================================
#  NEW PRESENCE COMMAND
# =====================================================

def handle_presence_command():
    """Check user presence"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Core modules not available")
        return
    
    try:
        registry = DeviceRegistry()
        presence_devices = registry.get_presence_devices()
        
        if not presence_devices:
            send_telegram_message(
                "⚠️ No presence devices configured\n\n"
                "Add your phone MAC:\n"
                "<code>sqlite3 /opt/netpet/db/grimoire.db \"INSERT INTO presence_devices (device_type, mac, name, owner, priority) VALUES ('phone', 'YOUR_MAC', 'My Phone', 'golumino', 1);\"</code>"
            )
            return
        
        is_present = registry.is_user_present()
        
        msg = f"<b>👤 Presence Detection:</b>\n\n"
        msg += "✅ <b>You are HOME</b>\n\n" if is_present else "🚨 <b>You are AWAY</b>\n\n"
        msg += "<b>Tracked Devices:</b>\n"
        
        conn = registry.get_connection()
        
        for device in presence_devices:
            cursor = conn.execute("SELECT last_seen, datetime(last_seen) > datetime('now', '-5 minutes') as is_recent FROM devices WHERE mac = ?", (device['mac'],))
            row = cursor.fetchone()
            
            if row:
                status = "✅ Present" if row['is_recent'] else "❌ Away"
                msg += f"  {device['name']}: {status}\n"
                msg += f"    Last: {row['last_seen']}\n"
            else:
                msg += f"  {device['name']}: ⚠️ Never seen\n"
        
        conn.close()
        send_telegram_message(msg)
        
    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")

# =====================================================
#  NEW NODES COMMAND
# =====================================================

def handle_nodes_command():
    """List NetPet hardware nodes"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Core modules not available")
        return
    
    try:
        registry = DeviceRegistry()
        nodes = registry.get_all_nodes()
        
        if not nodes:
            send_telegram_message("⚠️ No NetPet nodes registered\n\nRun schema_extensions.sql")
            return
        
        msg = "<b>🖥️ NetPet Hardware Nodes:</b>\n\n"
        
        for node in nodes:
            status_emoji = "✅" if node['status'] == 'active' else "⚠️"
            msg += f"{status_emoji} <b>{node['device_name']}</b> ({node['device_class']})\n"
            msg += f"  IP: {node['tailscale_ip']}\n"
            msg += f"  Capabilities: {', '.join(node['capabilities'][:3])}\n\n"
        
        summary = registry.get_system_summary()
        msg += "<b>📊 System:</b>\n"
        msg += f"  Nodes: {summary['active_nodes']}\n"
        msg += f"  Devices: {summary['total_devices']}\n"
        msg += f"  Locations: {summary['locations']}\n"
        
        send_telegram_message(msg)
        
    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")

# =====================================================
#  HELP COMMAND (Extended)
# =====================================================

def handle_help_command():
    """Extended help with all commands - ACCURATE & TESTED"""

    message = "<b>🤖 NetPet Command Reference</b>\n\n"

    # CORE DEVICE MANAGEMENT
    message += "<b>📱 Device Management:</b>\n"
    message += "/devices - List YOUR devices\n"
    message += "/devices unknown - Unknown devices\n"
    message += "/devices all - All devices\n"
    message += "/info &lt;uid|mac&gt; - Device details\n"
    message += "/classify &lt;uid&gt; &lt;type&gt; - Set device type\n"
    message += "/tag &lt;uid&gt; &lt;tags&gt; - Tag device\n"
    message += "/note &lt;uid&gt; &lt;text&gt; - Add note\n"
    message += "/stats - Network statistics\n\n"

    # TRUST SYSTEM
    message += "<b>🔐 Trust System:</b>\n"
    message += "/trust &lt;uid&gt; - Mark as YOUR device\n"
    message += "/adopt &lt;uid&gt; - NetPet swarm device\n"
    message += "/allow &lt;uid&gt; - Guest/neighbor\n"
    message += "/ignore &lt;uid&gt; - Infrastructure\n"
    message += "/block &lt;uid&gt; - Block device\n"
    message += "/link &lt;uid1&gt; &lt;uid2&gt; - Link MACs\n\n"

    # INVESTIGATION & PEN TESTING
    message += "<b>🔍 Investigation:</b>\n"
    message += "/investigate &lt;uid&gt; - Full recon\n"
    message += "/wifi - WiFi commands\n"
    message += "/ble - BLE commands\n"
    message += "/web - Web pen testing\n"
    message += "/osint - OSINT tools\n"
    message += "/research - Bug bounty research\n"
    message += "/config - API keys & system config\n\n"

    # LOCATION & SECURITY
    message += "<b>📍 Location & Security:</b>\n"
    message += "/location - Location mapping\n"
    message += "/mode - Alert mode\n"
    message += "/presence - Check if home\n"
    message += "/stance - Security stance\n\n"

    # JOURNAL & AI
    message += "<b>📔 Journal & AI:</b>\n"
    message += "/journal - Daily journal\n"
    message += "/todo - Task management\n"
    message += "/ai - AI assistant\n"
    message += "/profile - User profiles\n\n"

    # SYSTEM
    message += "<b>🔧 System:</b>\n"
    message += "/scan - Network scan\n"
    message += "/nodes - Hardware status\n"
    message += "/capabilities - Show features\n"
    message += "/status - System status\n"
    message += "/logs - View logs\n\n"

    message += "<i>💡 Use any command without args for detailed help</i>"

    send_telegram_message(message)

# =====================================================
#  NEW INVESTIGATION COMMANDS
# =====================================================

def handle_investigate_command(args: List[str]):
    """Delegate to modular investigate_command handler"""
    try:
        from scripts.investigate_command import handle_investigate_command as investigate_handler

        def send_msg(text):
            send_telegram_message(text)

        investigate_handler(args, send_msg, get_db_connection)
    except ImportError as e:
        send_telegram_message(f'❌ Investigate module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ Investigate command error: {e}')

def handle_wifi_command(args: List[str]):
    """Delegate to modular wifi_command handler"""
    try:
        from scripts.wifi_command import handle_wifi_command as wifi_handler

        def send_msg(text):
            send_telegram_message(text)

        wifi_handler(args, send_msg, get_db_connection)
    except ImportError as e:
        send_telegram_message(f'❌ WiFi module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ WiFi command error: {e}')


def handle_ble_command(args: List[str]):
    """Delegate to modular ble_command handler"""
    try:
        from scripts.ble_command import handle_ble_command as ble_cmd_handler

        def send_msg(text):
            send_telegram_message(text)

        # Create BLE handler if available
        ble_handler = None
        if CORE_MODULES_AVAILABLE:
            ble_handler = BLEHandler(DB_PATH)

        ble_cmd_handler(args, send_msg, get_db_connection, resolve_device, ble_handler)
    except ImportError as e:
        send_telegram_message(f'❌ BLE module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ BLE command error: {e}')


def handle_web_command(args: List[str]):
    """Handle /web <subcommand> <target> [options]"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Web investigation features not available")
        return

    if not args:
        send_telegram_message(
            "🌐 <b>Web Investigation Commands</b>\n\n"
            "/web scan &lt;url&gt; - Quick fingerprint\n"
            "/web tech &lt;url&gt; - Technology detection\n"
            "/web dirs &lt;url&gt; - Directory brute force\n"
            "/web vulns &lt;url&gt; - Vulnerability scan\n"
            "/web headers &lt;url&gt; - Security headers check\n"
            "/web ssl &lt;url&gt; - SSL/TLS analysis\n\n"
            "<i>⚠️ Only scan targets you own or have permission to test!</i>"
        )
        return

    subcommand = args[0].lower()

    if len(args) < 2:
        send_telegram_message(f"❌ Usage: /web {subcommand} &lt;url&gt;")
        return

    target = args[1]

    # Normalize URL
    if not target.startswith('http'):
        target = f'http://{target}'

    try:
        from core.web_investigator import WebInvestigator
        investigator = WebInvestigator()

        if subcommand == 'scan' or subcommand == 'tech':
            send_telegram_message(f"🌐 Scanning <code>{target}</code>...")

            result = investigator.investigate_web(target, {
                'tech_fingerprint': True,
                'dir_scan': False,
                'vuln_scan': False,
                'ssl_test': False
            })

            tech = result.get('tech_stack', {})

            if tech.get('error'):
                send_telegram_message(f"❌ Scan failed: {tech['error']}")
                return

            message = f"🌐 <b>Web Technology Scan</b>\n\n"
            message += f"<b>Target:</b> {target}\n\n"

            if tech.get('server'):
                message += f"<b>Server:</b> {tech['server']}\n"

            if tech.get('cms'):
                message += f"<b>CMS:</b> {tech['cms']}\n"

            if tech.get('frameworks'):
                message += f"<b>Frameworks:</b> {', '.join(tech['frameworks'])}\n"

            if tech.get('languages'):
                message += f"<b>Languages:</b> {', '.join(tech['languages'])}\n"

            send_telegram_message(message)

        elif subcommand == 'dirs':
            send_telegram_message(
                f"🌐 Scanning directories on <code>{target}</code>...\n"
                f"<i>⚠️ This may take several minutes!</i>"
            )

            result = investigator.investigate_web(target, {
                'tech_fingerprint': False,
                'dir_scan': True,
                'vuln_scan': False,
                'ssl_test': False
            })

            dirs = result.get('directories', [])

            if not dirs or (len(dirs) == 1 and dirs[0].get('error')):
                error = dirs[0].get('error', 'No directories found') if dirs else 'No directories found'
                send_telegram_message(f"❌ {error}")
                return

            message = f"🌐 <b>Directory Scan Results</b>\n\n"
            message += f"<b>Target:</b> {target}\n"
            message += f"<b>Found:</b> {len(dirs)} paths\n\n"

            for item in dirs[:20]:  # Limit to 20
                path = item.get('path', item.get('url', ''))
                status = item.get('status', '200')
                size = item.get('size', 0)
                message += f"• <code>{path}</code> [{status}] ({size}B)\n"

            if len(dirs) > 20:
                message += f"\n... and {len(dirs) - 20} more"

            send_telegram_message(message)

        elif subcommand == 'vulns':
            send_telegram_message(
                f"🌐 Vulnerability scanning <code>{target}</code>...\n"
                f"<i>⚠️ This may take 5-10 minutes!</i>"
            )

            result = investigator.investigate_web(target, {
                'tech_fingerprint': False,
                'dir_scan': False,
                'vuln_scan': True,
                'ssl_test': False
            })

            vulns = result.get('vulnerabilities', [])

            if not vulns:
                send_telegram_message(f"✅ No vulnerabilities found on {target}")
                return

            message = f"⚠️ <b>Vulnerability Scan Results</b>\n\n"
            message += f"<b>Target:</b> {target}\n"
            message += f"<b>Found:</b> {len(vulns)} issues\n\n"

            for vuln in vulns[:10]:  # Limit to 10
                severity = vuln.get('severity', 'Unknown')
                title = vuln.get('title', 'Unknown')
                message += f"• [{severity}] {title}\n"

            if len(vulns) > 10:
                message += f"\n... and {len(vulns) - 10} more"

            send_telegram_message(message)

        elif subcommand == 'headers':
            send_telegram_message(f"🌐 Checking security headers on <code>{target}</code>...")

            import requests
            try:
                response = requests.get(target, timeout=10, allow_redirects=True)
                headers = response.headers

                message = f"🌐 <b>Security Headers</b>\n\n"
                message += f"<b>Target:</b> {target}\n"
                message += f"<b>Status:</b> {response.status_code}\n\n"

                # Check important security headers
                security_headers = {
                    'Strict-Transport-Security': '🔒 HSTS',
                    'Content-Security-Policy': '🛡️ CSP',
                    'X-Frame-Options': '🖼️ Frame Options',
                    'X-Content-Type-Options': '📄 Content Type',
                    'X-XSS-Protection': '🚫 XSS Protection',
                    'Referrer-Policy': '🔗 Referrer Policy'
                }

                for header, label in security_headers.items():
                    if header in headers:
                        message += f"✅ {label}: <code>{headers[header][:50]}</code>\n"
                    else:
                        message += f"❌ {label}: Missing\n"

                send_telegram_message(message)

            except Exception as e:
                send_telegram_message(f"❌ Failed to fetch headers: {e}")

        elif subcommand == 'ssl':
            if not target.startswith('https'):
                send_telegram_message("❌ SSL/TLS analysis requires HTTPS URL")
                return

            send_telegram_message(f"🌐 Analyzing SSL/TLS on <code>{target}</code>...")

            result = investigator.investigate_web(target, {
                'tech_fingerprint': False,
                'dir_scan': False,
                'vuln_scan': False,
                'ssl_test': True
            })

            ssl_info = result.get('ssl_info', {})

            if ssl_info.get('error'):
                send_telegram_message(f"❌ SSL analysis failed: {ssl_info['error']}")
                return

            message = f"🔒 <b>SSL/TLS Analysis</b>\n\n"
            message += f"<b>Target:</b> {target}\n\n"

            if ssl_info.get('protocols'):
                message += f"<b>Protocols:</b> {', '.join(ssl_info['protocols'])}\n"

            if ssl_info.get('ciphers'):
                message += f"<b>Ciphers:</b> {len(ssl_info['ciphers'])} supported\n"

            if ssl_info.get('vulnerabilities'):
                message += f"\n⚠️ <b>Vulnerabilities:</b>\n"
                for vuln in ssl_info['vulnerabilities'][:5]:
                    message += f"• {vuln}\n"

            send_telegram_message(message)

        else:
            send_telegram_message(f"❌ Unknown web subcommand: {subcommand}")

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")


def handle_osint_command(args: List[str]):
    """Delegate to modular osint_command handler"""
    try:
        from scripts.osint_command import handle_osint_command as osint_handler
        from core.osint_investigator import OSINTInvestigator

        def send_msg(text):
            send_telegram_message(text)

        def get_investigator():
            return OSINTInvestigator()

        osint_handler(args, send_msg, get_investigator)
    except ImportError as e:
        send_telegram_message(f'❌ OSINT module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ OSINT command error: {e}')


def handle_tag_command(args: List[str]):
    """Handle /tag <uid|mac> <tags>"""
    if not args or len(args) < 2:
        send_telegram_message("❌ Usage: /tag &lt;uid|mac&gt; &lt;tags&gt;\n\nExample: /tag a920 work,iot,trusted")
        return

    identifier = args[0]
    device = resolve_device(identifier)

    if not device:
        send_telegram_message(f"❌ Device {identifier} not found")
        return

    mac = device['mac']
    device_id = device['id']
    tags = ",".join(args[1:]).split(',')
    tags = [t.strip() for t in tags]

    conn = get_db_connection()
    cursor = conn.cursor()

    # Upsert metadata
    cursor.execute("""
        INSERT INTO device_metadata (device_id, user_id, tags, metadata)
        VALUES (?, 1, ?, '{}')
        ON CONFLICT(device_id, user_id) DO UPDATE SET
            tags = ?,
            updated_at = CURRENT_TIMESTAMP
    """, (device_id, json.dumps(tags), json.dumps(tags)))

    conn.commit()
    conn.close()

    send_telegram_message(f"✅ Tagged {mac} with: {', '.join(tags)}")


def handle_note_command(args: List[str]):
    """Handle /note <uid|mac> <text>"""
    if not args or len(args) < 2:
        send_telegram_message("❌ Usage: /note &lt;uid|mac&gt; &lt;text&gt;\n\nExample: /note a920 Heltec v3 Router")
        return

    identifier = args[0]
    note_text = " ".join(args[1:])

    device = resolve_device(identifier)
    if not device:
        send_telegram_message(f"❌ Device {identifier} not found")
        return

    device_id = device['id']
    mac = device['mac']

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get existing metadata
    cursor.execute("SELECT metadata FROM device_metadata WHERE device_id = ? AND user_id = 1", (device_id,))
    row = cursor.fetchone()

    metadata = json.loads(row[0]) if row and row[0] else {}

    # Add note with timestamp
    if 'notes' not in metadata:
        metadata['notes'] = []

    metadata['notes'].append({
        'text': note_text,
        'timestamp': datetime.now().isoformat()
    })

    # Update or insert metadata
    cursor.execute("SELECT id FROM device_metadata WHERE device_id = ? AND user_id = 1", (device_id,))
    existing = cursor.fetchone()

    if existing:
        cursor.execute("""
            UPDATE device_metadata
            SET metadata = ?, updated_at = CURRENT_TIMESTAMP
            WHERE device_id = ? AND user_id = 1
        """, (json.dumps(metadata), device_id))
    else:
        cursor.execute("""
            INSERT INTO device_metadata (device_id, user_id, metadata)
            VALUES (?, 1, ?)
        """, (device_id, json.dumps(metadata)))

    conn.commit()
    conn.close()

    send_telegram_message(f"✅ Note added to {mac}")


def handle_risk_command(args: List[str]):
    """Handle /risk <uid|mac> <level>"""
    if not args or len(args) < 2:
        send_telegram_message(
            "❌ Usage: /risk &lt;uid|mac&gt; &lt;level&gt;\n\n"
            "Levels: safe, monitor, investigate, block"
        )
        return

    identifier = args[0]
    risk_level = args[1].lower()

    valid_levels = ['safe', 'monitor', 'investigate', 'block']
    if risk_level not in valid_levels:
        send_telegram_message(f"❌ Invalid risk level. Use: {', '.join(valid_levels)}")
        return

    device = resolve_device(identifier)
    if not device:
        send_telegram_message(f"❌ Device {identifier} not found")
        return

    device_id = device['id']
    mac = device['mac']

    conn = get_db_connection()
    cursor = conn.cursor()

    # Upsert metadata
    cursor.execute("""
        INSERT INTO device_metadata (device_id, user_id, risk_level, metadata)
        VALUES (?, 1, ?, '{}')
        ON CONFLICT(device_id, user_id) DO UPDATE SET
            risk_level = ?,
            updated_at = CURRENT_TIMESTAMP
    """, (device_id, risk_level, risk_level))

    conn.commit()
    conn.close()

    emoji = {'safe': '✅', 'monitor': '👀', 'investigate': '🔍', 'block': '🚫'}.get(risk_level, '❓')
    send_telegram_message(f"{emoji} Risk level for {mac} set to: {risk_level}")


# =====================================================
#  TRUST SYSTEM COMMANDS
# =====================================================

def handle_trust_command(args: List[str]):
    """Mark device as TRUSTED (your personal device)"""
    if not TRUST_SYSTEM_AVAILABLE:
        send_telegram_message("❌ Trust system not available")
        return

    if not args:
        send_telegram_message(
            "Usage: /trust <uid> [-p]\n\n"
            "Mark device as TRUSTED (your personal device)\n"
            "-p flag enables presence tracking\n\n"
            "Example: /trust 1a3a -p"
        )
        return

    uid = args[0]
    enable_presence = '-p' in args

    result = trust_device(uid, enable_presence=enable_presence)
    send_telegram_message(result)


def handle_adopt_command(args: List[str]):
    """Mark device as ADOPTED (NetPet swarm member)"""
    if not TRUST_SYSTEM_AVAILABLE:
        send_telegram_message("❌ Trust system not available")
        return

    if not args:
        send_telegram_message(
            "Usage: /adopt <uid>\n\n"
            "Mark device as ADOPTED (NetPet swarm member)\n\n"
            "Example: /adopt 46ff"
        )
        return

    uid = args[0]
    result = adopt_device(uid)
    send_telegram_message(result)


def handle_allow_command(args: List[str]):
    """Mark device as ALLOWED (guest/neighbor)"""
    if not TRUST_SYSTEM_AVAILABLE:
        send_telegram_message("❌ Trust system not available")
        return

    if not args:
        send_telegram_message(
            "Usage: /allow <uid>\n\n"
            "Mark device as ALLOWED (guest/neighbor)\n"
            "Monitored but no presence tracking\n\n"
            "Example: /allow a1b2"
        )
        return

    uid = args[0]
    result = allow_device(uid)
    send_telegram_message(result)


def handle_ignore_command(args: List[str]):
    """Mark device(s) as IGNORED (infrastructure)"""
    if not TRUST_SYSTEM_AVAILABLE:
        send_telegram_message("❌ Trust system not available")
        return

    if not args:
        send_telegram_message(
            "Usage: /ignore <uid> [uid2] [uid3] ...\n\n"
            "Mark device(s) as IGNORED (infrastructure)\n"
            "No monitoring or alerts\n\n"
            "Examples:\n"
            "/ignore d601 - Ignore router\n"
            "/ignore cc49 3c26 7436 - Bulk ignore"
        )
        return

    result = ignore_device(args)
    send_telegram_message(result)


def handle_block_command(args: List[str]):
    """Mark device as BLOCKED (malicious)"""
    if not TRUST_SYSTEM_AVAILABLE:
        send_telegram_message("❌ Trust system not available")
        return

    if not args:
        send_telegram_message(
            "Usage: /block <uid> [-r reason] [-d]\n\n"
            "Mark device as BLOCKED (malicious)\n"
            "-r <reason> - Reason for blocking\n"
            "-d - Deauth from network\n\n"
            "Example: /block a1b2 -r \"Suspicious\""
        )
        return

    uid = args[0]
    reason = None
    deauth = '-d' in args

    # Extract reason if provided
    if '-r' in args:
        r_index = args.index('-r')
        if r_index + 1 < len(args):
            reason = args[r_index + 1]

    result = block_device(uid, reason=reason, deauth=deauth)
    send_telegram_message(result)


def handle_link_command(args: List[str]):
    """Manually link two MACs to same device"""
    if not TRUST_SYSTEM_AVAILABLE:
        send_telegram_message("❌ Trust system not available")
        return

    if len(args) < 2:
        send_telegram_message(
            "Usage: /link <mac1|uid1> <mac2|uid2>\n\n"
            "Manually link two MACs to same device\n"
            "Use when auto-linking fails\n\n"
            "Example: /link 1a3a 5566"
        )
        return

    identifier1 = args[0]
    identifier2 = args[1]

    result = link_devices(identifier1, identifier2)
    send_telegram_message(result)


def handle_journal_command(args: List[str]):
    """Delegate to modular journal_command handler"""
    try:
        from scripts.journal_command import handle_journal_command as journal_handler

        def send_msg(text):
            send_telegram_message(text)

        journal_handler(args, send_msg, get_db_connection)
    except ImportError as e:
        send_telegram_message(f'❌ Journal module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ Journal command error: {e}')


def handle_report_command(args: List[str]):
    """Handle /report - Generate daily report"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Report features not available")
        return

    send_telegram_message("📊 Generating daily report...")

    try:
        generator = DailyReportGenerator(DB_PATH)
        report = generator.generate_morning_report()
        message = generator.format_morning_report(report)

        # Save report
        report_id = generator.save_report(report)

        send_telegram_message(message)
        send_telegram_message(f"💾 Report saved (ID: {report_id})")

    except Exception as e:
        send_telegram_message(f"❌ Report generation failed: {str(e)}")


# =====================================================
#  TODO SYSTEM
# =====================================================

def handle_todo_command(args: List[str]):
    """Handle /todo command - Task management"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ TODO features not available")
        return

    from core.journal import Journal
    journal = Journal(DB_PATH)

    if not args:
        send_telegram_message(
            "✅ <b>TODO Commands</b>\n\n"
            "/todo add &lt;text&gt; - Create task\n"
            "/todo list - Show all tasks\n"
            "/todo mark &lt;id&gt; - Mark complete\n"
            "/todo rm &lt;id&gt; - Delete task\n\n"
            "<i>Examples:</i>\n"
            "• <code>/todo add Fix vendor lookup</code>\n"
            "• <code>/todo mark 42</code>\n"
            "• <code>/todo rm 43</code>"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'add':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /todo add &lt;text&gt;")
            return

        content = " ".join(args[1:])
        entry_id = journal.add_entry(content, entry_type='task')
        send_telegram_message(f"✅ Task added (ID: {entry_id})")

    elif subcommand == 'list':
        # Get all tasks
        conn = journal.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, content, status, created_at
            FROM journal_entries
            WHERE entry_type = 'task'
            ORDER BY
                CASE status
                    WHEN 'pending' THEN 1
                    WHEN 'complete' THEN 2
                    WHEN 'cancelled' THEN 3
                END,
                created_at DESC
        """)

        tasks = cursor.fetchall()
        conn.close()

        if not tasks:
            send_telegram_message("No tasks found")
            return

        # Group by status
        pending = [t for t in tasks if t['status'] == 'pending']
        complete = [t for t in tasks if t['status'] == 'complete']

        message = "✅ <b>TODO List</b>\n\n"

        if pending:
            message += "<b>📋 Pending:</b>\n"
            for task in pending:
                message += f"  [{task['id']}] {task['content']}\n"
            message += "\n"

        if complete:
            message += "<b>✔️ Complete:</b>\n"
            for task in complete[:5]:  # Show last 5 completed
                message += f"  [{task['id']}] {task['content']}\n"
            if len(complete) > 5:
                message += f"  <i>... and {len(complete) - 5} more</i>\n"

        send_telegram_message(message)

    elif subcommand == 'mark':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /todo mark &lt;id&gt;")
            return

        try:
            task_id = int(args[1])
        except ValueError:
            send_telegram_message("❌ Invalid task ID")
            return

        conn = journal.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE journal_entries
            SET status = 'complete'
            WHERE id = ? AND entry_type = 'task'
        """, (task_id,))

        if cursor.rowcount > 0:
            conn.commit()
            send_telegram_message(f"✅ Task {task_id} marked complete")
        else:
            send_telegram_message(f"❌ Task {task_id} not found")

        conn.close()

    elif subcommand == 'rm':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /todo rm &lt;id&gt;")
            return

        try:
            task_id = int(args[1])
        except ValueError:
            send_telegram_message("❌ Invalid task ID")
            return

        conn = journal.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM journal_entries
            WHERE id = ? AND entry_type = 'task'
        """, (task_id,))

        if cursor.rowcount > 0:
            conn.commit()
            send_telegram_message(f"✅ Task {task_id} deleted")
        else:
            send_telegram_message(f"❌ Task {task_id} not found")

        conn.close()

    else:
        send_telegram_message(f"❌ Unknown subcommand: {subcommand}")


# =====================================================
#  AI ASSISTANT COMMANDS
# =====================================================

def handle_analyze_command(args: List[str]):
    """
    Handle /analyze command - AI-powered device analysis

    Usage:
        /analyze <uid|mac>  → Send complete device dossier to AI for threat assessment
    """
    if not args:
        send_telegram_message(
            "❌ Usage: /analyze &lt;uid|mac&gt;\n\n"
            "Example: <code>/analyze e10d</code>\n\n"
            "Sends complete device intelligence to AI for:\n"
            "• Threat assessment\n"
            "• Behavioral analysis\n"
            "• Security recommendations\n"
            "• Classification suggestions"
        )
        return

    identifier = args[0]
    device = resolve_device(identifier)

    if not device:
        send_telegram_message(f"❌ Device <code>{identifier}</code> not found")
        return

    uid = str(device.get('uid', '????')).upper()
    send_telegram_message(f"🔍 Analyzing device <code>{uid}</code>...\n\n<i>Building intelligence dossier...</i>")

    try:
        # Build complete device dossier
        sys.path.insert(0, '/opt/netpet/core')
        from intelligence_engine import IntelligenceEngine

        engine = IntelligenceEngine()
        dossier = engine.build_device_dossier(device_id=device['id'])

        if 'error' in dossier:
            send_telegram_message(f"❌ Failed to build dossier: {dossier['error']}")
            return

        # Send to n8n AI workflow
        import requests

        n8n_webhook = "https://soft-emu-82.hooks.n8n.cloud/webhook-test/netpet_ai"

        payload = {
            'command': 'analyze',
            'device_uid': uid,
            'dossier': dossier,
            'request_type': 'device_analysis'
        }

        response = requests.post(n8n_webhook, json=payload, timeout=30)

        if response.status_code == 200:
            result = response.json()

            # Format AI response
            message = f"🤖 <b>AI Analysis: {uid}</b>\n\n"

            if 'analysis' in result:
                message += result['analysis']
            elif 'response' in result:
                message += result['response']
            else:
                message += "✅ Analysis complete. Check n8n workflow for results."

            # Add dossier summary
            dns_count = dossier.get('dns_activity', {}).get('total_queries', 0)
            risk_level = dossier.get('threat_assessment', {}).get('risk_level', 'unknown')

            message += f"\n\n<b>Intelligence Summary:</b>\n"
            message += f"• DNS Queries: {dns_count}\n"
            message += f"• Risk Level: {risk_level.upper()}\n"
            message += f"• Scans: {len(dossier.get('scan_history', {}).get('scans', []))}\n"

            send_telegram_message(message)
        else:
            send_telegram_message(f"⚠️ AI analysis request sent but got status {response.status_code}")

    except Exception as e:
        send_telegram_message(f"❌ Analysis failed: {e}")

def handle_ai_command(args: List[str]):
    """Handle /ai command - AI assistant"""
    if AI_PLUGIN_AVAILABLE and ai_plugin:
        ai_plugin.handle_ai_command(args)
    else:
        send_telegram_message("❌ AI Assistant not available. Check logs for details.")

def handle_profile_command(args: List[str]):
    """Delegate to scripts/profile_command.py"""
    try:
        from scripts.profile_command import handle_profile_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Profile command error: {e}")
        send_telegram_message(f"❌ Profile error: {str(e)[:100]}")


def handle_stance_command(args: List[str]):
    """Handle /stance command - view and control security stance"""
    if not STANCE_AVAILABLE:
        send_telegram_message("❌ Stance system not available")
        return

    engine = StanceEngine(device_hostname="lepotato")

    if not args:
        # Show current stance
        args = ['show']

    subcommand = args[0].lower()

    if subcommand == 'show' or subcommand == 'status':
        # Display current stance with details
        current = engine.get_current_stance()

        message = f"🎯 <b>Current Stance</b>\n\n"
        message += f"{current['emoji']} <b>{current['display_name']}</b>\n"
        message += f"Mode: {'🤖 Auto' if current['auto_mode'] else '🔒 Manual'}\n\n"

        message += f"<b>Configuration:</b>\n"
        message += f"• Scan Interval: {current['scan_interval']}s\n"
        message += f"• Alert Level: {current['alert_threshold']}\n"
        message += f"• AI Behavior: {current['ai_behavior']}\n\n"

        message += f"<b>Activity:</b>\n"
        message += f"• Scans Today: {current.get('scans_in_current_stance', 0)}\n"
        message += f"• Stance Changes: {current.get('stance_changes_today', 0)}\n"

        if current.get('trigger_reason'):
            message += f"• Last Change: {current['trigger_reason']}\n"

        if not current['auto_mode'] and current.get('manual_override_until'):
            message += f"\n⏰ Override expires: {current['manual_override_until'][:19]}\n"

        message += f"\n<b>Available Stances:</b>\n"
        message += "🟢 Dormant - Minimal monitoring\n"
        message += "🔵 Ambient - Background monitoring\n"
        message += "🟡 Attentive - Active monitoring\n"
        message += "🟠 Vigilant - High alert\n"
        message += "🔴 Guardian - Full defense\n"

        send_telegram_message(message)

    elif subcommand == 'set':
        # Manually set stance
        if len(args) < 2:
            send_telegram_message(
                "❌ Usage: /stance set &lt;stance&gt; [duration]\n\n"
                "Stances: dormant, ambient, attentive, vigilant, guardian\n"
                "Duration: minutes (optional, default = indefinite)"
            )
            return

        stance_name = args[1].lower()
        duration = None

        if len(args) >= 3:
            try:
                duration = int(args[2])
            except ValueError:
                send_telegram_message("❌ Duration must be a number (minutes)")
                return

        valid_stances = ['dormant', 'ambient', 'attentive', 'vigilant', 'guardian']
        if stance_name not in valid_stances:
            send_telegram_message(f"❌ Invalid stance. Choose: {', '.join(valid_stances)}")
            return

        engine.set_stance(stance_name, reason='manual', duration_minutes=duration)

        current = engine.get_current_stance()
        message = f"✅ Stance set to {current['emoji']} <b>{current['display_name']}</b>\n"
        message += f"Scan interval: {current['scan_interval']}s\n"

        if duration:
            message += f"⏰ Will auto-resume in {duration} minutes"
        else:
            message += "🔒 Manual mode (use /stance auto to resume)"

        send_telegram_message(message)

    elif subcommand == 'auto':
        # Resume automatic stance evaluation
        engine.resume_auto()
        current = engine.get_current_stance()

        message = f"✅ Auto mode resumed\n\n"
        message += f"Current stance: {current['emoji']} <b>{current['display_name']}</b>\n"
        message += f"Scan interval: {current['scan_interval']}s"

        send_telegram_message(message)

    elif subcommand == 'history':
        # Show recent stance changes
        conn = get_db_connection()
        try:
            cursor = conn.execute("""
                SELECT from_stance, to_stance, trigger_reason,
                       datetime(timestamp) as time
                FROM stance_history
                WHERE device_hostname = 'lepotato'
                ORDER BY timestamp DESC
                LIMIT 10
            """)

            rows = cursor.fetchall()

            if not rows:
                send_telegram_message("📊 No stance history yet")
                return

            message = "📊 <b>Recent Stance Changes</b>\n\n"

            for row in rows:
                from_stance = row[0] or 'init'
                to_stance = row[1]
                reason = row[2]
                time = row[3][:19]

                message += f"• {time}\n"
                message += f"  {from_stance} → <b>{to_stance}</b>\n"
                message += f"  Reason: {reason}\n\n"

            send_telegram_message(message)
        finally:
            conn.close()

    else:
        send_telegram_message(
            f"❌ Unknown subcommand: {subcommand}\n\n"
            "Available: show, set, auto, history"
        )


# =====================================================
#  MAIN COMMAND ROUTER
# =====================================================

def handle_hardware_command(args: List[str]):
    """Delegate to scripts/hardware_command.py"""
    try:
        from scripts.hardware_command import handle_hardware_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Hardware command error: {e}")
        send_telegram_message(f"❌ Hardware error: {str(e)[:100]}")


def handle_zigbee_command(args: List[str]):
    """Delegate to scripts/zigbee_command.py"""
    try:
        from scripts.zigbee_command import handle_zigbee_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Zigbee command error: {e}")
        send_telegram_message(f"❌ Zigbee error: {str(e)[:100]}")


def handle_claim_command(args: List[str]):
    """Delegate to scripts/claim_command.py"""
    try:
        from scripts.claim_command import handle_claim_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Claim command error: {e}")
        send_telegram_message(f"❌ Claim error: {str(e)[:100]}")


def handle_unclaim_command(args: List[str]):
    """Delegate to scripts/claim_command.py"""
    try:
        from scripts.claim_command import handle_unclaim_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Unclaim command error: {e}")
        send_telegram_message(f"❌ Unclaim error: {str(e)[:100]}")



def handle_rf_command(args: List[str]):
    """Delegate to scripts/rf_command.py"""
    try:
        from scripts.rf_command import handle_rf_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"RF command error: {e}")
        send_telegram_message(f"❌ RF error: {str(e)[:100]}")


def handle_health_command(args: List[str]):
    """Delegate to scripts/health_command.py"""
    try:
        from scripts.health_command import handle_health_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Health command error: {e}")
        send_telegram_message(f"❌ Health error: {str(e)[:100]}")

def handle_settings_command(args: List[str]):
    """Delegate to scripts/settings_command.py"""
    try:
        from scripts.settings_command import handle_settings_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Settings command error: {e}")
        send_telegram_message(f"❌ Settings error: {str(e)[:100]}")

def handle_zwave_command(args: List[str]):
    """Delegate to scripts/zwave_command.py"""
    try:
        from scripts.zwave_command import handle_zwave_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Z-Wave command error: {e}")
        send_telegram_message(f"❌ Z-Wave error: {str(e)[:100]}")

def handle_enemy_command(args: List[str]):
    """Delegate to scripts/enemy_command.py"""
    try:
        from scripts.enemy_command import handle_enemy_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Enemy command error: {e}")
        send_telegram_message(f"❌ Enemy error: {str(e)[:100]}")

def handle_network_command(args: List[str]):
    """Delegate to scripts/network_command.py"""
    try:
        from scripts.network_command import handle_network_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Network command error: {e}")
        send_telegram_message(f"❌ Network error: {str(e)[:100]}")

def handle_game_command(args: List[str]):
    """Delegate to scripts/game_command.py"""
    try:
        from scripts.game_command import handle_game_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Game command error: {e}")
        send_telegram_message(f"❌ Game error: {str(e)[:100]}")

def handle_sync_command(args: List[str]):
    """Delegate to scripts/sync_command.py"""
    try:
        from scripts.sync_command import handle_sync_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Sync command error: {e}")
        send_telegram_message(f"❌ Sync error: {str(e)[:100]}")

def handle_ceremony_command(args: List[str]):
    """Delegate to scripts/ceremony_command.py"""
    try:
        from scripts.ceremony_command import handle_ceremony_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Ceremony command error: {e}")
        send_telegram_message(f"❌ Ceremony error: {str(e)[:100]}")

def handle_auth_command(args: List[str]):
    """Delegate to scripts/auth_command.py"""
    try:
        from scripts.auth_command import handle_auth_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Auth command error: {e}")
        send_telegram_message(f"❌ Auth error: {str(e)[:100]}")

def handle_prefs_command(args: List[str]):
    """Delegate to scripts/prefs_command.py"""
    try:
        from scripts.prefs_command import handle_prefs_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Prefs command error: {e}")
        send_telegram_message(f"❌ Prefs error: {str(e)[:100]}")

def handle_sniff_command(args: List[str]):
    """Delegate to scripts/sniff_command.py - Live packet capture"""
    try:
        from scripts.sniff_command import handle_sniff_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Sniff command error: {e}")
        send_telegram_message(f"❌ Sniff error: {str(e)[:100]}")

def handle_audit_command(args: List[str]):
    """Delegate to scripts/audit_command.py - Security audit"""
    try:
        from scripts.audit_command import handle_audit_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Audit command error: {e}")
        send_telegram_message(f"❌ Audit error: {str(e)[:100]}")

def handle_ingest_command(args: List[str]):
    """Delegate to scripts/ingest_command.py - Document ingestion for AI"""
    try:
        from scripts.ingest_command import handle_ingest_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"Ingest command error: {e}")
        send_telegram_message(f"❌ Ingest error: {str(e)[:100]}")

def process_command(command_text: str):
    """Process incoming command"""
    parts = command_text.strip().split()
    
    if not parts:
        return
    
    command = parts[0].lower()
    args = parts[1:]
    
    # Core commands
    core_commands = ['/help', '/start', '/capabilities', '/status', '/reload', 
                    '/devices', '/info', '/classify', '/stats', '/scan',
                    '/location', '/mode', '/presence', '/nodes']
    
    # Check availability for modular commands
    if MODULAR_ENABLED and COMMAND_ROUTER and command not in core_commands:
        if not COMMAND_ROUTER.is_command_available(command):
            reason = COMMAND_ROUTER.get_unavailable_reason(command)
            suggestion = COMMAND_ROUTER.suggest_hardware(command)
            
            if suggestion:
                send_telegram_message(
                    f"❌ Command <code>{command}</code> not available\n\n"
                    f"💡 Need: {suggestion}\n\n"
                    f"Use <code>/capabilities</code> for available commands"
                )
                return
    
    # Route commands
    if command == '/devices':
        handle_devices_command(args)
    elif command == '/info':
        handle_info_command(args)
    elif command == '/stats':
        handle_stats_command()
    elif command == '/scan':
        handle_scan_command(args)
    elif command == '/classify':
        handle_classify_command(args)
    elif command == '/capabilities':
        handle_capabilities_command()
    elif command == '/status':
        handle_status_command()
    elif command == '/reload':
        handle_reload_command()
    elif command == '/help' or command == '/start':
        handle_help_command()
    elif command == '/logs':
        handle_logs_command(args)
    # NEW COMMANDS
    elif command == '/location':
        handle_location_command(args)
    elif command == '/mode':
        handle_mode_command(args)
    elif command == '/presence':
        handle_presence_command()
    elif command == '/nodes':
        handle_nodes_command()
    elif command == '/stance':
        handle_stance_command(args)
    # INVESTIGATION COMMANDS
    elif command == '/investigate':
        handle_investigate_command(args)
    elif command == '/wifi':
        handle_wifi_command(args)
    elif command == '/ble':
        handle_ble_command(args)
    elif command == '/web':
        handle_web_command(args)
    elif command == '/osint':
        handle_osint_command(args)
    elif command == '/tag':
        handle_tag_command(args)
    elif command == '/note':
        handle_note_command(args)
    elif command == '/risk':
        handle_risk_command(args)
    # TRUST SYSTEM COMMANDS
    elif command == '/trust':
        handle_trust_command(args)
    elif command == '/adopt':
        handle_adopt_command(args)
    elif command == '/allow':
        handle_allow_command(args)
    elif command == '/ignore':
        handle_ignore_command(args)
    elif command == '/block':
        handle_block_command(args)
    elif command == '/link':
        handle_link_command(args)
    # JOURNAL & REPORTS
    elif command == '/journal':
        handle_journal_command(args)
    elif command == '/todo':
        handle_todo_command(args)
    elif command == '/report':
        handle_report_command(args)
    # AI ASSISTANT
    elif command == '/ai':
        handle_ai_command(args)
    elif command == '/analyze':
        handle_analyze_command(args)
    elif command == '/profile':
        handle_profile_command(args)
    elif command == '/friend':
        handle_friend_command(args)
    elif command == '/account':
        handle_account_command(args)
    elif command == '/research':
        handle_research_command(args)
    elif command == '/config':
        handle_config_command(args)
    elif command == '/hardware':
        handle_hardware_command(args)
    elif command == '/zigbee':
        handle_zigbee_command(args)
    elif command == '/claim':
        handle_claim_command(args)
    elif command == '/unclaim':
        handle_unclaim_command(args)
    elif command == '/rf':
        handle_rf_command(args)
    elif command == '/health':
        handle_health_command(args)
    elif command == '/settings':
        handle_settings_command(args)
    elif command == '/zwave':
        handle_zwave_command(args)
    elif command == '/enemy':
        handle_enemy_command(args)
    elif command == '/network':
        handle_network_command(args)
    elif command == '/game':
        handle_game_command(args)
    elif command == '/sync':
        handle_sync_command(args)
    elif command == '/ceremony':
        handle_ceremony_command(args)
    elif command == '/auth':
        handle_auth_command(args)
    elif command == '/prefs':
        handle_prefs_command(args)
    elif command == '/sniff':
        handle_sniff_command(args)
    elif command == '/audit':
        handle_audit_command(args)
    elif command == '/ingest':
        handle_ingest_command(args)
    else:
        send_telegram_message(
            f"❌ Unknown command: {command}\n"
            f"Use /help for available commands"
        )

# =====================================================
#  MAIN
# =====================================================

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: telegram_bot.py '<command>'")
        print("Example: telegram_bot.py '/location list'")
        sys.exit(1)
    
    command = " ".join(sys.argv[1:])
    process_command(command)
# --- FRIEND COMMAND INTEGRATION ---
# Add this import at the appropriate location
def handle_friend_command(args: List[str]):
    """Delegate to modular friend_command handler"""
    try:
        from scripts.friend_command import handle_friend_command as friend_handler
        
        def send_msg(text):
            send_telegram_message(text)
        
        def resolve_dev(identifier):
            return resolve_device(identifier)
        
        friend_handler(args, send_msg, resolve_dev, get_db)
    except ImportError as e:
        send_telegram_message(f'❌ Friend module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ Friend command error: {e}')

# --- ACCOUNT COMMAND INTEGRATION ---
def handle_account_command(args: List[str]):
    """Delegate to modular account_command handler"""
    try:
        from scripts.account_command import handle_account_command as account_handler

        def send_msg(text):
            send_telegram_message(text)

        account_handler(args, send_msg, get_db)
    except ImportError as e:
        send_telegram_message(f'❌ Account module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ Account command error: {e}')

# --- RESEARCH COMMAND INTEGRATION ---
def handle_research_command(args: List[str]):
    """Delegate to modular research_command handler - Bug Bounty / OSINT Research"""
    try:
        from scripts.research_command import handle_research_command as research_handler

        def send_msg(text):
            send_telegram_message(text)

        research_handler(args, send_msg, get_db_connection)
    except ImportError as e:
        send_telegram_message(f'❌ Research module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ Research command error: {e}')


def handle_config_command(args: List[str]):
    """Delegate to modular config_command handler - API keys and system config"""
    try:
        from scripts.config_command import handle_config_command as config_handler

        def send_msg(text):
            send_telegram_message(text)

        config_handler(args, send_msg, get_db_connection)
    except ImportError as e:
        send_telegram_message(f'❌ Config module not available: {e}')
    except Exception as e:
        send_telegram_message(f'❌ Config command error: {e}')
