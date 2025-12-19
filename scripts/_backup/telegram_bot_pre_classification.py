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
except ImportError:
    print("⚠️  Core modules not found, location/presence features disabled")
    CORE_MODULES_AVAILABLE = False
    INVESTIGATION_AVAILABLE = False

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

def get_devices_by_classification(classification: str, limit=50, offset=0) -> List[Dict]:
    """Get devices by classification"""
    conn = get_db_connection()
    if not conn:
        return []
    
    cursor = conn.cursor()
    
    if classification == 'trusted':
        placeholders = ','.join('?' * len(SAFE_CLASSIFICATIONS))
        cursor.execute(f"""
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen, uid
            FROM devices
            WHERE classification IN ({placeholders})
            ORDER BY classification, last_seen DESC
            LIMIT ? OFFSET ?
        """, (*SAFE_CLASSIFICATIONS, limit, offset))
    elif classification == 'all':
        cursor.execute("""
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen, uid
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
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen, uid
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
            "uid": row[8]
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
                first_seen, last_seen, oui, notes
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
        "notes": device_row[10] if len(device_row) > 10 else None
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

def handle_devices_command(args: List[str]):
    """
    Handle /devices command
    
    Usage:
        /devices              → Show YOUR network (personal + infrastructure + netpet)
        /devices unknown      → Show unclassified devices
        /devices personal     → Show only personal devices
        /devices [page]       → Paginate results
    """
    classification = None  # None = show all YOUR devices
    page = 1
    per_page = 10
    
    if args:
        if args[0].isdigit():
            page = int(args[0])
        elif args[0].lower() in ['personal', 'infrastructure', 'netpet', 'unknown', 'blocked']:
            classification = args[0].lower()
            if len(args) > 1 and args[1].isdigit():
                page = int(args[1])
        else:
            send_telegram_message(
                "❌ Invalid classification\n\n"
                "Usage:\n"
                "<code>/devices</code> - Your network\n"
                "<code>/devices unknown</code> - Unclassified\n"
                "<code>/devices personal</code> - Personal only"
            )
            return
    
    offset = (page - 1) * per_page
    
    # Get devices
    if classification:
        devices = get_devices_by_classification(classification, per_page, offset)
        total = get_device_count(classification)
    else:
        # Show YOUR network (personal + infrastructure + netpet)
        devices = get_your_network_devices(per_page, offset)
        total = get_your_network_device_count()
    
    total_pages = (total + per_page - 1) // per_page
    
    if not devices:
        msg = f"No {classification if classification else 'network'} devices found"
        send_telegram_message(msg)
        return
    
    emoji_map = {
        'personal': '📱',
        'mesh': '📡',
        'gaming': '🎮',
        'pentest': '🔧',
        'netpet': '🤖',
        'infrastructure': '🏗️',
        'blocked': '⛔',
        'unknown': '❓'
    }
    
    # Build message with UIDs
    title = f"{'❓ Unknown' if classification == 'unknown' else '🏠 Your Network'} Devices"
    message = f"<b>{title}</b>\nPage {page}/{total_pages} ({total} total)\n\n"
    
    for device in devices:
        emoji = emoji_map.get(device.get('classification', 'unknown'), '❓')
        uid = str(device.get('uid', '????')).upper()
        mac = device.get('mac', 'unknown')
        vendor = device.get('vendor', 'Unknown')
        hostname = device.get('hostname', 'unknown')
        ip = device.get('ip', 'N/A')
        last_seen = device.get('last_seen', 'Never')

        # Format last seen
        status = "⚪"
        if last_seen and last_seen != 'Never':
            try:
                from datetime import datetime, timezone
                if 'T' in last_seen:
                    dt = datetime.fromisoformat(last_seen.replace('Z', '+00:00'))
                else:
                    dt = datetime.strptime(last_seen, '%Y-%m-%d %H:%M:%S')
                    dt = dt.replace(tzinfo=timezone.utc)

                now = datetime.now(timezone.utc)
                time_ago = (now - dt).total_seconds()

                if time_ago < 300:  # 5 minutes
                    status = "🟢 Online"
                elif time_ago < 3600:  # 1 hour
                    status = "🟡 Recent"
                else:
                    status = "⚪ Offline"
            except Exception as e:
                status = "⚪"

        message += (
            f"{emoji} <b>[{uid}]</b> {status}\n"
            f"   {vendor} | {hostname}\n"
            f"   IP: {ip}\n"
            f"   MAC: {mac}\n"
            f"   Last: {last_seen[:19] if len(last_seen) > 19 else last_seen}\n\n"
        )
    
    # Pagination
    if total_pages > 1:
        message += f"\n<i>Page {page}/{total_pages} - Use /devices {page+1} for next page</i>"
    
    send_telegram_message(message)


# ADD THESE HELPER FUNCTIONS:
def get_your_network_devices(limit: int = 10, offset: int = 0) -> List[Dict]:
    """Get devices classified as personal, infrastructure, or netpet"""
    conn = get_db_connection()
    if not conn:
        return []

    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM devices
        WHERE classification IN ('personal', 'infrastructure', 'netpet')
        ORDER BY last_seen DESC
        LIMIT ? OFFSET ?
    """, (limit, offset))
    devices = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return devices


def get_your_network_device_count() -> int:
    """Count devices in your network"""
    conn = get_db_connection()
    if not conn:
        return 0

    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) as count FROM devices
        WHERE classification IN ('personal', 'infrastructure', 'netpet')
    """)
    count = cursor.fetchone()[0]
    conn.close()
    return count


def get_device_by_uid(uid: str) -> Optional[Dict]:
    """Get device by UID (last 4 chars of MAC)"""
    conn = get_db_connection()
    if not conn:
        print(f"DEBUG: No DB connection for UID {uid}")
        return None

    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Try exact match first
    cursor.execute("""
        SELECT * FROM devices WHERE UPPER(uid) = UPPER(?)
    """, (uid,))
    row = cursor.fetchone()
    print(f"DEBUG: UID exact match for {uid}: {row is not None}")

    # If not found, try matching last 4 chars of MAC directly
    if not row:
        cursor.execute("""
            SELECT mac, uid FROM devices
            WHERE UPPER(REPLACE(REPLACE(mac, ':', ''), '-', '')) LIKE '%' || UPPER(?)
        """, (uid,))
        row = cursor.fetchone()
        print(f"DEBUG: UID MAC match for {uid}: {row is not None}")
        if row:
            print(f"DEBUG: Found MAC: {row[0]}, UID: {row[1]}")

    conn.close()

    if row:
        return dict(row)

    print(f"DEBUG: No device found for UID {uid}")
    return None

def handle_info_command(args: List[str]):
    """Handle /info command - supports UID or MAC"""
    if not args:
        send_telegram_message("❌ Usage: /info &lt;uid|mac&gt;\n\n"
                            "Example: <code>/info e10d</code> or <code>/info AA:BB:CC:DD:EE:FF</code>")
        return

    identifier = args[0].upper()

    # Check if it's a UID (4 hex chars) or MAC address
    if len(identifier) == 4 and all(c in '0123456789ABCDEF' for c in identifier):
        # It's a UID, look up by UID
        device = get_device_by_uid(identifier)
    else:
        # It's a MAC address
        device = get_device_details(identifier)

    if not device:
        send_telegram_message(f"❌ Device <code>{identifier}</code> not found")
        return
    
    classification = device['classification']
    mac = device['mac']
    uid = str(device.get('uid', '????')).upper()

    status_emoji = {
        'personal': '📱',
        'infrastructure': '🏗️',
        'netpet': '🤖',
        'blocked': '⛔',
        'unknown': '❓'
    }.get(classification, '❓')

    message = f"<b>{status_emoji} Device Information</b>\n\n"
    message += f"<b>UID:</b> <code>{uid}</code>\n"
    message += f"<b>MAC:</b> <code>{mac}</code>\n"
    message += f"<b>IP:</b> {device['ip']}\n"
    message += f"<b>Vendor:</b> {device['vendor']}\n"
    message += f"<b>Hostname:</b> {device['hostname']}\n"

    if device.get('label'):
        message += f"<b>Label:</b> {device['label']}\n"

    message += f"<b>Classification:</b> {classification}\n\n"
    message += f"<b>Timeline:</b>\n"
    message += f"First seen: {device['first_seen']}\n"
    message += f"Last seen: {device['last_seen']}\n"
    message += f"Total sightings: {device.get('sighting_count', 0)}\n\n"

    message += "<i>Quick Actions:</i>\n"
    message += f"<code>/classify {uid} personal My Device</code>\n"
    message += f"<code>/classify {uid} infrastructure Router</code>\n"
    message += f"<code>/classify {uid} blocked</code>\n"

    if MODULAR_ENABLED and COMMAND_ROUTER and COMMAND_ROUTER.is_command_available('/investigate'):
        message += f"<code>/investigate {uid}</code>\n"

    send_telegram_message(message)

def handle_classify_command(args: List[str]):
    """Handle /classify command - supports UID or MAC, with optional location"""
    if len(args) < 2:
        send_telegram_message(
            "❌ Usage: /classify &lt;uid|mac&gt; &lt;type&gt; [location]\n\n"
            "<b>Types:</b>\n"
            "• <code>personal</code> 📱 - Your devices\n"
            "• <code>mesh</code> 📡 - Mesh network devices\n"
            "• <code>gaming</code> 🎮 - Gaming devices\n"
            "• <code>pentest</code> 🔧 - Pen testing tools\n"
            "• <code>netpet</code> 🤖 - NetPet devices\n"
            "• <code>infrastructure</code> 🏗️ - Network equipment\n"
            "• <code>router</code> 🌐 - Routers/Access Points\n"
            "• <code>blocked</code> ⛔ - Block device\n"
            "• <code>unknown</code> ❓ - Reset to unknown\n\n"
            "<b>Examples:</b>\n"
            "<code>/classify e10d personal home</code>\n"
            "<code>/classify AA:BB:CC:DD:EE:FF router office</code>\n"
            "<code>/classify e10d infrastructure</code>"
        )
        return

    identifier = args[0].upper()
    classification = args[1].lower()
    location = " ".join(args[2:]) if len(args) > 2 else None

    if classification not in ALL_CLASSIFICATIONS:
        send_telegram_message(
            f"❌ Invalid classification: {classification}\n\n"
            "Valid types: personal, mesh, gaming, pentest, netpet, infrastructure, router, blocked, unknown"
        )
        return

    # Resolve UID to MAC if needed
    if len(identifier) == 4 and all(c in '0123456789ABCDEF' for c in identifier):
        device = get_device_by_uid(identifier)
        if not device:
            send_telegram_message(f"❌ Device with UID <code>{identifier}</code> not found\n\n"
                                f"Try: <code>/info {identifier}</code> to check if device exists")
            return
        mac = device['mac']
        send_telegram_message(f"🔍 Found device: <code>{mac}</code>\nClassifying...")
    else:
        mac = identifier

    # Classify the device (location goes in label field for now)
    if classify_device(mac, classification, location):
        emoji = {
            'personal': '📱',
            'mesh': '📡',
            'gaming': '🎮',
            'pentest': '🔧',
            'netpet': '🤖',
            'infrastructure': '🏗️',
            'blocked': '⛔',
            'unknown': '❓'
        }.get(classification, '✅')

        msg = f"{emoji} Device <code>{identifier}</code> classified as <b>{classification}</b>"
        if location:
            msg += f" at <b>{location}</b>"
        send_telegram_message(msg)
    else:
        send_telegram_message(f"❌ Failed to classify device <code>{identifier}</code>\n\n"
                            f"MAC: <code>{mac}</code>\n"
                            f"This usually means the device doesn't exist in the database.")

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
    """Handle /scan command"""
    scan_type = args[0] if args else 'all'
    
    if MODULAR_ENABLED and COMMAND_ROUTER:
        if scan_type == 'ble' and not COMMAND_ROUTER.is_command_available('/scan'):
            suggestion = COMMAND_ROUTER.suggest_hardware('/scan ble')
            send_telegram_message(
                f"❌ BLE scanning not available\n\n"
                f"💡 Need: {suggestion}\n\n"
                f"Use <code>/capabilities</code> to see what's available"
            )
            return
    
    send_telegram_message("🔍 Starting network scan...")
    
    try:
        hostname = subprocess.check_output(['hostname'], text=True).strip()
        
        if 'pizero' in hostname:
            script = '/opt/netpet/scripts/pizero_scanner.sh'
        else:
            script = '/opt/netpet/scripts/lepotato_scanner.sh'
        
        result = subprocess.run([script], capture_output=True, text=True, timeout=60)
        
        if result.returncode == 0:
            send_telegram_message("✅ Scan complete! Use /devices to see results.")
        else:
            send_telegram_message(f"❌ Scan failed:\n<code>{result.stderr}</code>")
    
    except Exception as e:
        send_telegram_message(f"❌ Error running scan: {e}")

def handle_capabilities_command():
    """Handle /capabilities command"""
    if not MODULAR_ENABLED or not CAPABILITIES:
        send_telegram_message("⚠️  Modular system not available")
        return
    
    message = get_telegram_status(CAPABILITIES)
    send_telegram_message(message)

def handle_status_command():
    """Handle /status command"""
    if not MODULAR_ENABLED or not CAPABILITIES or not COMMAND_ROUTER:
        send_telegram_message("⚠️  Modular system not available")
        return
    
    from module_loader import load_modules
    modules = load_modules(CAPABILITIES)
    message = get_system_status(modules, CAPABILITIES)
    send_telegram_message(message)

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
    """Extended help with all commands"""
    if MODULAR_ENABLED and COMMAND_ROUTER:
        from module_loader import generate_telegram_help, load_modules
        modules = load_modules(CAPABILITIES)
        message = generate_telegram_help(modules)
    else:
        message = "<b>🤖 NetPet Bot Commands</b>\n\n"
    
    message += "\n<b>📍 Location & Security:</b>\n"
    message += "/location add &lt;name&gt; - Map location\n"
    message += "/location compare &lt;name&gt; - Check anomalies\n"
    message += "/location list - Show locations\n"
    message += "/mode [mode] - Alert mode (silent/away/presence/always)\n"
    message += "/presence - Check if you're home\n"
    message += "/nodes - NetPet hardware status\n\n"
    
    message += "<b>📱 Devices:</b>\n"
    message += "/devices [type] - List devices\n"
    message += "/info &lt;mac&gt; - Device details\n"
    message += "/classify &lt;mac&gt; &lt;type&gt; - Classify device\n"
    message += "/stats - Network statistics\n"
    message += "/tag &lt;mac&gt; &lt;tags&gt; - Tag device\n"
    message += "/note &lt;mac&gt; &lt;text&gt; - Add note\n"
    message += "/risk &lt;mac&gt; &lt;level&gt; - Set risk level\n\n"

    message += "<b>🔍 Investigation:</b>\n"
    message += "/investigate &lt;mac&gt; [duration] - Capture & analyze\n"
    message += "/wifi scan - Scan WiFi devices\n"
    message += "/wifi detailed - Detailed WiFi scan\n"
    message += "/wifi sniff &lt;mac&gt; - Capture WiFi traffic\n"
    message += "/ble scan - Scan BLE devices\n"
    message += "/ble detailed - Detailed BLE scan\n"
    message += "/ble sniff &lt;mac&gt; - Capture BLE traffic\n\n"

    message += "<b>📔 Journal & Reports:</b>\n"
    message += "/journal add &lt;text&gt; - Add journal entry\n"
    message += "/journal list [project] - List entries\n"
    message += "/journal summary - Daily summary\n"
    message += "/report - Generate daily report\n\n"

    message += "<b>🔧 System:</b>\n"
    message += "/scan - Network scan\n"
    message += "/capabilities - Show hardware\n"
    message += "/status - System status\n"
    message += "/reload - Rescan hardware\n"

    send_telegram_message(message)

# =====================================================
#  NEW INVESTIGATION COMMANDS
# =====================================================

def handle_investigate_command(args: List[str]):
    """
    Handle /investigate command with full pen testing suite

    Usage:
        /investigate <UID|MAC> [flags] [duration]

    Flags:
        -d    Deauth attack
        -w    WiFi pcap capture
        -b    BLE pcap capture
        -p    Port scan (nmap)
        -v    Vulnerability scan
        -a    ADVANCED output (verbose + AI insights)

    Examples:
        /investigate e10d              → Basic recon
        /investigate e10d -d           → Deauth + recon
        /investigate e10d -dwb         → Full attack
        /investigate e10d -dwbpv -a 120 → Everything, 120s duration
    """
    if not INVESTIGATION_AVAILABLE:
        send_telegram_message("❌ Investigation suite not available")
        return

    if not args:
        send_telegram_message(
            "🔍 <b>NetPet Investigation Suite</b>\n\n"
            "<b>Usage:</b>\n"
            "<code>/investigate &lt;UID|MAC&gt; [flags] [--preset] [duration]</code>\n\n"
            "<b>Flags:</b>\n"
            "  <code>-d</code>  Deauth attack\n"
            "  <code>-w</code>  WiFi pcap\n"
            "  <code>-b</code>  BLE pcap\n"
            "  <code>-p</code>  Port scan (~30s)\n"
            "  <code>-v</code>  Vuln scan (⚠️ 5-10 min!)\n"
            "  <code>-a</code>  ADVANCED output (verbose + AI insights)\n\n"
            "<b>Presets:</b>\n"
            "  <code>--preset quick</code>     Fast scan (no vuln)\n"
            "  <code>--preset full</code>      Everything (-dwbpva)\n"
            "  <code>--preset stealth</code>   Passive only (no deauth)\n\n"
            "<b>Examples:</b>\n"
            "<code>/investigate e10d</code>\n"
            "<code>/investigate e10d --preset full</code>\n"
            "<code>/investigate e10d -dwbpv -a 120</code>"
        )
        return

    # Preset definitions
    PRESETS = {
        'quick': 'wp',      # WiFi + port scan (fast)
        'full': 'dwbpv',    # Everything (removed 'a' since it's now advanced flag)
        'stealth': 'wpb',   # No deauth (passive)
    }

    # Parse arguments - flexible flag order + presets
    identifier = None
    flags = ""
    duration = 60
    preset = None
    advanced_mode = False  # Track ADVANCED mode separately

    i = 0
    while i < len(args):
        arg = args[i]
        if arg == '--preset' and i + 1 < len(args):
            preset = args[i + 1].lower()
            i += 2
        elif arg == '--advanced' or arg == '--verbose':
            # Alternative ways to trigger advanced mode
            advanced_mode = True
            i += 1
        elif arg.startswith('-') and not arg.startswith('--'):
            # Make flag parsing case-insensitive
            arg_lower = arg.lower()

            # Check for ADVANCED flag (lowercase a or capital A)
            if 'a' in arg_lower:
                advanced_mode = True
                # Remove both 'a' and 'A' from flags
                arg_lower = arg_lower.replace('a', '')

            # Collect remaining flags (remove dash) - all lowercase now
            remaining = arg_lower[1:]  # Remove leading dash
            if remaining:  # If there are other flags left
                flags += remaining
            i += 1
        elif arg.isdigit():
            duration = int(arg)
            i += 1
        elif not identifier:
            identifier = arg.upper()  # First non-flag/non-number is the device (uppercase for UID)
            i += 1
        elif arg.lower() in PRESETS:
            # Named preset without --preset flag: /investigate e10d full
            preset = arg.lower()
            i += 1
        else:
            i += 1

    # Apply preset if specified
    if preset:
        if preset in PRESETS:
            flags = PRESETS[preset]
        else:
            send_telegram_message(f"❌ Unknown preset: {preset}\nAvailable: quick, full, stealth")
            return

    # ADVANCED mode = verbose output ONLY (don't change flags)
    # User can combine: /investigate 3FBB -A -p (advanced + port scan)
    # Or use preset: /investigate 3FBB --preset full (all scans, no advanced output)

    if not identifier:
        send_telegram_message("❌ No device identifier provided")
        return

    # Build status message with detailed flag breakdown
    status_msg = f"🔍 <b>Starting Investigation</b>\n\n"
    status_msg += f"Target: <code>{identifier}</code>\n"

    # Show what flags will do
    if flags or advanced_mode:
        flag_actions = []
        if 'd' in flags:
            flag_actions.append("Deauth")
        if 'w' in flags:
            flag_actions.append("WiFi pcap")
        if 'b' in flags:
            flag_actions.append("BLE pcap")
        if 'p' in flags:
            flag_actions.append("Port scan")
        if 'v' in flags:
            flag_actions.append("Vuln scan")
        if advanced_mode:
            flag_actions.append("ADVANCED output")

        if flag_actions:
            status_msg += f"Actions: {', '.join(flag_actions)}\n"
        else:
            status_msg += f"Actions: Basic recon\n"
    else:
        status_msg += f"Actions: Basic recon\n"

    # Only show duration if doing pcap
    if 'w' in flags or 'b' in flags:
        status_msg += f"Capture: {duration}s\n"

    # Time estimate
    if 'v' in flags:
        status_msg += f"⚠️ Estimated: 5-10 minutes (vuln scan)\n"
    elif 'p' in flags:
        status_msg += f"Estimated: ~1 minute\n"
    elif 'w' in flags or 'b' in flags:
        status_msg += f"Estimated: ~{duration}s\n"
    else:
        status_msg += f"Estimated: ~30s\n"

    status_msg += f"\n<i>Please wait...</i>"

    send_telegram_message(status_msg)

    # Execute investigation with error handling
    try:
        suite = InvestigationSuite()
        results = suite.investigate(identifier, flags, duration, advanced=advanced_mode)

        if not results['success']:
            send_telegram_message(f"❌ {results.get('error', 'Investigation failed')}")
            return
    except Exception as e:
        send_telegram_message(f"❌ Investigation failed: {str(e)}")
        print(f"ERROR in investigation: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # Format results
    device = results['device']
    recon = results.get('recon', {})

    # ADVANCED mode header
    if advanced_mode:
        message = f"🔍 <b>ADVANCED INVESTIGATION</b>\n\n"
    else:
        message = f"✅ <b>Investigation Complete</b>\n\n"

    # Target Header
    message += f"<b>🎯 Target:</b>\n"
    message += f"  UID: <code>{device['uid'].upper()}</code>\n"
    message += f"  MAC: <code>{device['mac']}</code>\n"
    message += f"  Vendor: {device['vendor']}\n"

    # ADVANCED: Show hostname
    if advanced_mode and device.get('hostname') and device['hostname'] != 'unknown':
        message += f"  Hostname: {device['hostname']}\n"

    message += f"  IP: {device['ip']}\n\n"

    # Device Intelligence
    intel = recon.get('device_intel', {})
    if intel:
        message += "<b>📋 Device Profile:</b>\n"
        if intel.get('classification'):
            message += f"  • Type: {intel['classification']}\n"
        if intel.get('days_known'):
            days = int(intel['days_known'])
            message += f"  • Known for: {days} days\n"
        if intel.get('total_sightings'):
            sightings = intel['total_sightings']
            message += f"  • Sightings: {sightings}\n"

            # ADVANCED: Show sightings per day
            if advanced_mode and days > 0:
                avg_per_day = sightings / days
                message += f"  • Average: {avg_per_day:.1f}/day\n"

        # ADVANCED: Show first/last seen
        if advanced_mode:
            if intel.get('first_seen'):
                message += f"  • First Seen: {intel['first_seen'][:19]}\n"
            if intel.get('last_seen'):
                message += f"  • Last Seen: {intel['last_seen'][:19]}\n"

        message += "\n"

    # WiFi Details (Enhanced)
    wifi = recon.get('wifi')
    if wifi and 'error' not in wifi:
        message += "<b>📡 WiFi:</b>\n"
        message += f"  • IP: {wifi.get('ip', 'N/A')}\n"

        if wifi.get('vendor'):
            message += f"  • Vendor: {wifi['vendor']}\n"

        # Signal strength
        if wifi.get('signal_strength'):
            signal = wifi['signal_strength']
            message += f"  • Signal: {signal} dBm\n"

        # SSID if available
        if wifi.get('ssid'):
            message += f"  • SSID: {wifi['ssid']}\n"

        # Channel
        if wifi.get('channel'):
            message += f"  • Channel: {wifi['channel']}\n"

        message += "\n"

    # BLE Details (Enhanced)
    ble = recon.get('ble')
    if ble and 'error' not in ble:
        message += "<b>📱 BLE:</b>\n"

        if ble.get('name'):
            message += f"  • Name: {ble['name']}\n"

        if ble.get('rssi'):
            message += f"  • Signal: {ble['rssi']} dBm\n"

        # Services
        if ble.get('services'):
            services = ble['services']
            if isinstance(services, list) and len(services) > 0:
                message += f"  • Services: {len(services)}\n"
                # Show first 3 service UUIDs
                for svc in services[:3]:
                    if isinstance(svc, str):
                        message += f"    - {svc}\n"
                if len(services) > 3:
                    message += f"    ... and {len(services) - 3} more\n"

        # Manufacturer data
        if ble.get('manufacturer_data'):
            message += f"  • Manufacturer Data: Present\n"

        message += "\n"

    # Network Info (Enhanced)
    net = recon.get('network', {})
    if net.get('hostname') or net.get('mac_vendor') or net.get('open_ports'):
        message += "<b>🌐 Network:</b>\n"

        if net.get('hostname'):
            message += f"  • Hostname: {net['hostname']}\n"

        if net.get('mac_vendor'):
            message += f"  • MAC Vendor: {net['mac_vendor']}\n"

        if net.get('open_ports'):
            ports_preview = ', '.join(str(p) for p in net['open_ports'][:5])
            if len(net['open_ports']) > 5:
                ports_preview += f" (+{len(net['open_ports']) - 5} more)"
            message += f"  • Open Ports: {ports_preview}\n"

        message += "\n"

    # Port Scan Results
    if results.get('analysis', {}).get('network'):
        network = results['analysis']['network']

        if network.get('ports'):
            ports_data = network['ports']

            # Check for errors first
            if ports_data.get('error'):
                message += f"<b>🔓 Port Scan:</b>\n  ❌ {ports_data['error']}\n\n"
            # Show services with versions
            elif ports_data.get('services') and len(ports_data['services']) > 0:
                message += "<b>🔓 Open Ports & Services:</b>\n"

                # Show scan config in ADVANCED mode
                if advanced_mode and ports_data.get('scan_config'):
                    config = ports_data['scan_config']
                    message += f"  <i>Scan: {config.get('description', 'Standard')}</i>\n"

                # Show fallback info if used
                if ports_data.get('fallback_used'):
                    method = ports_data.get('fallback_method', 'aggressive')
                    message += f"  <i>🔄 Fallback used: {method}</i>\n"

                for svc in ports_data['services'][:10]:  # Top 10
                    port = svc['port']
                    service = svc['service']
                    version = svc.get('version', '')
                    if version:
                        message += f"  • {port}: {service} ({version})\n"
                    else:
                        message += f"  • {port}: {service}\n"

                # Show OS detection if available (from fallback)
                if ports_data.get('os_detection'):
                    os_info = ports_data['os_detection']
                    if os_info.get('os_match'):
                        accuracy = f" ({os_info['accuracy']}%)" if os_info.get('accuracy') else ""
                        message += f"  • OS: {os_info['os_match']}{accuracy}\n"

                message += "\n"
            elif ports_data.get('open_ports') and len(ports_data['open_ports']) > 0:
                message += f"<b>🔓 Open Ports:</b> {', '.join(map(str, ports_data['open_ports']))}\n\n"
            elif ports_data.get('status') == 'complete':
                # Scan completed but found no open ports
                message += "<b>🔓 Port Scan:</b>\n"

                # Show scan config in ADVANCED mode
                if advanced_mode and ports_data.get('scan_config'):
                    config = ports_data['scan_config']
                    message += f"  <i>Scan: {config.get('description', 'Standard')}</i>\n"

                message += "  🛡️ No open ports detected\n"
                message += "  • Target has strong firewall\n"
                if not advanced_mode:
                    message += "  • Try advanced mode (-A) for more thorough scan\n"
                else:
                    message += "  • Even aggressive scan found nothing (very secure!)\n"
                message += "\n"

        # Vulnerability Scan Results
        if network.get('vulnerabilities'):
            vuln = network['vulnerabilities']

            if vuln.get('status') == 'complete':
                summary = vuln.get('summary', {})
                cves = vuln.get('cves', [])
                vulns = vuln.get('vulnerabilities', [])

                message += "<b>🛡️ Vulnerability Scan:</b>\n"

                # Show scan config in ADVANCED mode
                if advanced_mode and vuln.get('scan_config'):
                    config = vuln['scan_config']
                    message += f"  <i>Scan: {config.get('description', 'Standard')}</i>\n"

                # Summary
                if summary:
                    message += f"  • Services: {summary.get('service_count', 0)}\n"
                    message += f"  • CVEs Found: {summary.get('cve_count', 0)}\n"
                    message += f"  • Vulnerabilities: {summary.get('vuln_count', 0)}\n\n"

                # Show CVEs with links
                if cves:
                    message += "<b>⚠️ CVEs Detected:</b>\n"
                    for cve in cves[:5]:  # Top 5
                        cve_id = cve['id']
                        score = cve.get('score')
                        # Create NVD link
                        cve_url = f"https://nvd.nist.gov/vuln/detail/{cve_id}"
                        if score:
                            message += f"  • <a href='{cve_url}'>{cve_id}</a> (Score: {score})\n"
                        else:
                            message += f"  • <a href='{cve_url}'>{cve_id}</a>\n"
                    if len(cves) > 5:
                        message += f"  • ... and {len(cves) - 5} more\n"
                    message += "\n"

                # Show ALL vulnerabilities (no limit)
                if vulns:
                    message += "<b>🔍 Vulnerabilities:</b>\n"
                    for v in vulns:  # Show ALL
                        severity = v.get('severity', 'UNKNOWN')
                        score = v.get('score', '')
                        vuln_id = v.get('id', '')
                        vuln_url = v.get('url', '')
                        vuln_name = v.get('name', vuln_id[:8] if vuln_id else 'Unknown')

                        emoji = '🔴' if severity == 'CRITICAL' else '🟠' if severity == 'HIGH' else '🟡'

                        # Format: emoji SEVERITY: [Name](URL) (Score)
                        #         ID: `full_id` (for copying)
                        if vuln_url:
                            message += f"  {emoji} {severity}: <a href='{vuln_url}'>{vuln_name}</a> ({score})\n"
                        else:
                            message += f"  {emoji} {severity}: {vuln_name} ({score})\n"

                        # Show full ID in monospace for copying
                        if vuln_id:
                            message += f"     ID: <code>{vuln_id}</code>\n"
                    message += "\n"

                # If nothing found
                if not cves and not vulns:
                    message += "  ✅ No major vulnerabilities detected\n\n"

            elif vuln.get('error'):
                message += f"<b>🛡️ Vulnerability Scan:</b>\n  ❌ {vuln['error']}\n\n"

    # Historical Stats
    hist = recon.get('history', {})
    if hist and any(hist.values()):
        message += "<b>📊 History:</b>\n"
        if hist.get('total_captures'):
            message += f"  • Captures: {hist['total_captures']}\n"
        if hist.get('total_packets'):
            message += f"  • Packets: {hist['total_packets']:,}\n"
        if hist.get('investigations'):
            message += f"  • Investigations: {hist['investigations']}\n"
        message += "\n"

    # Capture Info
    if results.get('captures'):
        message += "<b>📦 Captures:</b>\n"
        for capture_type, capture_info in results['captures'].items():
            if isinstance(capture_info, dict):
                if 'error' in capture_info:
                    message += f"  • ❌ {capture_type}: {capture_info['error']}\n"
                    continue
                # Deauth doesn't create a capture file
                if capture_type == 'deauth':
                    if capture_info.get('status') == 'success':
                        packets = capture_info.get('packets_sent', '?')
                        ap_mac = capture_info.get('ap_mac', 'unknown')
                        message += f"  • ✅ Deauth: {packets} packets sent\n"
                        message += f"    AP: {ap_mac}\n"
                    else:
                        error_msg = capture_info.get('message', 'Unknown error')
                        message += f"  • ❌ Deauth: {error_msg}\n"
                else:
                    cap_id = capture_info.get('capture_id', '?')
                    packets = capture_info.get('packets', 0)
                    if packets:
                        message += f"  • {capture_type}: ID {cap_id} ({packets:,} packets)\n"
                    else:
                        message += f"  • {capture_type}: ID {cap_id}\n"
        message += "\n"

    # ADVANCED: Device Insights (data-driven, not AI)
    if advanced_mode:
        message += "<b>💡 Device Insights:</b>\n"

        vendor = device.get('vendor', '').lower()
        classification = device.get('classification', 'unknown')
        hostname = device.get('hostname', 'unknown')

        # Vendor-specific insights
        if 'azurewave' in vendor:
            message += "  • AzureWave = WiFi chip manufacturer (not device brand)\n"
            message += "  • Used in: PlayStation 5, Smart TVs, IoT devices\n"
        elif 'apple' in vendor:
            message += "  • Apple device detected\n"
            if 'macbook' in hostname.lower() or 'imac' in hostname.lower():
                message += "  • Likely: MacBook or iMac (laptop/desktop)\n"
            elif 'iphone' in hostname.lower() or 'ipad' in hostname.lower():
                message += "  • Likely: iPhone or iPad (mobile)\n"
        elif 'espressif' in vendor:
            message += "  • Espressif = ESP32/ESP8266 chip\n"
            message += "  • Used in: DIY IoT, smart home devices\n"

        # Classification insights
        if classification == 'unknown':
            message += "  • ⚠️ Device not classified yet\n"
            if intel.get('total_sightings', 0) > 100:
                message += "  • Always connected = likely infrastructure or gaming\n"
            # Only suggest port scan if not already running
            if 'p' not in flags:
                message += "  • Recommend: Run port scan to identify device type\n"

        # Connection pattern insights
        if intel.get('total_sightings', 0) > 1000:
            message += "  • High sighting count = always connected device\n"

        # Suggested actions
        message += "\n<b>📋 Suggested Actions:</b>\n"
        if classification == 'unknown':
            message += f"  • <code>/classify {device['uid']} &lt;type&gt; &lt;location&gt;</code>\n"
        # Only suggest port scan if not already running
        if hostname == 'unknown' and 'p' not in flags:
            message += f"  • <code>/investigate {device['uid']} -p</code> (port scan)\n"

        # Suggest AI analysis if investigation has data
        if results.get('analysis') or results.get('captures'):
            message += f"  • <code>/analyze {results['investigation_id']}</code> (AI analysis - coming soon)\n"

        message += "\n"

    message += f"<i>Investigation ID: {results['investigation_id']}</i>"

    send_telegram_message(message)

def handle_wifi_command(args: List[str]):
    """Handle /wifi <subcommand> [args]"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ WiFi features not available")
        return

    if not args:
        send_telegram_message(
            "📡 WiFi Commands:\n\n"
            "/wifi scan - Scan all WiFi devices\n"
            "/wifi detailed - Detailed scan (SSIDs, channels)\n"
            "/wifi sniff &lt;mac&gt; [duration] - Capture WiFi traffic\n"
            "/wifi target &lt;mac&gt; - Scan specific device\n"
            "/wifi deauth &lt;target&gt; &lt;ap&gt; - Deauth attack (requires setup)\n"
        )
        return

    subcommand = args[0].lower()
    wifi = WiFiHandler(DB_PATH)

    if subcommand == 'scan':
        send_telegram_message("📡 Scanning WiFi devices...")
        devices = wifi.scan()

        if not devices:
            send_telegram_message("No WiFi devices found")
            return

        message = f"📡 Found {len(devices)} WiFi devices:\n\n"
        for dev in devices[:20]:  # Limit to 20
            message += f"• {dev['mac']} - {dev['vendor']}\n  IP: {dev['ip']}\n"

        if len(devices) > 20:
            message += f"\n... and {len(devices) - 20} more"

        send_telegram_message(message)

    elif subcommand == 'detailed':
        send_telegram_message("📡 Performing detailed WiFi scan...")
        networks = wifi.scan_detailed()

        if not networks:
            send_telegram_message("No WiFi networks found")
            return

        message = f"📡 Found {len(networks)} WiFi networks:\n\n"
        for net in networks[:10]:
            ssid = net.get('ssid', 'Hidden')
            bssid = net.get('bssid', 'Unknown')
            signal = net.get('signal_strength', 'N/A')
            encryption = net.get('encryption', 'Unknown')
            message += f"• {ssid}\n  BSSID: {bssid}\n  Signal: {signal} dBm\n  Security: {encryption}\n\n"

        send_telegram_message(message)

    elif subcommand == 'sniff':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /wifi sniff &lt;mac&gt; [duration]")
            return

        mac = args[1].upper()
        duration = int(args[2]) if len(args) > 2 else 60

        send_telegram_message(f"📡 Capturing WiFi traffic from {mac} for {duration}s...")

        result = wifi.sniff(duration, mac)

        if result.get('status') == 'complete':
            send_telegram_message(
                f"✅ WiFi capture complete\n\n"
                f"📁 File: {result['file_path']}\n"
                f"💾 Size: {result['file_size_bytes']} bytes"
            )
        else:
            send_telegram_message(f"❌ Capture failed: {result.get('error', 'Unknown')}")

    elif subcommand == 'target':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /wifi target &lt;mac&gt;")
            return

        mac = args[1].upper()
        send_telegram_message(f"📡 Scanning for {mac}...")

        devices = wifi.scan(target_mac=mac)

        if devices:
            dev = devices[0]
            send_telegram_message(
                f"✅ Found {mac}\n\n"
                f"IP: {dev['ip']}\n"
                f"Vendor: {dev['vendor']}\n"
                f"Interface: {dev['interface']}"
            )
        else:
            send_telegram_message(f"❌ Device {mac} not found")

    else:
        send_telegram_message(f"❌ Unknown WiFi subcommand: {subcommand}")


def handle_ble_command(args: List[str]):
    """Handle /ble <subcommand> [args]"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ BLE features not available")
        return

    ble = BLEHandler(DB_PATH)

    if not ble.check_available():
        send_telegram_message("❌ BLE adapter not available on this device")
        return

    if not args:
        send_telegram_message(
            "📱 BLE Commands:\n\n"
            "/ble scan [duration] - Scan BLE devices\n"
            "/ble detailed [duration] - Detailed scan (RSSI, services)\n"
            "/ble sniff &lt;mac&gt; [duration] - Capture BLE traffic\n"
            "/ble target &lt;mac&gt; - Scan specific device\n"
            "/ble analyze &lt;mac&gt; [duration] - Analyze advertising\n"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'scan':
        duration = int(args[1]) if len(args) > 1 else 10
        send_telegram_message(f"📱 Scanning BLE devices for {duration}s...")

        devices = ble.scan(duration)

        if not devices:
            send_telegram_message("No BLE devices found")
            return

        message = f"📱 Found {len(devices)} BLE devices:\n\n"
        for dev in devices[:20]:
            message += f"• {dev['mac']} - {dev['name']}\n"

        if len(devices) > 20:
            message += f"\n... and {len(devices) - 20} more"

        send_telegram_message(message)

    elif subcommand == 'detailed':
        duration = int(args[1]) if len(args) > 1 else 10
        send_telegram_message(f"📱 Performing detailed BLE scan for {duration}s...")

        devices = ble.scan_detailed(duration)

        if not devices:
            send_telegram_message("No BLE devices found")
            return

        message = f"📱 Found {len(devices)} BLE devices:\n\n"
        for dev in devices[:10]:
            name = dev.get('name', 'Unknown')
            mac = dev.get('mac', 'Unknown')
            rssi = dev.get('rssi', 'N/A')
            services = dev.get('services', [])

            message += f"• {name}\n  MAC: {mac}\n  RSSI: {rssi} dBm\n"
            if services:
                message += f"  Services: {len(services)}\n"
            message += "\n"

        send_telegram_message(message)

    elif subcommand == 'sniff':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /ble sniff &lt;mac&gt; [duration]")
            return

        mac = args[1].upper()
        duration = int(args[2]) if len(args) > 2 else 60

        send_telegram_message(f"📱 Capturing BLE traffic from {mac} for {duration}s...")

        result = ble.sniff(duration, mac)

        if result.get('status') == 'complete':
            send_telegram_message(
                f"✅ BLE capture complete\n\n"
                f"📁 File: {result['file_path']}\n"
                f"💾 Size: {result['file_size_bytes']} bytes\n"
                f"📦 Packets: {result['packet_count']}"
            )
        else:
            send_telegram_message(f"❌ Capture failed: {result.get('error', 'Unknown')}")

    else:
        send_telegram_message(f"❌ Unknown BLE subcommand: {subcommand}")


def handle_tag_command(args: List[str]):
    """Handle /tag <mac> <tags>"""
    if not args or len(args) < 2:
        send_telegram_message("❌ Usage: /tag &lt;mac&gt; &lt;tags&gt;\n\nExample: /tag AA:BB:CC:DD:EE:FF work,iot,trusted")
        return

    mac = args[0].upper()
    tags = ",".join(args[1:]).split(',')
    tags = [t.strip() for t in tags]

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get device_id
    cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
    row = cursor.fetchone()

    if not row:
        send_telegram_message(f"❌ Device {mac} not found")
        conn.close()
        return

    device_id = row[0]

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
    """Handle /note <mac> <text>"""
    if not args or len(args) < 2:
        send_telegram_message("❌ Usage: /note &lt;mac&gt; &lt;text&gt;\n\nExample: /note AA:BB:CC:DD:EE:FF This is my laptop")
        return

    mac = args[0].upper()
    note_text = " ".join(args[1:])

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get device_id
    cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
    row = cursor.fetchone()

    if not row:
        send_telegram_message(f"❌ Device {mac} not found")
        conn.close()
        return

    device_id = row[0]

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

    # Upsert
    cursor.execute("""
        INSERT INTO device_metadata (device_id, user_id, metadata)
        VALUES (?, 1, ?)
        ON CONFLICT(device_id, user_id) DO UPDATE SET
            metadata = ?,
            updated_at = CURRENT_TIMESTAMP
    """, (device_id, json.dumps(metadata), json.dumps(metadata)))

    conn.commit()
    conn.close()

    send_telegram_message(f"✅ Note added to {mac}")


def handle_risk_command(args: List[str]):
    """Handle /risk <mac> <level>"""
    if not args or len(args) < 2:
        send_telegram_message(
            "❌ Usage: /risk &lt;mac&gt; &lt;level&gt;\n\n"
            "Levels: safe, monitor, investigate, block"
        )
        return

    mac = args[0].upper()
    risk_level = args[1].lower()

    valid_levels = ['safe', 'monitor', 'investigate', 'block']
    if risk_level not in valid_levels:
        send_telegram_message(f"❌ Invalid risk level. Use: {', '.join(valid_levels)}")
        return

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get device_id
    cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
    row = cursor.fetchone()

    if not row:
        send_telegram_message(f"❌ Device {mac} not found")
        conn.close()
        return

    device_id = row[0]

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


def handle_journal_command(args: List[str]):
    """Handle /journal <subcommand> [args]"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Journal features not available")
        return

    if not args:
        send_telegram_message(
            "📔 <b>Journal Commands</b>\n\n"
            "/journal add &lt;text&gt; - Add entry\n"
            "/journal add -p &lt;project&gt; -t &lt;tags&gt; &lt;text&gt;\n"
            "/journal list [project] [-t tag] [page]\n"
            "/journal view &lt;id&gt; - View full entry\n"
            "/journal delete &lt;id&gt; - Delete entry\n"
            "/journal summary - Daily summary\n"
            "/journal search &lt;query&gt; - Search entries\n\n"
            "<i>Flags:</i>\n"
            "• <code>-p netpet</code> - Project\n"
            "• <code>-t bug,fix</code> - Tags (comma-separated)\n\n"
            "<i>Examples:</i>\n"
            "• <code>/journal add -p netpet -t bug Fixed scanner</code>\n"
            "• <code>/journal list -t bug</code> - Entries with 'bug' tag\n"
            "• <code>/journal list netpet -t bug</code> - NetPet + bug tag\n"
            "• <code>/journal view 42</code> - View entry #42\n"
            "• <code>/journal delete 42</code> - Delete entry #42"
        )
        return

    subcommand = args[0].lower()
    journal = Journal(DB_PATH)

    if subcommand == 'add':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /journal add [-p project] [-t tag1,tag2] &lt;text&gt;")
            return

        # Parse flags: -p project, -t tags
        projects = []
        tags = []
        content_start_idx = 1
        i = 1

        while i < len(args):
            if args[i] == '-p' and i + 1 < len(args):
                # Format: /journal add -p netpet text here
                project_str = args[i + 1]
                projects = Journal.parse_projects(project_str)
                i += 2
                content_start_idx = i
            elif args[i] == '-t' and i + 1 < len(args):
                # Format: /journal add -t bug,fix text here
                tag_str = args[i + 1]
                tags = [t.strip() for t in tag_str.split(',') if t.strip()]
                i += 2
                content_start_idx = i
            else:
                break

        if content_start_idx >= len(args):
            send_telegram_message("❌ No content provided")
            return

        content = " ".join(args[content_start_idx:])
        
        # Add entries (one per project, or one general entry)
        if projects:
            entry_ids = []
            for project in projects:
                entry_id = journal.add_entry(content, project=project, tags=tags)
                entry_ids.append(f"{project}:{entry_id}")

            projects_str = ", ".join(projects)
            ids_str = ", ".join(entry_ids)
            tags_str = f" [Tags: {', '.join(tags)}]" if tags else ""
            send_telegram_message(
                f"✅ Journal entry added to projects: {projects_str}{tags_str}\n"
                f"<i>IDs: {ids_str}</i>"
            )
        else:
            entry_id = journal.add_entry(content, tags=tags)
            tags_str = f" [Tags: {', '.join(tags)}]" if tags else ""
            send_telegram_message(f"✅ Journal entry added (ID: {entry_id}){tags_str}")

    elif subcommand == 'list':
        # Parse arguments: /journal list [project] [-t tag] [page]
        project = None
        tags = None
        page = 1
        i = 1

        while i < len(args):
            if args[i] == '-t' and i + 1 < len(args):
                # Parse tags
                tag_str = args[i + 1]
                tags = [t.strip() for t in tag_str.split(',') if t.strip()]
                i += 2
            elif args[i].isdigit():
                # Page number
                page = int(args[i])
                i += 1
            else:
                # Project name
                project = args[i].upper()
                i += 1

        # Pagination settings
        per_page = 10

        # Get entries (tag filtering happens in get_entries)
        all_entries = journal.get_entries(project=project, tags=tags, limit=1000)
        total_entries = len(all_entries)
        total_pages = (total_entries + per_page - 1) // per_page if total_entries > 0 else 1

        # Paginate
        start_idx = (page - 1) * per_page
        end_idx = start_idx + per_page
        entries = all_entries[start_idx:end_idx]

        if not entries:
            send_telegram_message("No journal entries found")
            return

        # Build message
        message = f"📔 <b>Journal Entries</b>"
        if project:
            message += f" - {project}"
        if tags:
            message += f" [Tags: {', '.join(tags)}]"
        message += f"\n<i>Page {page} of {total_pages}</i>\n\n"

        for entry in entries:
            entry_id = entry.get('id', '?')
            proj = entry.get('project', 'GENERAL') or 'GENERAL'
            content = entry.get('content', '')[:80]
            if len(entry.get('content', '')) > 80:
                content += "..."
            message += f"<b>#{entry_id}</b> [{proj}] {content}\n"

        # Add pagination hint
        message += f"\n<i>Showing {len(entries)} of {total_entries} entries</i>"
        if page < total_pages:
            next_page = page + 1
            if project:
                message += f"\n<i>Next: /journal list {project.lower()} {next_page}</i>"
            else:
                message += f"\n<i>Next: /journal list {next_page}</i>"

        message += f"\n\n💡 <i>View full entry: /journal view &lt;id&gt;</i>"

        send_telegram_message(message)

    elif subcommand == 'view':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /journal view &lt;id&gt;")
            return

        try:
            entry_id = int(args[1])
        except ValueError:
            send_telegram_message("❌ Invalid entry ID")
            return

        # Get specific entry
        conn = journal.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM journal_entries WHERE id = ?", (entry_id,))
        entry = cursor.fetchone()
        conn.close()

        if not entry:
            send_telegram_message(f"❌ Entry #{entry_id} not found")
            return

        # Format full entry
        from datetime import datetime
        entry_dict = dict(entry)
        proj = entry_dict.get('project', 'GENERAL') or 'GENERAL'
        content = entry_dict.get('content', '')
        created_str = entry_dict.get('created_at', '')

        # Format date: "Sunday - 11/16/2024 at 5:43pm"
        try:
            created_dt = datetime.fromisoformat(created_str)
            day_name = created_dt.strftime('%A')
            date_part = created_dt.strftime('%m/%d/%Y')
            time_part = created_dt.strftime('%I:%M%p').lower()
            formatted_date = f"{day_name} - {date_part} at {time_part}"
        except:
            formatted_date = created_str

        message = f"📔 <b>Journal Entry #{entry_id}</b>\n\n"
        message += f"<b>Project:</b> {proj}\n"
        message += f"<b>Date:</b> {formatted_date}\n\n"
        message += f"{content}"

        send_telegram_message(message)

    elif subcommand == 'summary':
        summary = journal.get_daily_summary()
        message = journal.format_daily_summary(summary)
        send_telegram_message(message)

    elif subcommand == 'search':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /journal search &lt;query&gt;")
            return

        query = " ".join(args[1:])
        entries = journal.search_entries(query, limit=10)

        if not entries:
            send_telegram_message(f"No entries found for: {query}")
            return

        message = f"🔍 <b>Search Results for '{query}'</b>\n\n"
        for entry in entries:
            proj = entry.get('project', 'GENERAL') or 'GENERAL'
            content = entry.get('content', '')[:100]
            if len(entry.get('content', '')) > 100:
                content += "..."
            message += f"[{proj}] {content}\n"

        send_telegram_message(message)

    elif subcommand in ['delete', 'rm', 'remove']:
        if len(args) < 2:
            send_telegram_message("❌ Usage: /journal delete &lt;id&gt;")
            return

        try:
            entry_id = int(args[1])
        except ValueError:
            send_telegram_message("❌ Invalid entry ID")
            return

        # Get entry first to show what's being deleted
        conn = journal.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM journal_entries WHERE id = ?", (entry_id,))
        entry = cursor.fetchone()

        if not entry:
            conn.close()
            send_telegram_message(f"❌ Entry #{entry_id} not found")
            return

        # Delete the entry
        cursor.execute("DELETE FROM journal_entries WHERE id = ?", (entry_id,))
        conn.commit()
        conn.close()

        # Show confirmation
        entry_dict = dict(entry)
        proj = entry_dict.get('project', 'GENERAL') or 'GENERAL'
        content = entry_dict.get('content', '')[:50]
        if len(entry_dict.get('content', '')) > 50:
            content += "..."

        send_telegram_message(
            f"🗑️ <b>Deleted Entry #{entry_id}</b>\n\n"
            f"<b>Project:</b> {proj}\n"
            f"<b>Content:</b> {content}"
        )

    else:
        send_telegram_message(f"❌ Unknown journal subcommand: {subcommand}")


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

def handle_ai_command(args: List[str]):
    """Handle /ai command - AI assistant"""
    if AI_PLUGIN_AVAILABLE and ai_plugin:
        ai_plugin.handle_ai_command(args)
    else:
        send_telegram_message("❌ AI Assistant not available. Check logs for details.")

def handle_profile_command(args: List[str]):
    """Handle /profile command - Profile management with OPSEC security"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Profile management not available")
        return

    from core.profile_manager import ProfileManager
    pm = ProfileManager(DB_PATH)

    if not args:
        send_telegram_message(
            "👤 <b>Profile Commands</b>\n\n"
            "/profile create &lt;username&gt; &lt;password&gt; - Create profile\n"
            "/profile switch &lt;username&gt; &lt;password&gt; - Switch profile\n"
            "/profile list - List all profiles\n"
            "/profile show [username] - Show profile details\n"
            "/profile password &lt;username&gt; &lt;new_password&gt; - Change password\n"
            "/profile security &lt;username&gt; &lt;level&gt; - Set security level\n"
            "/profile delete &lt;username&gt; - Delete profile (requires confirmation)\n\n"
            "<i>Security Levels:</i>\n"
            "• <code>self</code> - Maximum protection (default)\n"
            "• <code>friend</code> - Normal monitoring\n"
            "• <code>foe</code> - Stealth mode"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'create':
        if len(args) < 3:
            send_telegram_message("❌ Usage: /profile create &lt;username&gt; &lt;password&gt;")
            return

        username = args[1]
        password = args[2]

        # Create profile without password first
        pm.create_or_update_profile(username=username)

        # Set password
        if pm.set_password(username, password):
            profile = pm.get_profile(username=username)
            send_telegram_message(
                f"✅ Profile created!\n\n{pm.format_profile(profile)}"
            )
        else:
            send_telegram_message("❌ Failed to set password")

    elif subcommand == 'switch':
        if len(args) < 3:
            send_telegram_message("❌ Usage: /profile switch &lt;username&gt; &lt;password&gt;")
            return

        username = args[1]
        password = args[2]

        profile = pm.authenticate(username, password)
        if profile:
            send_telegram_message(
                f"✅ Switched to profile: {username}\n\n{pm.format_profile(profile)}"
            )
        else:
            send_telegram_message("❌ Authentication failed")

    elif subcommand == 'list':
        profiles = pm.get_all_profiles()
        if not profiles:
            send_telegram_message("No profiles found")
            return

        message = "👤 <b>Profiles</b>\n\n"
        for profile in profiles:
            level_emoji = {'self': '🛡️', 'friend': '🤝', 'foe': '⚠️'}
            emoji = level_emoji.get(profile.get('security_level', 'self'), '🔒')
            has_password = '🔐' if profile.get('password_hash') else '🔓'
            message += f"{emoji} {has_password} <b>{profile['username']}</b> ({profile.get('security_level', 'self')})\n"

        send_telegram_message(message)

    elif subcommand == 'show':
        username = args[1] if len(args) > 1 else None
        profile = pm.get_profile(username=username) if username else pm.get_profile()

        if profile:
            send_telegram_message(pm.format_profile(profile))
        else:
            send_telegram_message("❌ Profile not found")

    elif subcommand == 'password':
        if len(args) < 3:
            send_telegram_message("❌ Usage: /profile password &lt;username&gt; &lt;new_password&gt;")
            return

        username = args[1]
        new_password = args[2]

        if pm.set_password(username, new_password):
            send_telegram_message(f"✅ Password updated for {username}")
        else:
            send_telegram_message("❌ Failed to update password")

    elif subcommand == 'security':
        if len(args) < 3:
            send_telegram_message("❌ Usage: /profile security &lt;username&gt; &lt;level&gt;\nLevels: self, friend, foe")
            return

        username = args[1]
        level = args[2].lower()

        if pm.set_security_level(username, level):
            send_telegram_message(f"✅ Security level set to <b>{level.upper()}</b> for {username}")
        else:
            send_telegram_message("❌ Invalid security level. Use: self, friend, or foe")

    elif subcommand == 'delete':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /profile delete &lt;username&gt;")
            return

        username = args[1]

        # Get profile to show what will be deleted
        profile = pm.get_profile(username=username)
        if not profile:
            send_telegram_message(f"❌ Profile not found: {username}")
            return

        # Confirmation required - ask user to type username again
        send_telegram_message(
            f"⚠️ <b>Delete Profile: {username}</b>\n\n"
            f"This will permanently delete:\n"
            f"• Profile data\n"
            f"• Security settings\n"
            f"• All associated data\n\n"
            f"To confirm, type:\n"
            f"<code>/profile delete {username} confirm</code>"
        )

        # Check if confirmation provided
        if len(args) >= 3 and args[2].lower() == 'confirm':
            if pm.delete_profile(username):
                send_telegram_message(f"✅ Profile deleted: {username}")
            else:
                send_telegram_message(f"❌ Failed to delete profile: {username}")

    else:
        send_telegram_message(f"❌ Unknown subcommand: {subcommand}")


# =====================================================
#  MAIN COMMAND ROUTER
# =====================================================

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
    # NEW COMMANDS
    elif command == '/location':
        handle_location_command(args)
    elif command == '/mode':
        handle_mode_command(args)
    elif command == '/presence':
        handle_presence_command()
    elif command == '/nodes':
        handle_nodes_command()
    # INVESTIGATION COMMANDS
    elif command == '/investigate':
        handle_investigate_command(args)
    elif command == '/wifi':
        handle_wifi_command(args)
    elif command == '/ble':
        handle_ble_command(args)
    elif command == '/tag':
        handle_tag_command(args)
    elif command == '/note':
        handle_note_command(args)
    elif command == '/risk':
        handle_risk_command(args)
    # Legacy aliases
    elif command == '/trust':
        if args:
            mac = args[0]
            label = " ".join(args[1:]) if len(args) > 1 else None
            args_new = [mac, 'personal', label] if label else [mac, 'personal']
            handle_classify_command(args_new)
        else:
            send_telegram_message("❌ Usage: /trust &lt;mac&gt; [label]")
    elif command == '/block':
        if args:
            handle_classify_command([args[0], 'blocked'])
        else:
            send_telegram_message("❌ Usage: /block &lt;mac&gt;")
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
    elif command == '/profile':
        handle_profile_command(args)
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