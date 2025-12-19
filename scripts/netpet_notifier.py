#!/usr/bin/env python3
"""
NetPet Telegram Bot V3 - Modular & Hardware-Aware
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
#  DATABASE FUNCTIONS (from V2)
# =====================================================
def get_db_connection():
    """Get database connection"""
    try:
        return sqlite3.connect(DB_PATH)
    except Exception as e:
        print(f"❌ Database connection error: {e}")
        return None

def get_devices_by_classification(classification: str, limit=50, offset=0) -> List[Dict]:
    """Get devices by classification (NORMALIZED SCHEMA - use v_devices_full)"""
    conn = get_db_connection()
    if not conn:
        return []

    cursor = conn.cursor()

    if classification == 'trusted':
        placeholders = ','.join('?' * len(SAFE_CLASSIFICATIONS))
        cursor.execute(f"""
            SELECT id, mac, ip, vendor, hostname, device_type as classification, label, last_seen
            FROM v_devices_full
            WHERE device_type IN ({placeholders})
            ORDER BY device_type, last_seen DESC
            LIMIT ? OFFSET ?
        """, (*SAFE_CLASSIFICATIONS, limit, offset))
    elif classification == 'all':
        cursor.execute("""
            SELECT id, mac, ip, vendor, hostname, device_type as classification, label, last_seen
            FROM v_devices_full
            ORDER BY
                CASE device_type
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
            SELECT id, mac, ip, vendor, hostname, device_type as classification, label, last_seen
            FROM v_devices_full
            WHERE device_type = ?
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
        cursor.execute(f"SELECT COUNT(*) FROM v_devices_full WHERE device_type IN ({placeholders})", SAFE_CLASSIFICATIONS)
    elif classification:
        cursor.execute("SELECT COUNT(*) FROM v_devices_full WHERE device_type = ?", (classification,))
    else:
        cursor.execute("SELECT COUNT(*) FROM devices")

    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_device_details(mac: str) -> Optional[Dict]:
    """Get detailed information about a specific device (NORMALIZED SCHEMA)"""
    conn = get_db_connection()
    if not conn:
        return None

    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, mac, ip, vendor, hostname, device_type as classification, label,
               first_seen, last_seen, oui, notes
        FROM v_devices_full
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

    # Use v_devices_full for classification counts (NORMALIZED SCHEMA)
    for classification in ALL_CLASSIFICATIONS:
        cursor.execute("SELECT COUNT(*) FROM v_devices_full WHERE device_type = ?", (classification,))
        stats[f"{classification}_count"] = cursor.fetchone()[0]

    placeholders = ','.join('?' * len(SAFE_CLASSIFICATIONS))
    cursor.execute(f"SELECT COUNT(*) FROM v_devices_full WHERE device_type IN ({placeholders})", SAFE_CLASSIFICATIONS)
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
    """Classify a device (NORMALIZED SCHEMA - update device_classifications and device_details)"""
    if classification not in ALL_CLASSIFICATIONS:
        return False

    # CRITICAL: NEVER write 'unknown' - only write real classifications
    if not classification or classification.lower() == 'unknown':
        return False

    conn = get_db_connection()
    if not conn:
        return False

    cursor = conn.cursor()

    try:
        # Get device_id
        cursor.execute("SELECT id FROM devices WHERE UPPER(mac) = UPPER(?)", (mac,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return False
        device_id = row[0]

        # Update device_classifications table - SKIP if is_locked = 1
        cursor.execute("""
            INSERT INTO device_classifications (device_id, device_type, classified_at, classified_by, is_locked)
            VALUES (?, ?, CURRENT_TIMESTAMP, 'netpet_notifier', 0)
            ON CONFLICT(device_id) DO UPDATE SET
                device_type = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.device_type ELSE excluded.device_type END,
                classified_at = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_at ELSE CURRENT_TIMESTAMP END,
                classified_by = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_by ELSE 'netpet_notifier' END
        """, (device_id, classification))

        # Update label in device_details if provided
        if label:
            cursor.execute("""
                INSERT INTO device_details (device_id, label, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(device_id) DO UPDATE SET
                    label = excluded.label,
                    updated_at = CURRENT_TIMESTAMP
            """, (device_id, label))

        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"Error classifying device: {e}")
        conn.close()
        return False

# =====================================================
#  COMMAND HANDLERS
# =====================================================

def handle_devices_command(args: List[str]):
    """Handle /devices command"""
    classification = 'unknown'  # default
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
    
    # Hardware-aware investigate command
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
    """Handle /scan command with hardware awareness"""
    scan_type = args[0] if args else 'all'
    
    # Check if scan type is available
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

def handle_investigate_command(args: List[str]):
    """Handle /investigate command (hardware-aware)"""
    if not args:
        send_telegram_message("❌ Usage: /investigate &lt;mac&gt;")
        return
    
    # Check if investigation is available
    if MODULAR_ENABLED and COMMAND_ROUTER:
        if not COMMAND_ROUTER.is_command_available('/investigate'):
            suggestion = COMMAND_ROUTER.suggest_hardware('/investigate')
            send_telegram_message(
                f"❌ Deep investigation not available\n\n"
                f"💡 Need: {suggestion}\n\n"
                f"Current hardware can do:\n"
                f"• <code>/info &lt;mac&gt;</code> - Basic device info\n"
                f"• <code>/classify &lt;mac&gt;</code> - Manual classification"
            )
            return
    
    mac = args[0].upper()
    send_telegram_message(f"🔍 Starting deep investigation of <code>{mac}</code>...\n\nThis will capture BLE packets for analysis.")
    
    # TODO: Implement BLE packet capture using Adafruit sniffer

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
    """Handle /reload command - rescan hardware"""
    send_telegram_message("📡 Rescanning hardware...")
    
    try:
        new_caps = determine_capabilities()
        save_capabilities(new_caps, CAPABILITIES_PATH)
        
        # Reinitialize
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

def handle_help_command():
    """Handle /help command with hardware-aware command list"""
    if MODULAR_ENABLED and COMMAND_ROUTER:
        # Use modular help
        from module_loader import generate_telegram_help, load_modules
        modules = load_modules(CAPABILITIES)
        message = generate_telegram_help(modules)
    else:
        # Fallback to basic help
        message = """<b>🤖 NetPet Bot Commands</b>

<b>View Devices:</b>
/devices - Unknown devices
/devices [type] - Filter by type
/devices [type] [page] - Pagination

<b>Device Info:</b>
/info &lt;mac&gt; - Device details
/stats - Network statistics

<b>Classify:</b>
/classify &lt;mac&gt; &lt;type&gt; [label]

<b>Actions:</b>
/scan - Network scan
/help - This help message
"""
    
    send_telegram_message(message)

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
    
    # Check if command is available (if modular system enabled)
    if MODULAR_ENABLED and COMMAND_ROUTER:
        if not COMMAND_ROUTER.is_command_available(command):
            reason = COMMAND_ROUTER.get_unavailable_reason(command)
            suggestion = COMMAND_ROUTER.suggest_hardware(command)
            
            if suggestion:
                send_telegram_message(
                    f"❌ Command <code>{command}</code> is not available\n\n"
                    f"💡 Need: {suggestion}\n\n"
                    f"Use <code>/capabilities</code> to see available commands"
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
    elif command == '/investigate':
        handle_investigate_command(args)
    elif command == '/capabilities':
        handle_capabilities_command()
    elif command == '/status':
        handle_status_command()
    elif command == '/reload':
        handle_reload_command()
    elif command == '/help' or command == '/start':
        handle_help_command()
    # Legacy commands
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
        print("Usage: telegram_bot_v3.py '<command>'")
        print("Example: telegram_bot_v3.py '/devices'")
        sys.exit(1)
    
    command = " ".join(sys.argv[1:])
    process_command(command)
