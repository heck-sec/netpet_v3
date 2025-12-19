#!/usr/bin/env python3
"""
NetPet Telegram Bot V3 - Extended with Location/Presence/Alert Modes
Automatically adapts commands based on detected hardware capabilities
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
except ImportError:
    print("⚠️  Core modules not found, location/presence features disabled")
    CORE_MODULES_AVAILABLE = False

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
SAFE_CLASSIFICATIONS = ['personal', 'infrastructure', 'netpet']
ALL_CLASSIFICATIONS = ['personal', 'infrastructure', 'netpet', 'unknown', 'blocked']

# Global capabilities and router
CAPABILITIES = None
COMMAND_ROUTER = None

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
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen
            FROM devices
            WHERE classification IN ({placeholders})
            ORDER BY classification, last_seen DESC
            LIMIT ? OFFSET ?
        """, (*SAFE_CLASSIFICATIONS, limit, offset))
    elif classification == 'all':
        cursor.execute("""
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen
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
            SELECT id, mac, ip, vendor, hostname, classification, label, last_seen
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
            "last_seen": row[7]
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
        if label:
            cursor.execute("""
                UPDATE devices 
                SET classification = ?, label = ?, updated_at = CURRENT_TIMESTAMP
                WHERE UPPER(mac) = UPPER(?)
            """, (classification, label, mac))
        else:
            cursor.execute("""
                UPDATE devices 
                SET classification = ?, updated_at = CURRENT_TIMESTAMP
                WHERE UPPER(mac) = UPPER(?)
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
    """Handle /devices command"""
    classification = 'unknown'
    page = 1
    per_page = 10
    
    if args:
        if args[0].isdigit():
            page = int(args[0])
        else:
            classification = args[0].lower()
            if len(args) > 1 and args[1].isdigit():
                page = int(args[1])
    
    offset = (page - 1) * per_page
    devices = get_devices_by_classification(classification, per_page, offset)
    total = get_device_count(classification)
    total_pages = (total + per_page - 1) // per_page
    
    if not devices:
        send_telegram_message(f"No {classification} devices found")
        return
    
    emoji_map = {
        'personal': '📱',
        'infrastructure': '🏗️',
        'netpet': '🤖',
        'blocked': '⛔',
        'unknown': '❓'
    }
    
    message = f"<b>{emoji_map.get(classification, '📋')} {classification.title()} Devices</b>\n"
    message += f"<i>Page {page}/{total_pages} ({total} total)</i>\n\n"
    
    for device in devices:
        class_emoji = emoji_map.get(device['classification'], '❓')
        message += f"{class_emoji} <code>{device['mac']}</code>\n"
        
        if device['label']:
            message += f"   <b>{device['label']}</b>\n"
        else:
            message += f"   {device['vendor']} | {device['hostname']}\n"
        
        message += f"   IP: {device['ip']}\n"
        message += f"   Last seen: {device['last_seen']}\n\n"
    
    if total_pages > 1:
        message += f"<i>Use /devices {classification} {page+1} for next page</i>"
    
    send_telegram_message(message)

def handle_info_command(args: List[str]):
    """Handle /info command"""
    if not args:
        send_telegram_message("❌ Usage: /info &lt;mac&gt;")
        return
    
    mac = args[0].upper()
    device = get_device_details(mac)
    
    if not device:
        send_telegram_message(f"❌ Device <code>{mac}</code> not found")
        return
    
    classification = device['classification']
    status_emoji = {
        'personal': '📱',
        'infrastructure': '🏗️',
        'netpet': '🤖',
        'blocked': '⛔',
        'unknown': '❓'
    }.get(classification, '❓')
    
    message = f"<b>{status_emoji} Device Information</b>\n\n"
    message += f"<b>MAC:</b> <code>{device['mac']}</code>\n"
    message += f"<b>IP:</b> {device['ip']}\n"
    message += f"<b>Vendor:</b> {device['vendor']}\n"
    message += f"<b>Hostname:</b> {device['hostname']}\n"
    
    if device['label']:
        message += f"<b>Label:</b> {device['label']}\n"
    
    message += f"<b>Classification:</b> {classification}\n\n"
    message += f"<b>Timeline:</b>\n"
    message += f"First seen: {device['first_seen']}\n"
    message += f"Last seen: {device['last_seen']}\n"
    message += f"Total sightings: {device.get('sighting_count', 0)}\n\n"
    
    message += "<i>Actions:</i>\n"
    message += f"<code>/classify {mac} personal My Device</code>\n"
    message += f"<code>/classify {mac} infrastructure Router</code>\n"
    message += f"<code>/classify {mac} blocked</code>\n"
    
    if MODULAR_ENABLED and COMMAND_ROUTER and COMMAND_ROUTER.is_command_available('/investigate'):
        message += f"<code>/investigate {mac}</code>\n"
    
    send_telegram_message(message)

def handle_classify_command(args: List[str]):
    """Handle /classify command"""
    if len(args) < 2:
        send_telegram_message(
            "❌ Usage: /classify &lt;mac&gt; &lt;type&gt; [label]\n\n"
            "<b>Types:</b>\n"
            "• <code>personal</code> - Your devices\n"
            "• <code>infrastructure</code> - Network equipment\n"
            "• <code>netpet</code> - NetPet devices\n"
            "• <code>blocked</code> - Block device\n"
            "• <code>unknown</code> - Reset to unknown\n\n"
            "<b>Examples:</b>\n"
            "<code>/classify AA:BB:CC:DD:EE:FF personal My iPhone</code>\n"
            "<code>/classify AA:BB:CC:DD:EE:FF infrastructure Router</code>"
        )
        return
    
    mac = args[0].upper()
    classification = args[1].lower()
    label = " ".join(args[2:]) if len(args) > 2 else None
    
    if classification not in ALL_CLASSIFICATIONS:
        send_telegram_message(
            f"❌ Invalid classification: {classification}\n\n"
            "Valid types: personal, infrastructure, netpet, blocked, unknown"
        )
        return
    
    if classify_device(mac, classification, label):
        emoji = {
            'personal': '📱',
            'infrastructure': '🏗️',
            'netpet': '🤖',
            'blocked': '⛔',
            'unknown': '❓'
        }.get(classification, '✅')
        
        msg = f"{emoji} Device <code>{mac}</code> classified as <b>{classification}</b>"
        if label:
            msg += f" with label: <b>{label}</b>"
        send_telegram_message(msg)
    else:
        send_telegram_message(f"❌ Failed to classify device <code>{mac}</code>")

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
    """Handle /investigate <mac> [duration]"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Investigation features not available")
        return

    if not args:
        send_telegram_message(
            "❌ Usage: /investigate &lt;mac&gt; [duration]\n\n"
            "Example: /investigate AA:BB:CC:DD:EE:FF 60"
        )
        return

    mac = args[0].upper()
    duration = int(args[1]) if len(args) > 1 else 60

    send_telegram_message(
        f"🔍 Starting investigation on {mac}\n\n"
        f"⏱️ Duration: {duration}s\n"
        f"📡 Capturing WiFi and BLE traffic...\n\n"
        f"<i>This may take a while...</i>"
    )

    try:
        manager = CaptureManager(DB_PATH)
        capture_id = manager.start_capture(mac, "both", duration, "telegram")

        # Wait for capture to complete
        import time
        time.sleep(duration + 5)

        # Analyze
        result = manager.analyze_capture(capture_id)

        findings = result.get('findings', [])
        summary = result.get('summary', 'No summary available')

        message = f"✅ Investigation complete for {mac}\n\n"
        message += f"📊 Summary: {summary}\n\n"

        if findings:
            message += "🔎 Findings:\n"
            for finding in findings[:5]:  # Top 5
                severity = finding.get('severity', 'info')
                emoji = {'high': '🔴', 'medium': '🟡', 'low': '🟢', 'info': 'ℹ️'}.get(severity, 'ℹ️')
                message += f"{emoji} {finding.get('description', 'Unknown')}\n"

        message += f"\n💾 Capture ID: {capture_id}"
        send_telegram_message(message)

    except Exception as e:
        send_telegram_message(f"❌ Investigation failed: {str(e)}")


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
            "📔 Journal Commands:\n\n"
            "/journal add &lt;text&gt; - Add entry\n"
            "/journal list [project] - List entries\n"
            "/journal summary - Daily summary\n"
            "/journal search &lt;query&gt; - Search entries"
        )
        return

    subcommand = args[0].lower()
    journal = Journal(DB_PATH)

    if subcommand == 'add':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /journal add &lt;text&gt;")
            return

        content = " ".join(args[1:])
        entry_id = journal.add_entry(content)
        send_telegram_message(f"✅ Journal entry added (ID: {entry_id})")

    elif subcommand == 'list':
        project = args[1] if len(args) > 1 else None
        entries = journal.get_entries(project=project, limit=10)

        if not entries:
            send_telegram_message("No journal entries found")
            return

        message = f"📔 <b>Journal Entries</b>\n"
        if project:
            message += f"Project: {project}\n"
        message += "\n"

        for entry in entries:
            content = entry['content'][:100]
            if len(entry['content']) > 100:
                content += "..."
            message += f"• {content}\n"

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
            content = entry['content'][:100]
            if len(entry['content']) > 100:
                content += "..."
            message += f"• {content}\n"

        send_telegram_message(message)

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
    elif command == '/report':
        handle_report_command(args)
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
        print("Usage: telegram_bot_EXTENDED.py '<command>'")
        print("Example: telegram_bot_EXTENDED.py '/location list'")
        sys.exit(1)
    
    command = " ".join(sys.argv[1:])
    process_command(command)