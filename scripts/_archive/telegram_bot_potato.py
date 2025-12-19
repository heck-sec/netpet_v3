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
import threading
from queue import Queue
from collections import deque

# =====================================================
#  LOGGING
# =====================================================
LOG_FILE = "/opt/netpet/logs/telegram_bot.log"

def log_msg(message: str, level: str = "INFO"):
    """Log message with timestamp to file"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_line = f"[{timestamp}] [{level}] {message}"
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, 'a') as f:
            f.write(log_line + "\n")
    except:
        pass  # Don't crash on log failure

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
#  INVESTIGATION QUEUE SYSTEM
# =====================================================
# Global investigation queue and lock
investigation_queue = deque()
investigation_lock = threading.Lock()
investigation_in_progress = False
current_investigation = None

def queue_investigation(identifier: str, flags: str, duration: int, advanced: bool):
    """Add investigation to queue"""
    global investigation_queue
    with investigation_lock:
        investigation_queue.append({
            'identifier': identifier,
            'flags': flags,
            'duration': duration,
            'advanced': advanced,
            'queued_at': datetime.now()
        })
        queue_position = len(investigation_queue)
    return queue_position

def get_next_investigation():
    """Get next investigation from queue"""
    global investigation_queue
    with investigation_lock:
        if investigation_queue:
            return investigation_queue.popleft()
    return None

def get_queue_status():
    """Get current queue status"""
    global investigation_queue, investigation_in_progress, current_investigation
    with investigation_lock:
        return {
            'in_progress': investigation_in_progress,
            'current': current_investigation,
            'queued': len(investigation_queue),
            'queue': list(investigation_queue)
        }

def _process_investigation_queue():
    """Process next investigation in queue (internal helper)"""
    next_inv = get_next_investigation()
    if next_inv:
        send_telegram_message(
            f"▶️ <b>Starting Queued Investigation</b>\n\n"
            f"Target: <code>{next_inv['identifier']}</code>\n"
            f"Queued at: {next_inv['queued_at'].strftime('%H:%M:%S')}"
        )
        # Build args list for recursive call
        args = [next_inv['identifier']]
        if next_inv['flags']:
            args.append(f"-{next_inv['flags']}")
        if next_inv['duration'] != 60:
            args.append(str(next_inv['duration']))
        if next_inv['advanced']:
            args.append("-a")
        # Recursively call investigate
        handle_investigate_command(args)

# =====================================================
#  NETWORK SECURITY CONTEXT
# =====================================================
# Cache for security context (refreshed on demand)
_security_context_cache = None
_security_context_timestamp = None

def get_security_context():
    """Get current network security context with caching"""
    global _security_context_cache, _security_context_timestamp
    from datetime import timedelta

    # Cache for 30 seconds
    now = datetime.now()
    if _security_context_cache and _security_context_timestamp:
        if now - _security_context_timestamp < timedelta(seconds=30):
            return _security_context_cache

    try:
        from core.network_security import NetworkSecurity
        ns = NetworkSecurity(DB_PATH)
        _security_context_cache = ns.get_security_context()
        _security_context_timestamp = now
        return _security_context_cache
    except ImportError:
        return None
    except Exception:
        return None

def check_network_permission(permission: str, notify: bool = True) -> bool:
    """
    Check if current network allows a permission.

    Permissions:
        view_passwords - Can view account passwords
        generate_totp  - Can generate TOTP codes
        view_wifi_creds - Can view WiFi credentials
        pentest       - Can run pentesting operations

    Returns True if allowed, False if blocked.
    If notify=True, sends a message explaining why it's blocked.
    """
    ctx = get_security_context()

    if ctx is None:
        # Security module not available - allow (degraded mode)
        return True

    allowed = False
    if permission == 'view_passwords':
        allowed = ctx.can_view_passwords
    elif permission == 'generate_totp':
        allowed = ctx.can_generate_totp
    elif permission == 'view_wifi_creds':
        allowed = ctx.can_view_wifi_creds
    elif permission == 'pentest':
        allowed = ctx.can_pentest
    else:
        return True  # Unknown permission - allow

    if not allowed and notify:
        trust_emoji = {'home': '🏠', 'work': '🏢', 'trusted': '🟢',
                      'public': '🟡', 'hostile': '🔴', 'unknown': '⚪'}.get(ctx.trust_level.value, '⚪')
        ssid = ctx.ssid or "Unknown"

        msg = f"🔒 <b>Access Restricted</b>\n\n"
        msg += f"Network: {trust_emoji} {ssid} ({ctx.trust_level.value})\n\n"
        msg += f"This operation requires a trusted network.\n"

        if ctx.requires_auth:
            msg += f"\n<i>Authenticate with /auth or connect to a trusted network.</i>"

        send_telegram_message(msg)

    return allowed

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
#  FLAG PARSER - Flexible command argument parsing
# =====================================================
def parse_flags(args: List[str], known_flags: Dict[str, str] = None) -> Dict[str, any]:
    """
    Parse command arguments with flexible flag support.

    Supports:
      -n <name>       → {'name': 'value'}
      -d <device>     → {'device': 'value'}
      positional args → {'positional': ['arg1', 'arg2']}
      #tag1 #tag2     → {'tags': ['tag1', 'tag2']}
      emoji anywhere  → {'emoji': '🐬'}

    Flag mapping defaults:
      -n: name, -d: device, -e: emoji, -v: vendor, -c: category,
      -t: type, -h: hostname, -p: personal (boolean)
    """
    import re

    default_flags = {
        '-n': 'name', '-d': 'device', '-e': 'emoji', '-v': 'vendor',
        '-c': 'category', '-t': 'type', '-h': 'hostname', '-p': 'personal',
        '-m': 'model', '-l': 'label'
    }
    flag_map = known_flags or default_flags

    result = {'positional': [], 'tags': [], 'flags': {}}

    # Emoji regex (common emoji ranges)
    emoji_pattern = re.compile(r'^[\U0001F300-\U0001F9FF\U0001FA00-\U0001FAFF\U00002600-\U000027BF\U0001F600-\U0001F64F]+$')

    i = 0
    while i < len(args):
        arg = args[i]

        # Check for flags (-n, -d, etc.)
        if arg in flag_map:
            flag_name = flag_map[arg]
            if flag_name == 'personal':
                # Boolean flag, no value needed
                result['flags']['personal'] = True
            elif i + 1 < len(args):
                # Get value (may be multi-word if quoted conceptually)
                value_parts = []
                i += 1
                while i < len(args) and not args[i].startswith('-') and not args[i].startswith('#'):
                    if emoji_pattern.match(args[i]):
                        break  # Don't consume emoji as flag value
                    value_parts.append(args[i])
                    i += 1
                if value_parts:
                    result['flags'][flag_name] = ' '.join(value_parts)
                i -= 1  # Back up one since loop will increment

        # Check for hashtags
        elif arg.startswith('#'):
            result['tags'].append(arg[1:])  # Remove # prefix

        # Check for standalone emoji
        elif emoji_pattern.match(arg):
            result['flags']['emoji'] = arg

        # Positional argument
        else:
            result['positional'].append(arg)

        i += 1

    return result


# =====================================================
#  DATABASE FUNCTIONS
# =====================================================
# =============================================================================
# CLASSIFICATION HELPERS - Single source of truth for "is unknown" logic
# =============================================================================

def is_device_unknown(device: Dict) -> bool:
    """
    Single source of truth: Is this device truly unknown?

    A device is UNKNOWN if:
    - device_type is NULL, empty, or 'unknown'
    - AND classification_confidence < 0.5 (low confidence)

    A device is KNOWN if it has ANY classification with decent confidence.
    """
    device_type = device.get('device_type', 'unknown') or 'unknown'
    confidence = device.get('classification_confidence') or 0.0

    # Device is unknown if type is unknown/empty AND confidence is low
    return device_type.lower() in ('unknown', '', 'none') and confidence < 0.5


# =============================================================================
# SINGLE SOURCE OF TRUTH: device_classifications table
# =============================================================================
# ALL classification data comes from the device_classifications table.
# The devices table ONLY stores: id, mac, ip, vendor, hostname, uid, timestamps.
# DO NOT query classification columns from the devices table!
# =============================================================================

# Core device columns (no classification data)
DEVICE_CORE_COLUMNS = "d.id, d.mac, d.ip, d.vendor, d.hostname, d.uid, d.first_seen, d.last_seen, d.label, d.notes, d.device_name"

# Full device query with classification from normalized tables
# devices = core data (14 cols)
# device_classifications = type, confidence, ownership, relationship
# device_details = hostname, label, notes, device_name, etc.
# device_metadata = tags, custom_name, notes (user-facing)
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
    """Convert a database row to a device dictionary. SINGLE SOURCE OF TRUTH.

    Query column order (from DEVICE_WITH_CLASSIFICATION_QUERY):
    0: id, 1: mac, 2: ip, 3: vendor, 4: uid, 5: first_seen, 6: last_seen,
    7: tags, 8: hostname, 9: label, 10: notes, 11: device_name,
    12: device_type, 13: confidence, 14: ownership, 15: relationship
    """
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
        # Classification from device_classifications table
        "device_type": row[12] or 'unknown',
        "classification_confidence": row[13] or 0.0,
        "ownership": row[14],
        "relationship": row[15] or 'unknown',
        # Aliases for backwards compatibility
        "classification": row[12] or 'unknown',
        "confidence": row[13] or 0.0,
    }


# Cache for device type emojis - loaded from device_types table
_device_type_emoji_cache = None
_device_type_cache_time = 0

def get_device_type_emoji(device_type: str) -> str:
    """Get emoji for a device type from device_types table (with caching)"""
    global _device_type_emoji_cache, _device_type_cache_time
    import time

    # Refresh cache every 5 minutes
    if _device_type_emoji_cache is None or (time.time() - _device_type_cache_time) > 300:
        _device_type_emoji_cache = {}
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT type_name, emoji FROM device_types")
                for row in cursor.fetchall():
                    _device_type_emoji_cache[row[0]] = row[1]
            except:
                pass  # Table might not exist
            conn.close()
        _device_type_cache_time = time.time()

        # Fallback defaults if table empty/missing
        if not _device_type_emoji_cache:
            _device_type_emoji_cache = {
                'laptop': '💻', 'desktop': '🖥️', 'computer': '💻',
                'mobile': '📱', 'phone': '📱', 'tablet': '📱',
                'iot': '🔌', 'sensor': '🔌', 'camera': '📷',
                'network': '🌐', 'router': '🌐', 'switch': '🌐', 'ap': '🌐', 'gateway': '🌐',
                'infrastructure': '🏗️', 'gaming': '🎮', 'console': '🎮',
                'virtual': '🐳', 'vm': '🖥️', 'container': '🐳', 'docker': '🐳',
                'netpet': '🤖', 'scout': '🔭', 'sprite': '✨', 'core': '🏛️', 'guardian': '🛡️',
                'neighbor': '🏘️', 'suspicious': '⚠️', 'blocked': '🚫', 'unknown': '❓'
            }

    return _device_type_emoji_cache.get(device_type, '❓')


def get_db_connection():
    """Get database connection"""
    try:
        return sqlite3.connect(DB_PATH)
    except Exception as e:
        print(f"❌ Database connection error: {e}")
        return None

def get_devices_by_classification(classification: str, limit=50, offset=0) -> List[Dict]:
    """Get devices by classification - uses device_classifications table"""
    conn = get_db_connection()
    if not conn:
        return []

    cursor = conn.cursor()

    if classification == 'trusted' or classification == 'known':
        # Known devices with good confidence
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE dc.device_type IS NOT NULL
              AND dc.device_type != 'unknown'
              AND dc.device_type != ''
              AND dc.confidence >= 0.5
            ORDER BY dc.device_type, d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
    elif classification == 'all':
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            ORDER BY
                CASE COALESCE(dc.device_type, 'unknown')
                    WHEN 'mobile' THEN 1
                    WHEN 'gaming' THEN 2
                    WHEN 'netpet' THEN 3
                    WHEN 'router' THEN 4
                    WHEN 'network' THEN 5
                    WHEN 'iot' THEN 6
                    WHEN 'unknown' THEN 99
                    ELSE 50
                END,
                d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
    elif classification == 'unknown':
        # Unknown = no classification OR low confidence
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE (dc.device_type IS NULL OR dc.device_type = '' OR dc.device_type = 'unknown')
               OR dc.confidence < 0.5
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
    elif classification == 'docker':
        # Docker filter includes all container types
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE dc.device_type IN ('docker', 'container', 'virtual', 'vm')
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
    elif classification == 'personal':
        # Personal = ownership is 'personal'
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE dc.ownership = 'personal'
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
    else:
        # Specific device_type (gaming, mobile, router, netpet, etc.)
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE dc.device_type = ?
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (classification, limit, offset))

    devices = [row_to_device_dict(row) for row in cursor.fetchall()]
    conn.close()
    return devices


def get_device_count(classification=None) -> int:
    """Get total device count - uses device_classifications table"""
    conn = get_db_connection()
    if not conn:
        return 0

    cursor = conn.cursor()

    if classification == 'trusted' or classification == 'known':
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE dc.device_type IS NOT NULL AND dc.device_type != 'unknown' AND dc.device_type != ''
              AND dc.confidence >= 0.5
        """)
    elif classification == 'all':
        cursor.execute("SELECT COUNT(*) FROM devices")
    elif classification == 'unknown':
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE (dc.device_type IS NULL OR dc.device_type = '' OR dc.device_type = 'unknown')
               OR dc.confidence < 0.5
        """)
    elif classification == 'docker':
        # Docker filter includes all container types
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE dc.device_type IN ('docker', 'container', 'virtual', 'vm')
        """)
    elif classification == 'personal':
        # Personal = ownership is 'personal'
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE dc.ownership = 'personal'
        """)
    elif classification:
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE dc.device_type = ?
        """, (classification,))
    else:
        cursor.execute("SELECT COUNT(*) FROM devices")

    count = cursor.fetchone()[0]
    conn.close()
    return count


def get_device_details(mac: str) -> Optional[Dict]:
    """Get detailed information about a specific device - uses device_classifications table"""
    conn = get_db_connection()
    if not conn:
        return None

    cursor = conn.cursor()
    cursor.execute(f"""
        {DEVICE_WITH_CLASSIFICATION_QUERY}
        WHERE UPPER(d.mac) = UPPER(?)
    """, (mac,))

    device_row = cursor.fetchone()
    if not device_row:
        conn.close()
        return None

    device = row_to_device_dict(device_row)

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
    """Get overall network statistics - uses device_classifications table"""
    conn = get_db_connection()
    if not conn:
        return {}

    cursor = conn.cursor()
    stats = {}

    cursor.execute("SELECT COUNT(*) FROM devices")
    stats["total_devices"] = cursor.fetchone()[0]

    # Count by device_type from device_classifications
    cursor.execute("""
        SELECT COALESCE(dc.device_type, 'unknown'), COUNT(*)
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        GROUP BY dc.device_type
    """)
    for row in cursor.fetchall():
        dtype = row[0] or 'unknown'
        stats[f"{dtype}_count"] = row[1]

    # Known vs unknown counts
    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE dc.device_type IS NOT NULL AND dc.device_type != 'unknown' AND dc.device_type != ''
          AND dc.confidence >= 0.5
    """)
    stats["known_count"] = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE (dc.device_type IS NULL OR dc.device_type = '' OR dc.device_type = 'unknown')
           OR dc.confidence < 0.5
    """)
    stats["unknown_count"] = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(DISTINCT device_id)
        FROM sightings
        WHERE seen_at > datetime('now', '-24 hours')
    """)
    stats["active_24h"] = cursor.fetchone()[0]

    conn.close()
    return stats

def classify_device(mac: str, classification: str, label: Optional[str] = None, confidence: float = 0.9) -> bool:
    """Classify a device - writes to device_classifications table"""
    conn = get_db_connection()
    if not conn:
        return False

    cursor = conn.cursor()

    try:
        # Get device ID
        cursor.execute("""
            SELECT id FROM devices
            WHERE UPPER(REPLACE(REPLACE(mac, ':', ''), '-', '')) = UPPER(REPLACE(REPLACE(?, ':', ''), '-', ''))
        """, (mac,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return False

        device_id = row[0]

        # Update device_classifications table - SET is_locked=1 for user classification
        cursor.execute("""
            INSERT INTO device_classifications (device_id, device_type, confidence, classified_by, classified_at, is_locked)
            VALUES (?, ?, ?, 'user', CURRENT_TIMESTAMP, 1)
            ON CONFLICT(device_id) DO UPDATE SET
                device_type = excluded.device_type,
                confidence = excluded.confidence,
                classified_by = 'user',
                classified_at = CURRENT_TIMESTAMP,
                is_locked = 1
        """, (device_id, classification, confidence))

        # Update label in devices table if provided
        if label:
            cursor.execute("""
                UPDATE devices SET hostname = ?
                WHERE id = ?
            """, (label, device_id))

        conn.commit()
        conn.close()
        return True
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


def get_cached_ports_for_device(mac: str, conn) -> List[int]:
    """
    Get open ports from most recent investigation for this device
    Returns list of port numbers or empty list if none found
    """
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT findings
            FROM investigations
            WHERE mac = ?
            AND status = 'complete'
            AND findings IS NOT NULL
            ORDER BY completed_at DESC
            LIMIT 1
        """, (mac,))

        row = cursor.fetchone()
        if row and row[0]:
            findings = json.loads(row[0])
            # Check multiple possible locations for port data
            ports = []

            # From port scan results
            if findings.get('analysis', {}).get('network', {}).get('ports', {}).get('open_ports'):
                ports = findings['analysis']['network']['ports']['open_ports']

            # From external fingerprinting
            elif findings.get('analysis', {}).get('external_fingerprint', {}).get('services'):
                services = findings['analysis']['external_fingerprint']['services']
                ports = [s.get('port') for s in services if s.get('port')]

            return [int(p) for p in ports if p]
    except Exception as e:
        print(f"Error getting cached ports for {mac}: {e}")

    return []


def auto_classify_unknowns(devices: List[Dict]):
    """
    Auto-classify unknown devices that have never been classified

    This ensures "unknown" means "we tried and truly don't know"
    not "we never bothered to check"

    Modifies devices list in-place and updates database
    """
    from core.device_classifier import DeviceClassifier

    conn = get_db_connection()
    if not conn:
        return

    try:
        classifier = DeviceClassifier()
        cursor = conn.cursor()

        for device in devices:
            device_type = device.get('device_type', 'unknown')
            confidence = device.get('classification_confidence', 0.0)

            # Only classify if unknown AND no confidence score
            if device_type == 'unknown' and (confidence is None or confidence == 0.0):
                mac = device.get('mac')
                if not mac:
                    continue

                # Get cached port scan data from previous investigations
                open_ports = get_cached_ports_for_device(mac, conn)

                # Run lightweight classification (no network scans, but use cached ports)
                result = classifier.classify_with_confidence_engine(
                    mac=mac,
                    vendor=device.get('vendor'),
                    hostname=device.get('hostname'),
                    ip=device.get('ip'),
                    open_ports=open_ports if open_ports else None
                )

                # Handle both return formats:
                # - classify_with_confidence_engine returns {'type': ...}
                # - auto_classify_device returns ({'type': ...}, confidence, reasoning)
                new_type = result.get('type') or result.get('device_type', 'unknown')
                new_ownership = result.get('ownership')
                new_purpose = result.get('purpose')
                new_confidence = result.get('confidence', 0.0)

                # Only update if we got a real classification (not unknown with 0 confidence)
                if new_type and new_type != 'unknown' and new_confidence > 0:
                    # Update device dict (for rendering)
                    device['device_type'] = new_type
                    device['ownership'] = new_ownership
                    device['purpose'] = new_purpose
                    device['classification_confidence'] = new_confidence

                    # Update database
                    cursor.execute("""
                        UPDATE devices
                        SET device_type = ?,
                            ownership = ?,
                            purpose = ?,
                            classification_confidence = ?,
                            last_classified_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    """, (new_type, new_ownership, new_purpose, new_confidence, device['id']))

        conn.commit()
    except Exception as e:
        print(f"Auto-classification error: {e}")
    finally:
        conn.close()


def handle_devices_command(args: List[str]):
    """
    Handle /devices command with display modes and filtering

    Usage:
        /devices              → Show YOUR network (uses saved display mode)
        /devices -c           → Compact mode (temp)
        /devices -f           → Full mode (temp)
        /devices -m           → Minimal mode (temp)
        /devices online       → Only online devices
        /devices offline      → Only offline devices
        /devices known        → Only classified devices
        /devices unknown      → Only unclassified devices
        /devices personal     → Only personal devices
        /devices all          → All devices
        /devices history      → Search by date/time
        /devices force_refresh → Re-classify all unknown devices
        /devices refresh      → Same as force_refresh
        /devices [page]       → Paginate results
    """
    # Check for subcommands first
    if args and args[0].lower() == 'history':
        handle_devices_history(args[1:])
        return

    if args and args[0].lower() in ['force_refresh', 'refresh']:
        handle_devices_force_refresh(args[1:])
        return

    # Parse arguments
    display_mode = None  # None = use saved setting
    filter_type = None   # online, offline, known, unknown, personal, all
    page = 1
    per_page = 50  # Increased for compact mode

    # Valid device types that can be used as filters
    device_type_filters = ['docker', 'virtual', 'gaming', 'mobile', 'iot', 'network',
                           'laptop', 'desktop', 'computer', 'tablet', 'camera', 'printer',
                           'nas', 'tv', 'speaker', 'router', 'switch', 'ap', 'gateway']

    # Aliases for container types (all map to 'docker' filter for consistency)
    container_aliases = ['container', 'containers', 'venv', 'vm', 'vms']

    for arg in args:
        if arg.lower() in ['-c', '--compact']:
            display_mode = 'compact'
        elif arg.lower() in ['-f', '--full']:
            display_mode = 'full'
        elif arg.lower() in ['-m', '--minimal']:
            display_mode = 'minimal'
        elif arg.lower() in ['-a', '--all']:
            filter_type = 'all'  # Show ALL including containers
        elif arg.lower() in ['online', 'offline', 'known', 'unknown', 'personal', 'infrastructure', 'netpet', 'blocked', 'all']:
            filter_type = arg.lower()
        elif arg.lower() in container_aliases:
            filter_type = 'docker'  # Map all container aliases to 'docker'
        elif arg.lower() in device_type_filters:
            filter_type = arg.lower()  # Device type filter
        elif arg.isdigit():
            page = int(arg)

    # Get saved display mode if not specified
    if display_mode is None:
        display_mode = get_user_setting('devices_display_mode', 'compact')

    offset = (page - 1) * per_page

    # Get devices based on filter
    if filter_type == 'all':
        devices = get_devices_by_classification('all', per_page, offset)
        total = get_device_count('all')
    elif filter_type in ['personal', 'infrastructure', 'netpet', 'unknown', 'blocked']:
        devices = get_devices_by_classification(filter_type, per_page, offset)
        total = get_device_count(filter_type)
    elif filter_type in device_type_filters:
        # Filter by device_type (docker, gaming, mobile, etc.)
        devices = get_devices_by_classification(filter_type, per_page, offset)
        total = get_device_count(filter_type)
    elif filter_type == 'online':
        devices = get_devices_by_status('online', per_page, offset)
        total = get_device_count_by_status('online')
    elif filter_type == 'offline':
        devices = get_devices_by_status('offline', per_page, offset)
        total = get_device_count_by_status('offline')
    elif filter_type == 'known':
        devices = get_devices_by_classification_status('known', per_page, offset)
        total = get_device_count_by_classification_status('known')
    else:
        # Default: show YOUR network
        devices = get_your_network_devices(per_page, offset)
        total = get_your_network_device_count()

    total_pages = (total + per_page - 1) // per_page if total > 0 else 1

    if not devices:
        msg = f"No {filter_type if filter_type else 'network'} devices found"
        send_telegram_message(msg)
        return

    # AUTO-CLASSIFY: If device is unknown with no confidence, classify it now
    # This ensures "unknown" truly means "we tried and don't know"
    auto_classify_unknowns(devices)

    # Device type emoji map (NEW classification system)
    device_type_emoji = {
        'laptop': '💻', 'desktop': '🖥️', 'computer': '💻',
        'mobile': '📱', 'phone': '📱', 'tablet': '📱',
        'iot': '🔌', 'sensor': '🔌', 'camera': '📷',
        'network': '🌐', 'router': '🌐', 'switch': '🌐', 'ap': '🌐', 'gateway': '🌐',
        'infrastructure': '🏗️',  # PUBLIC infrastructure (Flock cameras, traffic lights)
        'gaming': '🎮', 'console': '🎮',
        'virtual': '🖥️', 'vm': '🖥️', 'container': '🐳', 'docker': '🐳',  # Docker whale!
        'netpet': '🤖', 'scout': '🔭', 'sprite': '✨', 'core': '🏛️', 'guardian': '🛡️',
        'pentest': '🔧', 'mesh': '📡', 'meshtastic': '📡',  # Hacking/radio tools
        'test': '🧪',  # Test/fake devices
        'neighbor': '🏘️', 'suspicious': '⚠️', 'blocked': '🚫',
        'unknown': '❓'
    }

    # Purpose-specific emoji overrides (takes precedence)
    purpose_emoji = {
        'docker': '🐳',
        'container': '🐳',
        'router': '🌐',
        'security': '🛡️',
        'monitoring': '👁️'
    }

    # Legacy classification emoji map (for backwards compatibility)
    legacy_emoji_map = {
        'personal': '📱',
        'mesh': '📡',
        'gaming': '🎮',
        'pentest': '🔧',
        'netpet': '🤖',
        'infrastructure': '🏗️',
        'blocked': '⛔',
        'unknown': '❓'
    }

    # Always render in FULL mode for now to avoid hiding details
    # Compact/minimal modes are disabled until classification is fully trusted
    message = render_devices_full(devices, filter_type, page, total_pages, total)

    send_telegram_message(message)


def check_device_online_status(device: Dict) -> str:
    """
    Check if a device is online.
    For NetPet devices (Potato, Pi Zero), do a live ping instead of relying on stale last_seen.
    Returns: "🟢 Online", "🟡 Recent", or "⚪ Offline"
    """
    import subprocess
    from datetime import datetime, timezone

    device_type = device.get('device_type', 'unknown')
    ip = device.get('ip', '')
    last_seen = device.get('last_seen', 'Never')

    # Special handling for NetPet devices - do live ping
    if device_type == 'netpet' and ip:
        try:
            # Quick ping with 1 second timeout
            result = subprocess.run(
                ['ping', '-c', '1', '-W', '1', ip],
                capture_output=True,
                timeout=3
            )
            if result.returncode == 0:
                return "🟢 Online"
            else:
                return "⚪ Offline"
        except:
            pass  # Fall through to last_seen check

    # Standard last_seen check for other devices
    if last_seen and last_seen != 'Never':
        try:
            if 'T' in last_seen:
                dt = datetime.fromisoformat(last_seen.replace('Z', '+00:00'))
            else:
                dt = datetime.strptime(last_seen, '%Y-%m-%d %H:%M:%S')
                dt = dt.replace(tzinfo=timezone.utc)

            now = datetime.now(timezone.utc)
            time_ago = (now - dt).total_seconds()

            if time_ago < 300:  # 5 minutes
                return "🟢 Online"
            elif time_ago < 3600:  # 1 hour
                return "🟡 Recent"
            else:
                return "⚪ Offline"
        except:
            pass

    return "⚪ Offline"


def render_devices_full(devices: List[Dict], filter_type: str, page: int, total_pages: int, total: int) -> str:
    """Render devices in FULL mode - all devices with full details"""
    # Device type emoji map
    device_type_emoji = {
        'laptop': '💻', 'desktop': '🖥️', 'computer': '💻',
        'mobile': '📱', 'phone': '📱', 'tablet': '📱',
        'iot': '🔌', 'sensor': '🔌', 'camera': '📷',
        'network': '🌐', 'router': '🌐', 'switch': '🌐', 'ap': '🌐', 'gateway': '🌐',
        'infrastructure': '🏗️',
        'gaming': '🎮', 'console': '🎮',
        'virtual': '🖥️', 'vm': '🖥️', 'container': '🐳', 'docker': '🐳',
        'netpet': '🤖', 'scout': '🔭', 'sprite': '✨', 'core': '🏛️', 'guardian': '🛡️',
        'pentest': '🔧', 'mesh': '📡', 'meshtastic': '📡',  # Hacking/radio tools
        'test': '🧪',  # Test/fake devices
        'neighbor': '🏘️', 'suspicious': '⚠️', 'blocked': '🚫',
        'unknown': '❓'
    }

    purpose_emoji = {
        'docker': '🐳', 'container': '🐳', 'router': '🌐',
        'security': '🛡️', 'monitoring': '👁️'
    }

    # Get stats for header
    stats = get_device_stats()

    title = f"{'❓ Unknown' if filter_type == 'unknown' else '🏠 Your Network'} Devices"
    message = f"<b>{title}</b>\n"

    # Show stats line
    if stats:
        stats_parts = []
        if stats.get('online', 0) > 0:
            stats_parts.append(f"🟢 {stats['online']} online")
        if stats.get('offline', 0) > 0:
            stats_parts.append(f"⚪ {stats['offline']} offline")
        if stats.get('unknown', 0) > 0:
            stats_parts.append(f"❓ {stats['unknown']} unknown")
        if stats.get('containers', 0) > 0:
            stats_parts.append(f"🐳 {stats['containers']} containers")

        if stats_parts:
            message += " • ".join(stats_parts) + "\n"

    message += f"Page {page}/{total_pages} ({len(devices)} shown)\n\n"

    for device in devices:
        # Get device_type and use dynamic emoji lookup from device_types table
        device_type = device.get('device_type', 'unknown')
        purpose = device.get('purpose', '')

        # Look up emoji from device_types table (with fallback)
        emoji = purpose_emoji.get(purpose) or get_device_type_emoji(device_type)

        uid = str(device.get('uid', '????')).upper()
        mac = device.get('mac', 'unknown')
        vendor = get_vendor_name(mac, device.get('vendor'))
        hostname = device.get('hostname', 'unknown')
        ip = device.get('ip', 'N/A')
        last_seen = device.get('last_seen', 'Never')

        # Get classification info
        ownership = device.get('ownership')
        purpose = device.get('purpose')
        confidence = device.get('classification_confidence', 0.0)

        # Use the new helper for online status (handles NetPet devices specially)
        status = check_device_online_status(device)

        # Build device label with type/ownership/purpose
        # If hostname is unknown, use purpose or device_type as the label
        if hostname == 'unknown' or not hostname:
            if purpose:
                display_name = purpose
            elif device_type != 'unknown':
                display_name = device_type
            else:
                display_name = 'unknown'
        else:
            display_name = hostname

        # Ensure display_name is never None
        if not display_name:
            display_name = 'unknown'

        if device_type != 'unknown':
            label_parts = [device_type]
            if ownership:
                label_parts.append(ownership)
            if purpose:
                label_parts.append(purpose)
            # Filter out None values before joining
            label_parts = [p for p in label_parts if p]
            device_label = f"{display_name} ({'/'.join(label_parts)})" if label_parts else display_name

            # Add confidence if available and < 100%
            if confidence > 0 and confidence < 1.0:
                device_label += f" [{int(confidence*100)}%]"
        else:
            device_label = display_name

        # Ensure device_label is never None
        if not device_label:
            device_label = 'unknown'

        # Get DNS intelligence for this device
        dns_info = get_device_dns_intelligence(device.get('id'))

        # Get tags from device (stored in device_metadata.tags)
        tags = device.get('tags')
        if tags and isinstance(tags, str):
            try:
                tags = json.loads(tags)
            except:
                tags = None

        # Display vendor or "—" if unknown
        vendor_display = vendor if vendor else "—"

        message += (
            f"{emoji} <b>[{uid}]</b> {status}\n"
            f"   <code>{mac}</code>\n"
            f"   {device_label}\n"
            f"   {vendor_display} | {ip}\n"
        )

        # Add tags if present
        if tags and isinstance(tags, list) and len(tags) > 0:
            message += f"   🏷️ {', '.join(tags)}\n"

        # Add DNS intelligence if available
        if dns_info and dns_info['query_count'] > 0:
            message += f"   🌐 {dns_info['query_count']} DNS queries"
            if dns_info['top_domain']:
                message += f" → {dns_info['top_domain']}"
            message += "\n"

        message += "\n"

    # Pagination
    if total_pages > 1:
        message += f"\n<i>Page {page}/{total_pages} - Use /devices {page+1} for next page</i>"

    return message


def render_devices_compact(devices: List[Dict], filter_type: str, page: int, total_pages: int, total: int) -> str:
    """
    Render devices in COMPACT mode:
    - Group virtual containers with format: [UID] hostname • IP • MAC
    - Compact offline devices with format: [UID] name • IP • MAC
    - Full details for online devices
    """
    from datetime import datetime, timezone

    # Separate devices by type and status
    online_devices = []
    offline_devices = []
    virtual_devices = []

    for device in devices:
        ip = device.get('ip', '')
        device_type = device.get('device_type', 'unknown')
        last_seen = device.get('last_seen', 'Never')

        # Check if virtual container
        is_virtual = (device_type == 'virtual' and
                     (ip.startswith('172.17.') or ip.startswith('172.18.') or ip.startswith('172.19.')))

        # Check if online
        is_online = False
        if last_seen and last_seen != 'Never':
            try:
                if 'T' in last_seen:
                    dt = datetime.fromisoformat(last_seen.replace('Z', '+00:00'))
                else:
                    dt = datetime.strptime(last_seen, '%Y-%m-%d %H:%M:%S')
                    dt = dt.replace(tzinfo=timezone.utc)
                now = datetime.now(timezone.utc)
                time_ago = (now - dt).total_seconds()
                is_online = time_ago < 300  # 5 minutes
            except:
                pass

        if is_virtual:
            virtual_devices.append(device)
        elif is_online:
            online_devices.append(device)
        else:
            offline_devices.append(device)

    # Build message
    physical_count = len(online_devices) + len(offline_devices)
    virtual_count = len(virtual_devices)

    title = f"{'❓ Unknown' if filter_type == 'unknown' else '🏠 Your Network'} Devices"
    message = f"<b>{title}</b>\nPage {page}/{total_pages} ({physical_count} physical"
    if virtual_count > 0:
        message += f" + {virtual_count} virtual"
    message += ")\n\n"

    # Render online devices (full details)
    for device in online_devices:
        message += render_device_full_detail(device)

    # Render virtual containers (grouped) - EXACT FORMAT: [UID] hostname • IP • MAC
    if virtual_devices:
        message += f"🐳 <b>Virtual Infrastructure ({len(virtual_devices)})</b>\n"
        for device in virtual_devices:
            uid = str(device.get('uid', '????')).upper()
            mac = device.get('mac', 'unknown')
            ip = device.get('ip', 'N/A')
            hostname = device.get('hostname', 'unknown')

            # Use actual hostname from database (e.g., "docker-cc:4")
            # If no hostname, fall back to docker-{uid}
            if hostname and hostname != 'unknown':
                display_name = hostname
            else:
                display_name = f"docker-{uid.lower()}"

            message += f"   [{uid}] {display_name} • {ip} • {mac}\n"
        message += "\n"

    # Render offline devices (compact) - EXACT FORMAT: [UID] name • IP • MAC
    if offline_devices:
        message += f"⚪ <b>Offline Devices ({len(offline_devices)})</b>\n"
        for device in offline_devices:
            uid = str(device.get('uid', '????')).upper()
            mac = device.get('mac', 'unknown')
            hostname = device.get('hostname', 'unknown')
            purpose = device.get('purpose', '')
            device_type = device.get('device_type', 'unknown')
            ip = device.get('ip', 'N/A')

            # Determine display name: purpose > hostname > device_type
            if purpose:
                display_name = purpose
            elif hostname and hostname != 'unknown':
                display_name = hostname
            else:
                display_name = device_type

            message += f"   [{uid}] {display_name} • {ip} • {mac}\n"
        message += "\n"

    # Pagination
    if total_pages > 1:
        message += f"\n<i>Page {page}/{total_pages} - Use /devices {page+1} for next page</i>"

    return message


def render_devices_minimal(devices: List[Dict], filter_type: str, page: int, total_pages: int, total: int) -> str:
    """
    Render devices in MINIMAL mode:
    - Only online devices with full details
    - Hide virtual containers and offline devices
    - Show counts of hidden devices
    """
    from datetime import datetime, timezone

    online_devices = []
    offline_count = 0
    virtual_count = 0

    for device in devices:
        ip = device.get('ip', '')
        device_type = device.get('device_type', 'unknown')
        last_seen = device.get('last_seen', 'Never')

        # Check if virtual
        is_virtual = (device_type == 'virtual' and
                     (ip.startswith('172.17.') or ip.startswith('172.18.') or ip.startswith('172.19.')))

        # Check if online
        is_online = False
        if last_seen and last_seen != 'Never':
            try:
                if 'T' in last_seen:
                    dt = datetime.fromisoformat(last_seen.replace('Z', '+00:00'))
                else:
                    dt = datetime.strptime(last_seen, '%Y-%m-%d %H:%M:%S')
                    dt = dt.replace(tzinfo=timezone.utc)
                now = datetime.now(timezone.utc)
                time_ago = (now - dt).total_seconds()
                is_online = time_ago < 300
            except:
                pass

        if is_virtual:
            virtual_count += 1
        elif is_online:
            online_devices.append(device)
        else:
            offline_count += 1

    # Build message
    title = f"{'❓ Unknown' if filter_type == 'unknown' else '🏠 Your Network'} Devices"
    message = f"<b>{title}</b>\nPage {page}/{total_pages} ({len(online_devices)} online)\n\n"

    # Render online devices only
    for device in online_devices:
        message += render_device_full_detail(device)

    # Show hidden counts
    if virtual_count > 0 or offline_count > 0:
        message += "\n"
        if virtual_count > 0:
            message += f"[{virtual_count} virtual containers hidden]\n"
        if offline_count > 0:
            message += f"[{offline_count} offline devices hidden]\n"

    # Pagination
    if total_pages > 1:
        message += f"\n<i>Page {page}/{total_pages} - Use /devices {page+1} for next page</i>"

    return message


def render_device_full_detail(device: Dict) -> str:
    """Render a single device with full details"""
    device_type_emoji = {
        'laptop': '💻', 'desktop': '🖥️', 'computer': '💻',
        'mobile': '📱', 'phone': '📱', 'tablet': '📱',
        'iot': '🔌', 'sensor': '🔌', 'camera': '📷',
        'network': '🌐', 'router': '🌐', 'switch': '🌐', 'ap': '🌐', 'gateway': '🌐',
        'infrastructure': '🏗️', 'gaming': '🎮', 'console': '🎮',
        'virtual': '🖥️', 'vm': '🖥️', 'container': '🐳', 'docker': '🐳',
        'netpet': '🤖', 'scout': '🔭', 'sprite': '✨', 'core': '🏛️', 'guardian': '🛡️',
        'neighbor': '🏘️', 'suspicious': '⚠️', 'blocked': '🚫', 'unknown': '❓'
    }

    device_type = device.get('device_type', 'unknown')
    purpose = device.get('purpose', '')
    emoji = device_type_emoji.get(purpose) or device_type_emoji.get(device_type, '❓')

    uid = str(device.get('uid', '????')).upper()
    mac = device.get('mac', 'unknown')
    vendor = get_vendor_name(mac, device.get('vendor'))
    hostname = device.get('hostname', 'unknown')
    ip = device.get('ip', 'N/A')
    last_seen = device.get('last_seen', 'Never')
    ownership = device.get('ownership')
    confidence = device.get('classification_confidence', 0.0)

    # Status
    status = "🟢 Online"

    # Build label
    if hostname == 'unknown' or not hostname:
        display_name = purpose if purpose else device_type if device_type != 'unknown' else 'unknown'
    else:
        display_name = hostname

    if device_type != 'unknown':
        label_parts = [device_type]
        if ownership:
            label_parts.append(ownership)
        if purpose:
            label_parts.append(purpose)
        label_parts = [p for p in label_parts if p]
        device_label = f"{display_name} ({'/'.join(label_parts)})" if label_parts else display_name
        if confidence > 0 and confidence < 1.0:
            device_label += f" [{int(confidence*100)}%]"
    else:
        device_label = display_name

    # Get DNS info
    dns_info = get_device_dns_intelligence(device.get('id'))

    # Display vendor or "—" if unknown
    vendor_display = vendor if vendor else "—"

    result = (
        f"{emoji} <b>[{uid}]</b> {status}\n"
        f"   <code>{mac}</code>\n"
        f"   {device_label}\n"
        f"   {vendor_display} | {ip}\n"
    )

    if dns_info and dns_info['query_count'] > 0:
        result += f"   🌐 {dns_info['query_count']} DNS queries"
        if dns_info['top_domain']:
            result += f" → {dns_info['top_domain']}"
        result += "\n"

    result += "\n"
    return result


# HELPER FUNCTIONS:
def get_your_network_devices(limit: int = 10, offset: int = 0) -> List[Dict]:
    """
    Get YOUR network devices - uses device_classifications table

    EXCLUDES: docker, container, virtual, vm (use /devices docker to see them)
    """
    conn = get_db_connection()
    if not conn:
        return []

    cursor = conn.cursor()
    cursor.execute(f"""
        {DEVICE_WITH_CLASSIFICATION_QUERY}
        WHERE
            -- EXCLUDE containers/virtual devices
            (dc.device_type IS NULL OR dc.device_type NOT IN ('docker', 'container', 'virtual', 'vm'))
            AND (
                -- Include personal devices
                (dc.ownership = 'personal' OR dc.relationship = 'personal')
                -- Include friends and allowlist
                OR dc.relationship IN ('friend', 'allowlist')
                -- Include NetPet devices
                OR dc.device_type IN ('pentest', 'netpet') OR dc.ownership = 'netpet'
                -- Include network infrastructure (NOT docker/container)
                OR dc.device_type IN ('network', 'router', 'switch', 'ap', 'gateway')
                -- Include gaming devices
                OR dc.device_type = 'gaming'
                -- Include IoT devices
                OR dc.device_type = 'iot'
                -- Include mobile devices
                OR dc.device_type = 'mobile'
                -- Include computers
                OR dc.device_type IN ('computer', 'laptop', 'desktop')
            )
        ORDER BY
            CASE
                WHEN dc.relationship = 'personal' THEN 1
                WHEN dc.relationship = 'friend' THEN 2
                WHEN dc.device_type IN ('netpet', 'pentest') THEN 3
                WHEN dc.device_type = 'network' THEN 4
                ELSE 5
            END,
            d.last_seen DESC
        LIMIT ? OFFSET ?
    """, (limit, offset))
    devices = [row_to_device_dict(row) for row in cursor.fetchall()]
    conn.close()
    return devices


def get_your_network_device_count() -> int:
    """Count devices in your network (excludes containers)"""
    conn = get_db_connection()
    if not conn:
        return 0

    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE
            (dc.device_type IS NULL OR dc.device_type NOT IN ('docker', 'container', 'virtual', 'vm'))
            AND (
                (dc.ownership = 'personal' OR dc.relationship = 'personal')
                OR dc.relationship IN ('friend', 'allowlist')
                OR dc.device_type IN ('pentest', 'netpet') OR dc.ownership = 'netpet'
                OR dc.device_type IN ('network', 'router', 'switch', 'ap', 'gateway')
                OR dc.device_type = 'gaming'
                OR dc.device_type = 'iot'
                OR dc.device_type = 'mobile'
                OR dc.device_type IN ('computer', 'laptop', 'desktop')
            )
    """)
    count = cursor.fetchone()[0]
    conn.close()
    return count


def get_container_count() -> int:
    """Count docker/container/virtual devices"""
    conn = get_db_connection()
    if not conn:
        return 0

    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE dc.device_type IN ('docker', 'container', 'virtual', 'vm')
    """)
    count = cursor.fetchone()[0]
    conn.close()
    return count


def normalize_timestamp_sql(column: str) -> str:
    """Generate SQL to normalize mixed timestamp formats to UTC for comparison.

    Handles both:
    - '2025-12-01 22:22:47' (space format, already UTC)
    - '2025-12-01T16:20:02-06:00' (ISO format with T and timezone offset)

    For ISO format with -06:00 offset: adds 6 hours to convert to UTC
    For space format: assumes already UTC, uses as-is

    Uses SQLite's datetime() with modifier to add hours when timezone is present.
    """
    # If contains 'T', it's ISO with timezone - need to convert to UTC
    # CASE: if timestamp contains '-06:00', add 6 hours; if '-05:00' add 5 hours, etc.
    # Simplified: extract hour offset and add it
    # For CST (-06:00), we add 6 hours to get UTC
    return f"""
        CASE
            WHEN {column} LIKE '%T%' THEN
                datetime(SUBSTR(REPLACE({column}, 'T', ' '), 1, 19),
                         '+' || SUBSTR({column}, -5, 2) || ' hours')
            ELSE {column}
        END
    """


def get_device_stats() -> Dict:
    """Get comprehensive device statistics for /devices header

    NOTE: NetPet devices are always counted as 'online' (they use live ping, not last_seen)
    Uses normalized timestamp comparison to handle mixed formats (ISO with T vs space format)
    """
    from datetime import datetime, timezone, timedelta

    conn = get_db_connection()
    if not conn:
        return {}

    cursor = conn.cursor()
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime('%Y-%m-%d %H:%M:%S')

    # Normalize timestamp to UTC: convert ISO with timezone offset to UTC
    ts_norm = normalize_timestamp_sql("d.last_seen")

    # Count online: recent last_seen OR netpet devices (excluding containers)
    cursor.execute(f"""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE ({ts_norm} > ? OR dc.device_type = 'netpet')
          AND (dc.device_type IS NULL OR dc.device_type NOT IN ('docker', 'container', 'virtual', 'vm'))
    """, (cutoff,))
    online = cursor.fetchone()[0] or 0

    # Count offline: old last_seen, NOT netpet, NOT container
    cursor.execute(f"""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE ({ts_norm} <= ? OR d.last_seen IS NULL)
          AND (dc.device_type IS NULL OR dc.device_type NOT IN ('docker', 'container', 'virtual', 'vm', 'netpet'))
    """, (cutoff,))
    offline = cursor.fetchone()[0] or 0

    # Count containers
    cursor.execute("""
        SELECT COUNT(*) FROM device_classifications
        WHERE device_type IN ('docker', 'container', 'virtual', 'vm')
    """)
    containers = cursor.fetchone()[0] or 0

    # Count unknown (excluding containers and netpet)
    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE (dc.device_type IS NULL OR dc.device_type = 'unknown' OR dc.device_type = '')
          AND (dc.device_type IS NULL OR dc.device_type NOT IN ('docker', 'container', 'virtual', 'vm'))
    """)
    unknown = cursor.fetchone()[0] or 0

    conn.close()
    return {
        'online': online,
        'offline': offline,
        'containers': containers,
        'unknown': unknown,
        'total': online + offline
    }


def normalize_timestamp_sql(column: str) -> str:
    """Generate SQL to normalize mixed timestamp formats to UTC for comparison.

    Handles both:
    - '2025-12-01 22:22:47' (space format, already UTC)
    - '2025-12-01T16:20:02-06:00' (ISO format with T and timezone offset)

    For ISO format with -06:00 offset: adds 6 hours to convert to UTC
    For space format: assumes already UTC, uses as-is

    Uses SQLite's datetime() with modifier to add hours when timezone is present.
    """
    # If contains 'T', it's ISO with timezone - need to convert to UTC
    # CASE: if timestamp contains '-06:00', add 6 hours; if '-05:00' add 5 hours, etc.
    # Simplified: extract hour offset and add it
    # For CST (-06:00), we add 6 hours to get UTC
    return f"""
        CASE
            WHEN {column} LIKE '%T%' THEN
                datetime(SUBSTR(REPLACE({column}, 'T', ' '), 1, 19),
                         '+' || SUBSTR({column}, -5, 2) || ' hours')
            ELSE {column}
        END
    """


def get_devices_by_status(status: str, limit: int = 50, offset: int = 0) -> List[Dict]:
    """Get devices by online/offline status - uses device_classifications table

    EXCLUDES containers/docker by default (use /devices docker to see them)
    NOTE: NetPet devices use live ping in display, so we include them in 'online' regardless of last_seen
    """
    from datetime import datetime, timezone, timedelta

    conn = get_db_connection()
    if not conn:
        return []

    cursor = conn.cursor()
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime('%Y-%m-%d %H:%M:%S')

    # Container types to exclude by default
    container_exclusion = "AND (dc.device_type IS NULL OR dc.device_type NOT IN ('docker', 'container', 'virtual', 'vm'))"

    # Normalize timestamp for comparison (handles mixed formats)
    last_seen_normalized = normalize_timestamp_sql("d.last_seen")

    if status == 'online':
        # Include devices with recent last_seen OR netpet devices (they use live ping)
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE ({last_seen_normalized} > ? OR dc.device_type = 'netpet')
            {container_exclusion}
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (cutoff, limit, offset))
    else:  # offline
        # For offline, exclude netpet devices (they use live ping, not last_seen)
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE ({last_seen_normalized} <= ? OR d.last_seen IS NULL)
            {container_exclusion}
            AND (dc.device_type IS NULL OR dc.device_type != 'netpet')
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (cutoff, limit, offset))

    devices = [row_to_device_dict(row) for row in cursor.fetchall()]
    conn.close()
    return devices


def get_device_count_by_status(status: str) -> int:
    """Count devices by online/offline status (excludes containers)

    NOTE: NetPet devices use live ping, so they're counted as 'online' regardless of last_seen
    Uses normalized timestamp comparison to handle mixed formats
    """
    from datetime import datetime, timezone, timedelta

    conn = get_db_connection()
    if not conn:
        return 0

    cursor = conn.cursor()
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime('%Y-%m-%d %H:%M:%S')

    # Normalize timestamp: replace T with space, take first 19 chars
    ts_norm = "SUBSTR(REPLACE(last_seen, 'T', ' '), 1, 19)"

    # Exclude containers from counts
    container_exclusion = """
        AND d.id NOT IN (
            SELECT device_id FROM device_classifications
            WHERE device_type IN ('docker', 'container', 'virtual', 'vm')
        )
    """

    if status == 'online':
        # Include devices with recent last_seen OR netpet devices (they use live ping)
        cursor.execute(f"""
            SELECT COUNT(*) FROM devices d
            WHERE ({ts_norm} > ? OR d.id IN (
                SELECT device_id FROM device_classifications WHERE device_type = 'netpet'
            ))
            {container_exclusion}
        """, (cutoff,))
    else:
        # For offline, exclude netpet (uses live ping)
        cursor.execute(f"""
            SELECT COUNT(*) FROM devices d
            WHERE ({ts_norm} <= ? OR last_seen IS NULL)
            {container_exclusion}
            AND d.id NOT IN (
                SELECT device_id FROM device_classifications WHERE device_type = 'netpet'
            )
        """, (cutoff,))

    count = cursor.fetchone()[0]
    conn.close()
    return count


def get_devices_by_classification_status(status: str, limit: int = 50, offset: int = 0) -> List[Dict]:
    """Get devices by classification status (known/unknown) - uses device_classifications table"""
    conn = get_db_connection()
    if not conn:
        return []

    cursor = conn.cursor()

    if status == 'known':
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE dc.device_type IS NOT NULL
              AND dc.device_type != 'unknown'
              AND dc.device_type != ''
              AND dc.confidence >= 0.5
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
    else:  # unknown
        cursor.execute(f"""
            {DEVICE_WITH_CLASSIFICATION_QUERY}
            WHERE (dc.device_type IS NULL OR dc.device_type = '' OR dc.device_type = 'unknown')
               OR dc.confidence < 0.5
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))

    devices = [row_to_device_dict(row) for row in cursor.fetchall()]
    conn.close()
    return devices


def get_device_count_by_classification_status(status: str) -> int:
    """Count devices by classification status - uses device_classifications table"""
    conn = get_db_connection()
    if not conn:
        return 0

    cursor = conn.cursor()

    if status == 'known':
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE dc.device_type IS NOT NULL AND dc.device_type != 'unknown' AND dc.device_type != ''
              AND dc.confidence >= 0.5
        """)
    else:
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE (dc.device_type IS NULL OR dc.device_type = '' OR dc.device_type = 'unknown')
               OR dc.confidence < 0.5
        """)

    count = cursor.fetchone()[0]
    conn.close()
    return count


def get_user_setting(key: str, default: str = None) -> str:
    """Get user setting from database"""
    conn = get_db_connection()
    if not conn:
        return default

    cursor = conn.cursor()
    cursor.execute("SELECT value FROM user_settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()

    return row[0] if row else default


def set_user_setting(key: str, value: str) -> bool:
    """Set user setting in database"""
    conn = get_db_connection()
    if not conn:
        return False

    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO user_settings (key, value, updated_at)
        VALUES (?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = CURRENT_TIMESTAMP
    """, (key, value))
    conn.commit()
    conn.close()
    return True


def get_device_dns_intelligence(device_id: int) -> Dict:
    """Get DNS intelligence for a device"""
    conn = get_db_connection()
    if not conn:
        return {'query_count': 0, 'top_domain': None, 'recent_domains': []}

    cursor = conn.cursor()

    # Get query count and top domain
    cursor.execute("""
        SELECT COUNT(*) as count,
               (SELECT domain FROM dns_queries
                WHERE device_id = ?
                GROUP BY domain
                ORDER BY COUNT(*) DESC
                LIMIT 1) as top_domain
        FROM dns_queries
        WHERE device_id = ?
    """, (device_id, device_id))

    result = cursor.fetchone()
    query_count = result[0] if result else 0
    top_domain = result[1] if result and len(result) > 1 else None

    # Get recent domains (last 5)
    cursor.execute("""
        SELECT DISTINCT domain
        FROM dns_queries
        WHERE device_id = ?
        ORDER BY query_time DESC
        LIMIT 5
    """, (device_id,))

    recent_domains = [row[0] for row in cursor.fetchall()]

    conn.close()

    return {
        'query_count': query_count,
        'top_domain': top_domain,
        'recent_domains': recent_domains
    }


def get_vendor_name(mac: str, current_vendor: str = None) -> str:
    """
    Get vendor name with multi-signal resolution.

    Priority:
    1. Valid vendor already in DB (user-set or previously resolved)
    2. vendor_resolver (DHCP hostname + OUI)
    3. OUI lookup only
    4. None (NOT "Unknown" - let caller decide display)

    Args:
        mac: MAC address
        current_vendor: Current vendor from database

    Returns:
        Vendor name or None
    """
    # Bad vendor values to ignore
    BAD_VENDORS = ['None', 'Unknown', '', 'null', 'Unknown locally administered']

    # If we have a valid vendor in DB, use it
    if current_vendor and current_vendor not in BAD_VENDORS:
        return current_vendor

    # Try vendor_resolver (multi-signal: DHCP hostname + OUI)
    try:
        sys.path.insert(0, '/opt/netpet/core')
        from vendor_resolver import resolve_vendor
        vendor, source = resolve_vendor(mac)
        if vendor:
            return vendor
    except ImportError:
        pass
    except Exception as e:
        pass

    # Fallback: OUI lookup only
    try:
        sys.path.insert(0, '/opt/netpet/core')
        from oui_manager import OUIManager
        oui = OUIManager()
        vendor = oui.lookup(mac)
        if vendor:
            return vendor
    except Exception as e:
        pass

    # Return None, not "Unknown" - let caller decide display
    return None


def get_device_by_uid(uid: str) -> Optional[Dict]:
    """Get device by UID (last 4 chars of MAC) - uses device_classifications table"""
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
    """Get device by MAC address - uses device_classifications table"""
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

    Search order:
    1. UID (4 chars, case-insensitive)
    2. MAC (12 chars, case-insensitive)
    3. Friendly name from device_relationships (case-insensitive)
    4. device_name field (case-insensitive)

    Display rules:
    - UID: ALWAYS UPPERCASE
    - Names: Case-preserved as stored

    Args:
        identifier: UID (e.g., 'a920'), MAC (e.g., '9C:13:9E:A0:A9:20'), or name (e.g., 'flipper')

    Returns:
        Device dict or None if not found
    """
    if not identifier:
        return None

    # Remove colons/dashes and normalize for UID/MAC check
    clean_input = identifier.replace(':', '').replace('-', '').strip()

    # Try UID (4 chars)
    if len(clean_input) == 4:
        return get_device_by_uid(clean_input.upper())

    # Try MAC (12 chars)
    elif len(clean_input) == 12:
        device = get_device_by_mac(identifier)
        if device:
            return device
        # Also try as UID (last 4 chars)
        uid = clean_input[-4:].upper()
        return get_device_by_uid(uid)

    # Try friendly name (case-insensitive)
    conn = get_db_connection()
    cursor = conn.cursor()

    # Search in device_relationships.friendly_name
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

    # Search in device_details.custom_name (NORMALIZED SCHEMA)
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

    # Otherwise try both
    device = get_device_by_mac(uid_or_mac)
    if device:
        return device

    return get_device_by_uid(clean_input)


def handle_devices_force_refresh(args: List[str]):
    """
    Force re-classification of devices

    Usage:
        /devices force_refresh          → Re-classify all unknown devices
        /devices refresh unknown        → Same as above
        /devices refresh all            → Re-classify ALL devices
        /devices refresh <tag>          → Re-classify devices with specific tag
    """
    from core.device_classifier import DeviceClassifier

    # Parse filter
    filter_type = 'unknown'  # Default: only unknown
    if args:
        filter_type = args[0].lower()

    send_telegram_message("🔄 Starting device re-classification...")

    conn = get_db_connection()
    if not conn:
        send_telegram_message("❌ Database connection failed")
        return

    try:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Get devices to reclassify based on filter
        if filter_type == 'all':
            # Even with 'all', skip high-confidence classifications (> 0.8)
            # Use 'all force' to truly reclassify everything
            cursor.execute("""
                SELECT d.id, d.mac, d.ip, d.vendor, dd.hostname,
                       COALESCE(dc.device_type, 'unknown') as device_type,
                       COALESCE(dc.confidence, 0.0) as classification_confidence
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN device_details dd ON d.id = dd.device_id
                WHERE d.mac IS NOT NULL
                  AND (dc.confidence IS NULL OR dc.confidence < 0.8)
            """)
        elif filter_type == 'force':
            # Truly reclassify everything, even high-confidence
            cursor.execute("""
                SELECT d.id, d.mac, d.ip, d.vendor, dd.hostname,
                       COALESCE(dc.device_type, 'unknown') as device_type,
                       COALESCE(dc.confidence, 0.0) as classification_confidence
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN device_details dd ON d.id = dd.device_id
                WHERE d.mac IS NOT NULL
            """)
        elif filter_type == 'unknown':
            # Query unknown devices from device_classifications table
            cursor.execute("""
                SELECT d.id, d.mac, d.ip, d.vendor, dd.hostname,
                       COALESCE(dc.device_type, 'unknown') as device_type,
                       COALESCE(dc.confidence, 0.0) as classification_confidence
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN device_details dd ON d.id = dd.device_id
                WHERE ((dc.device_type IS NULL OR dc.device_type = '' OR dc.device_type = 'unknown')
                   OR dc.confidence < 0.5)
                  AND d.mac IS NOT NULL
            """)
        else:
            # Check if it's a tag
            cursor.execute("""
                SELECT d.id, d.mac, d.ip, d.vendor, dd.hostname,
                       COALESCE(dc.device_type, 'unknown') as device_type,
                       COALESCE(dc.confidence, 0.0) as classification_confidence
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN device_details dd ON d.id = dd.device_id
                JOIN device_metadata dm ON d.id = dm.device_id
                WHERE dm.tags LIKE ? AND d.mac IS NOT NULL
            """, (f'%"{filter_type}"%',))

        devices = cursor.fetchall()

        if not devices:
            send_telegram_message(f"No devices found matching filter: {filter_type}")
            conn.close()
            return

        # Initialize classifier
        classifier = DeviceClassifier()

        reclassified = 0
        still_unknown = 0

        for device in devices:
            device_id = device['id']
            mac = device['mac']
            ip = device['ip']
            vendor = device['vendor']
            hostname = device['hostname']
            current_type = device['device_type']
            current_confidence = device['classification_confidence'] or 0.0

            # Get cached port scan data from previous investigations
            open_ports = get_cached_ports_for_device(mac, conn)

            # Run classification (with cached ports if available)
            result = classifier.classify_with_confidence_engine(
                mac=mac,
                vendor=vendor,
                hostname=hostname,
                ip=ip,
                open_ports=open_ports if open_ports else None
            )

            # Handle both return formats: 'type' (from confidence engine) or 'device_type'
            # CRITICAL: NEVER default to 'unknown' - leave as None if no classification
            new_type = result.get('type') or result.get('device_type')
            ownership = result.get('ownership')
            purpose = result.get('purpose')
            new_confidence = result.get('confidence', 0.0)

            # CRITICAL: Skip if new_type is 'unknown' or None - we NEVER write 'unknown'
            if not new_type or new_type.lower() == 'unknown':
                continue  # Skip this device, don't write 'unknown'

            # Only update if new classification is BETTER than current
            # Better means: higher confidence OR (same confidence but not unknown)
            should_update = False

            if current_type in ('unknown', None, ''):
                # Current is unknown - any real classification is better
                should_update = True
            elif new_confidence > current_confidence:
                # New has higher confidence - always update
                should_update = True

            if should_update:
                # Update device_classifications table (normalized schema) - SKIP if is_locked = 1
                cursor.execute("""
                    INSERT INTO device_classifications (device_id, device_type, confidence, ownership, classified_at, is_locked)
                    VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, 0)
                    ON CONFLICT(device_id) DO UPDATE SET
                        device_type = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.device_type ELSE excluded.device_type END,
                        confidence = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.confidence ELSE excluded.confidence END,
                        ownership = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.ownership ELSE COALESCE(excluded.ownership, device_classifications.ownership) END,
                        classified_at = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_at ELSE CURRENT_TIMESTAMP END
                """, (device_id, new_type, new_confidence, ownership))

                # Update purpose in device_details if provided
                # Columns: device_id, custom_name, hostname, label, notes, model, purpose, oui, location, name_source, updated_at
                if purpose:
                    cursor.execute("""
                        INSERT INTO device_details (device_id, purpose)
                        VALUES (?, ?)
                        ON CONFLICT(device_id) DO UPDATE SET
                            purpose = COALESCE(excluded.purpose, device_details.purpose),
                            updated_at = CURRENT_TIMESTAMP
                    """, (device_id, purpose))

                if new_type != 'unknown':
                    reclassified += 1
                else:
                    still_unknown += 1
            else:
                # Skipped - kept existing better classification
                if current_type != 'unknown':
                    reclassified += 1  # Count as already classified
                else:
                    still_unknown += 1

        conn.commit()

        # Send summary
        message = f"✅ <b>Re-classification complete</b>\n\n"
        message += f"📊 Processed: {len(devices)} devices\n"
        message += f"✨ Classified: {reclassified}\n"
        message += f"❓ Still unknown: {still_unknown}\n"

        send_telegram_message(message)

    except Exception as e:
        send_telegram_message(f"❌ Re-classification failed: {e}")
    finally:
        conn.close()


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
        vendor_display = vendor if vendor else "—"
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
        message += f"🏢 <b>Vendor:</b> {vendor_display}\n"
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
    vendor_display = vendor if vendor else "—"

    message = f"<b>{status_emoji} Device Information</b>\n\n"
    message += f"<b>UID:</b> <code>{uid}</code>\n"
    message += f"<b>MAC:</b> <code>{mac}</code>\n"
    message += f"<b>IP:</b> {device['ip']}\n"
    message += f"<b>Vendor:</b> {vendor_display}\n"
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
    Handle /classify command - clean syntax with flags for ownership

    Usage:
        /classify <uid> <type> [purpose] [-p|-w|-g]

    Flags:
        -p = personal (your devices)
        -w = work (work devices)
        -g = guest (visitor devices)

    Examples:
        /classify 46FF netpet scout -p     → netpet/scout/personal
        /classify F7D1 mobile -p           → mobile/personal
        /classify D601 network router      → network/router
        /classify 3FBB gaming ps5 -p       → gaming/ps5/personal
    """
    if len(args) < 2:
        send_telegram_message(
            "❌ Usage: /classify &lt;uid&gt; &lt;type&gt; [purpose] [-p|-w|-g]\n\n"
            "<b>Device Types:</b>\n"
            "• <code>laptop</code> 💻  • <code>desktop</code> 🖥️\n"
            "• <code>mobile</code> 📱  • <code>tablet</code> 📱\n"
            "• <code>iot</code> 🔌     • <code>network</code> 🌐\n"
            "• <code>gaming</code> 🎮  • <code>container</code> 🐳\n"
            "• <code>netpet</code> 🤖  • <code>pentest</code> 🔓\n\n"
            "<b>Ownership Flags:</b>\n"
            "• <code>-p</code> = personal (your devices)\n"
            "• <code>-w</code> = work\n"
            "• <code>-g</code> = guest\n\n"
            "<b>Examples:</b>\n"
            "<code>/classify 46FF netpet scout -p</code>\n"
            "<code>/classify F7D1 mobile -p</code>\n"
            "<code>/classify D601 network router</code>\n"
            "<code>/classify 3FBB gaming ps5 -p</code>"
        )
        return

    # Parse arguments - UID first, then type, then purpose, with optional ownership flag
    identifier = None
    device_type = None
    ownership = None
    purpose_parts = []

    valid_types = ['laptop', 'desktop', 'mobile', 'tablet', 'iot', 'network', 'infrastructure',
                   'gaming', 'container', 'virtual', 'computer', 'phone', 'netpet', 'pentest', 'unknown']

    # Ownership flags
    ownership_flags = {'-p': 'personal', '-w': 'work', '-g': 'guest'}

    for arg in args:
        arg_lower = arg.lower()

        # Check ownership flags first
        if arg_lower in ownership_flags:
            ownership = ownership_flags[arg_lower]
            continue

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

        # Everything else is purpose (e.g., "scout", "router", "ps5")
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

    # Update device in database (NORMALIZED SCHEMA)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # Get device_id first
        cursor.execute("SELECT id FROM devices WHERE UPPER(mac) = UPPER(?)", (mac,))
        row = cursor.fetchone()
        if not row:
            send_telegram_message(f"❌ Device not found in database")
            conn.close()
            return
        device_id = row[0]

        # Update device_classifications table - SET is_locked=1 to prevent scanners from overwriting
        cursor.execute("""
            INSERT INTO device_classifications (device_id, device_type, confidence, ownership, classified_at, classified_by, is_locked)
            VALUES (?, ?, 1.0, ?, CURRENT_TIMESTAMP, 'user_classify', 1)
            ON CONFLICT(device_id) DO UPDATE SET
                device_type = excluded.device_type,
                confidence = 1.0,
                ownership = excluded.ownership,
                classified_at = CURRENT_TIMESTAMP,
                classified_by = 'user_classify',
                is_locked = 1
        """, (device_id, device_type, ownership))

        # Update purpose in device_details if provided
        if purpose:
            cursor.execute("""
                INSERT INTO device_details (device_id, purpose, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(device_id) DO UPDATE SET
                    purpose = excluded.purpose,
                    updated_at = CURRENT_TIMESTAMP
            """, (device_id, purpose))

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
                'iot': '🔌', 'infrastructure': '🌐', 'network': '🌐', 'gaming': '🎮',
                'virtual': '🖥️', 'container': '🐳', 'computer': '💻', 'phone': '📱',
                'router': '🌐', 'netpet': '🤖', 'pentest': '🔓', 'unknown': '❓'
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
                'iot': '🔌', 'infrastructure': '🌐', 'network': '🌐', 'gaming': '🎮',
                'virtual': '🖥️', 'container': '🐳', 'netpet': '🤖', 'pentest': '🔓'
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
    """Handle /status command"""
    if not MODULAR_ENABLED or not CAPABILITIES or not COMMAND_ROUTER:
        send_telegram_message("⚠️  Modular system not available")
        return

    from module_loader import load_modules
    modules = load_modules(CAPABILITIES)
    message = get_system_status(modules, CAPABILITIES)
    send_telegram_message(message)


def handle_health_command():
    """Handle /health command - Show system health (CPU, RAM, disk, uptime)"""
    import subprocess
    import os

    try:
        # Get system stats
        # CPU load
        load1, load5, load15 = os.getloadavg()

        # Memory
        mem_result = subprocess.run(['free', '-m'], capture_output=True, text=True, timeout=5)
        mem_lines = mem_result.stdout.strip().split('\n')
        if len(mem_lines) > 1:
            mem_parts = mem_lines[1].split()
            mem_total = int(mem_parts[1])
            mem_used = int(mem_parts[2])
            mem_pct = round(mem_used / mem_total * 100)
        else:
            mem_total, mem_used, mem_pct = 0, 0, 0

        # Disk
        disk_result = subprocess.run(['df', '-h', '/'], capture_output=True, text=True, timeout=5)
        disk_lines = disk_result.stdout.strip().split('\n')
        if len(disk_lines) > 1:
            disk_parts = disk_lines[1].split()
            disk_total = disk_parts[1]
            disk_used = disk_parts[2]
            disk_pct = disk_parts[4]
        else:
            disk_total, disk_used, disk_pct = "?", "?", "?"

        # Uptime
        uptime_result = subprocess.run(['uptime', '-p'], capture_output=True, text=True, timeout=5)
        uptime = uptime_result.stdout.strip().replace('up ', '')

        # Temperature (ARM specific)
        temp = "N/A"
        try:
            with open('/sys/class/thermal/thermal_zone0/temp', 'r') as f:
                temp_raw = int(f.read().strip())
                temp = f"{temp_raw / 1000:.1f}°C"
        except:
            pass

        # Docker containers
        docker_result = subprocess.run(['docker', 'ps', '--format', '{{.Names}}'],
                                       capture_output=True, text=True, timeout=5)
        containers = docker_result.stdout.strip().split('\n') if docker_result.stdout.strip() else []
        containers = [c for c in containers if c]  # Filter empty

        # NetPet services
        services = []
        for svc in ['netpet-telegram', 'netpet_monitor']:
            svc_result = subprocess.run(['systemctl', 'is-active', svc],
                                       capture_output=True, text=True, timeout=5)
            status = "✅" if svc_result.stdout.strip() == 'active' else "❌"
            services.append(f"{status} {svc}")

        # Pi Zero status (ping via Tailscale)
        pi_status = "❌ Offline"
        try:
            ping_result = subprocess.run(['ping', '-c', '1', '-W', '2', '100.117.227.81'],
                                        capture_output=True, timeout=5)
            if ping_result.returncode == 0:
                pi_status = "✅ Online"
        except:
            pass

        msg = "<b>🏥 System Health</b>\n\n"
        msg += f"<b>🖥️ Potato (Le Potato)</b>\n"
        msg += f"   CPU: {load1:.2f} / {load5:.2f} / {load15:.2f}\n"
        msg += f"   RAM: {mem_used}MB / {mem_total}MB ({mem_pct}%)\n"
        msg += f"   Disk: {disk_used} / {disk_total} ({disk_pct})\n"
        msg += f"   Temp: {temp}\n"
        msg += f"   Uptime: {uptime}\n\n"

        msg += f"<b>🐳 Docker Containers ({len(containers)})</b>\n"
        for c in containers[:5]:
            msg += f"   ✅ {c}\n"
        if len(containers) > 5:
            msg += f"   ... and {len(containers) - 5} more\n"
        msg += "\n"

        msg += f"<b>⚙️ Services</b>\n"
        for svc in services:
            msg += f"   {svc}\n"
        msg += "\n"

        msg += f"<b>🔭 Pi Zero</b>: {pi_status}\n"

        send_telegram_message(msg)

    except Exception as e:
        send_telegram_message(f"❌ Health check error: {e}")


def handle_hardware_command(args: List[str]):
    """
    Handle /hardware command - Show detected hardware and protocol status

    Usage:
        /hardware         → Show all hardware status
        /hardware wifi    → WiFi adapters
        /hardware ble     → Bluetooth adapters
        /hardware zigbee  → Zigbee (CC2531)
        /hardware zwave   → Z-Wave stick
    """
    # Import handlers
    try:
        from core.protocol_handlers import WiFiHandler, BLEHandler, ZigbeeHandler, ZWaveHandler
        handlers_available = True
    except ImportError as e:
        handlers_available = False
        send_telegram_message(f"❌ Protocol handlers not available: {e}")
        return

    # Filter by protocol if specified
    protocol_filter = args[0].lower() if args else None

    msg = "<b>🔧 Hardware Status</b>\n\n"

    # WiFi
    if not protocol_filter or protocol_filter == 'wifi':
        try:
            wifi = WiFiHandler(DB_PATH)
            msg += "<b>📶 WiFi:</b>\n"
            msg += f"  Interface: <code>{wifi.interface}</code>\n"
            ifaces = wifi.all_interfaces if hasattr(wifi, 'all_interfaces') else []
            if ifaces:
                msg += f"  All adapters: {', '.join(ifaces)}\n"
            msg += "  Status: ✅ Ready\n\n"
        except Exception as e:
            msg += f"<b>📶 WiFi:</b> ❌ {e}\n\n"

    # BLE
    if not protocol_filter or protocol_filter == 'ble':
        try:
            ble = BLEHandler(DB_PATH)
            available = ble.check_available()
            status = "✅ Ready" if available else "❌ Not available"
            msg += f"<b>📱 Bluetooth:</b>\n"
            msg += f"  Adapter: <code>{ble.adapter}</code>\n"
            msg += f"  Status: {status}\n\n"
        except Exception as e:
            msg += f"<b>📱 Bluetooth:</b> ❌ {e}\n\n"

    # Zigbee
    if not protocol_filter or protocol_filter == 'zigbee':
        try:
            zigbee = ZigbeeHandler(DB_PATH)
            status = zigbee.check_available()
            if status['available']:
                msg += f"<b>🐝 Zigbee:</b>\n"
                msg += f"  Device: {status['device_name']}\n"
                msg += f"  USB: <code>{status['device']}</code>\n"
                tools = [k for k, v in status['tools'].items() if v]
                if tools:
                    msg += f"  Tools: {', '.join(tools)}\n"
                else:
                    msg += f"  Tools: ⚠️ None (pip install killerbee)\n"
                msg += "  Status: ✅ Detected\n\n"
            else:
                msg += "<b>🐝 Zigbee:</b> ⚪ Not connected\n\n"
        except Exception as e:
            msg += f"<b>🐝 Zigbee:</b> ❌ {e}\n\n"

    # Z-Wave
    if not protocol_filter or protocol_filter == 'zwave':
        try:
            zwave = ZWaveHandler(DB_PATH)
            status = zwave.check_available()
            if status['available']:
                msg += f"<b>🌊 Z-Wave:</b>\n"
                msg += f"  Device: {status['device_name']}\n"
                msg += f"  Port: <code>{status['device']}</code>\n"
                msg += "  Status: ✅ Detected\n\n"
            else:
                msg += "<b>🌊 Z-Wave:</b> ⚪ Not connected\n\n"
        except Exception as e:
            msg += f"<b>🌊 Z-Wave:</b> ❌ {e}\n\n"

    # GPS (bonus - detected earlier)
    if not protocol_filter or protocol_filter == 'gps':
        try:
            import subprocess
            result = subprocess.run(
                ["lsusb", "-d", "1546:01a7"],  # u-blox GPS
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                msg += "<b>🛰️ GPS:</b>\n"
                msg += "  Device: u-blox 7 GPS\n"
                msg += "  Port: <code>/dev/ttyACM1</code>\n"
                msg += "  Status: ✅ Detected\n\n"
            else:
                msg += "<b>🛰️ GPS:</b> ⚪ Not connected\n\n"
        except:
            pass

    msg += "<i>Use /hardware &lt;protocol&gt; for details</i>"
    send_telegram_message(msg)


def handle_settings_command(args: List[str]):
    """
    Handle /settings command - User preferences

    Usage:
        /settings                    → Show all settings
        /settings devices compact    → Set devices display to compact
        /settings devices full       → Set devices display to full
        /settings devices minimal    → Set devices display to minimal
    """
    if not args:
        # Show current settings
        display_mode = get_user_setting('devices_display_mode', 'compact')

        message = "<b>⚙️ NetPet Settings</b>\n\n"
        message += "<b>Display Modes:</b>\n"
        message += f"Devices: <code>{display_mode}</code>\n\n"
        message += "<b>Available Commands:</b>\n"
        message += "/settings devices compact\n"
        message += "/settings devices full\n"
        message += "/settings devices minimal\n"

        send_telegram_message(message)
        return

    # Parse command
    if len(args) >= 2 and args[0].lower() == 'devices':
        mode = args[1].lower()

        if mode not in ['compact', 'full', 'minimal']:
            send_telegram_message(
                "❌ Invalid display mode\n\n"
                "Valid modes: compact, full, minimal"
            )
            return

        # Save setting
        set_user_setting('devices_display_mode', mode)

        # Explain the mode
        explanations = {
            'compact': '📦 Compact mode:\n- Full details for online devices\n- Grouped virtual containers\n- Compact offline devices',
            'full': '📋 Full mode:\n- All devices with full details\n- No grouping or hiding',
            'minimal': '🎯 Minimal mode:\n- Only online devices\n- Hide virtual and offline\n- Clean and focused'
        }

        message = f"✅ Display mode set to <b>{mode}</b>\n\n"
        message += explanations[mode]
        message += "\n\n💡 Use /devices to see the new layout"

        send_telegram_message(message)
    else:
        send_telegram_message(
            "❌ Invalid command\n\n"
            "Usage:\n"
            "/settings devices compact\n"
            "/settings devices full\n"
            "/settings devices minimal"
        )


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
            "<code>/location gps [name]</code> - Save GPS to location\n"
            "<code>/location add &lt;name&gt;</code> - Create baseline\n"
            "<code>/location compare &lt;name&gt;</code> - Check current vs expected\n"
            "<code>/location list</code> - Show all locations\n\n"
            "<i>Locations help NetPet know what devices belong where</i>"
        )
        return

    subcommand = args[0].lower()
    subargs = args[1:]

    if subcommand == 'gps':
        handle_location_gps_command(subargs)
    elif subcommand == 'add':
        handle_location_add_command(subargs)
    elif subcommand == 'compare':
        handle_location_compare_command(subargs)
    elif subcommand == 'list':
        handle_location_list_command()
    else:
        send_telegram_message(
            f"❌ Unknown location command: {subcommand}\n\n"
            "Valid: <code>gps</code>, <code>add</code>, <code>compare</code>, <code>list</code>"
        )


def handle_location_gps_command(args: List[str]):
    """Save current GPS to a location"""
    try:
        from core.gps_module import get_gps_fix, has_gps
    except ImportError:
        send_telegram_message("❌ GPS module not available")
        return

    if not has_gps():
        send_telegram_message("❌ No GPS device detected\n\nPlug in a GPS dongle and try again")
        return

    location_name = args[0] if args else 'home'

    send_telegram_message(f"🛰️ Getting GPS fix for '{location_name}'...")

    fix = get_gps_fix(timeout=10)

    if not fix:
        send_telegram_message(
            "❌ No GPS fix\n\n"
            "GPS needs clear sky view. Try:\n"
            "• Move near a window\n"
            "• Wait 30-60 seconds for satellite lock\n"
            "• Check if GPS dongle LED is blinking"
        )
        return

    # Save to database
    try:
        conn = sqlite3.connect('/opt/netpet/db/grimoire.db')

        # Check if location exists
        existing = conn.execute(
            "SELECT id FROM locations WHERE name = ?", (location_name,)
        ).fetchone()

        if existing:
            conn.execute("""
                UPDATE locations
                SET latitude = ?, longitude = ?, gps_captured_at = datetime('now')
                WHERE name = ?
            """, (fix.latitude, fix.longitude, location_name))
            action = "Updated"
        else:
            conn.execute("""
                INSERT INTO locations (name, latitude, longitude, gps_captured_at, created_at)
                VALUES (?, ?, ?, datetime('now'), datetime('now'))
            """, (location_name, fix.latitude, fix.longitude))
            action = "Created"

        conn.commit()
        conn.close()

        msg = f"✅ {action} location '<b>{location_name}</b>'\n\n"
        msg += f"📍 <b>GPS Coordinates:</b>\n"
        msg += f"  • Lat: {fix.latitude:.6f}\n"
        msg += f"  • Lon: {fix.longitude:.6f}\n"
        if fix.altitude:
            msg += f"  • Alt: {fix.altitude}m\n"
        if fix.satellites:
            msg += f"  • Satellites: {fix.satellites}\n"
        msg += f"\n🗺️ <a href='{fix.google_maps_url}'>View on Google Maps</a>"

        send_telegram_message(msg)

    except Exception as e:
        send_telegram_message(f"❌ Error saving location: {e}")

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
    message += "/osint - OSINT tools\n\n"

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
    message += "/profile - User profiles\n"
    message += "/account - Account management\n"
    message += "/game - Gamification & XP\n"
    message += "/auth - Authentication (TOTP)\n"
    message += "/prefs - User preferences\n\n"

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
        -x    External fingerprinting (OS detection, services)
        -a    ADVANCED output (verbose + AI insights)

    Examples:
        /investigate e10d              → Basic recon
        /investigate e10d -d           → Deauth + recon
        /investigate e10d -x           → External fingerprinting
        /investigate e10d -dwb         → Full attack
        /investigate e10d -dwbpvx -a 120 → Everything, 120s duration
    """
    global investigation_in_progress, current_investigation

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
            "  <code>-x</code>  External fingerprinting (OS/services)\n"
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
        'quick': 'wpx',      # WiFi + port scan + fingerprinting (fast)
        'full': 'dwbpvx',    # Everything (removed 'a' since it's now advanced flag)
        'stealth': 'wpbx',   # No deauth (passive)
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
        elif not identifier:
            # First non-flag argument is the device identifier
            # Could be UID (4 hex chars) or MAC address
            # Don't treat 4-digit UIDs as duration!
            identifier = arg.upper()
            i += 1
        elif arg.isdigit() and len(arg) > 4:
            # Only treat as duration if it's more than 4 digits
            # This prevents UIDs like "7436" from being treated as duration
            duration = int(arg)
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
        if 'x' in flags:
            flag_actions.append("External fingerprinting")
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

    # Check if investigation is already in progress
    queue_status = get_queue_status()
    if queue_status['in_progress']:
        # Add to queue
        position = queue_investigation(identifier, flags, duration, advanced_mode)
        send_telegram_message(
            f"⏳ <b>Investigation Queued</b>\n\n"
            f"Target: <code>{identifier}</code>\n"
            f"Position in queue: #{position}\n"
            f"Current investigation: <code>{queue_status['current']}</code>\n\n"
            f"<i>You'll be notified when your investigation starts</i>"
        )
        return

    # Mark investigation as in progress
    with investigation_lock:
        investigation_in_progress = True
        current_investigation = identifier

    send_telegram_message(status_msg)

    # Execute investigation with timeout
    import signal

    def timeout_handler(signum, frame):
        raise TimeoutError("Investigation timed out")

    try:
        suite = InvestigationSuite()

        # Set timeout based on flags:
        # - External fingerprinting (-x): needs 180s for nmap
        # - Vulnerability scan (-v): needs 600s (10 min)
        # - Port scan (-p): needs 120s
        # - Basic/WiFi/BLE: 90s
        if 'v' in flags:
            timeout_seconds = 600  # 10 minutes for vuln scan
        elif 'x' in flags:
            timeout_seconds = 180  # 3 minutes for external fingerprinting
        elif 'p' in flags:
            timeout_seconds = 120  # 2 minutes for port scan
        else:
            timeout_seconds = 90   # 90s for basic/WiFi/BLE

        # Advanced mode gets extra time
        if advanced_mode:
            timeout_seconds = max(timeout_seconds, 300)  # At least 5 minutes

        signal.signal(signal.SIGALRM, timeout_handler)
        signal.alarm(timeout_seconds)

        results = suite.investigate(identifier, flags, duration, advanced=advanced_mode)

        signal.alarm(0)  # Cancel timeout

        if not results['success']:
            send_telegram_message(f"❌ {results.get('error', 'Investigation failed')}")
            # Release lock and process queue
            with investigation_lock:
                investigation_in_progress = False
                current_investigation = None
            _process_investigation_queue()
            return
    except TimeoutError:
        signal.alarm(0)
        send_telegram_message(
            f"⏱️ <b>Investigation Timed Out</b>\n\n"
            f"The investigation took longer than {timeout_seconds}s.\n\n"
            f"💡 Try:\n"
            f"• <code>/investigate {identifier} -a</code> (longer timeout)\n"
            f"• Check if device is online\n"
            f"• Use specific flags instead of full scan"
        )
        # Release lock and process queue
        with investigation_lock:
            investigation_in_progress = False
            current_investigation = None
        _process_investigation_queue()
        return
    except Exception as e:
        signal.alarm(0)
        send_telegram_message(f"❌ Investigation failed: {str(e)}")
        print(f"ERROR in investigation: {e}")
        import traceback
        traceback.print_exc()
        # Release lock and process queue
        with investigation_lock:
            investigation_in_progress = False
            current_investigation = None
        _process_investigation_queue()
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

    message += f"  IP: {device['ip']}\n"

    # Show classification from investigation findings (NEW system)
    classification_data = results.get('classification')
    if classification_data:
        device_type = classification_data.get('device_type', 'unknown')
        ownership = classification_data.get('ownership')
        purpose = classification_data.get('purpose')
        confidence = classification_data.get('confidence', 0.0)

        # Build type string - filter out None/empty values
        type_parts = []
        if device_type and device_type != 'unknown':
            type_parts.append(device_type)
        if ownership:
            type_parts.append(ownership)
        if purpose:
            type_parts.append(purpose)

        if type_parts:
            type_str = '/'.join(type_parts)
            if confidence > 0:
                message += f"  Type: {type_str} ({int(confidence*100)}% confidence)\n"
            else:
                message += f"  Type: {type_str}\n"

    message += "\n"

    # Location Context (only show if we have GPS data)
    location = results.get('location')
    if location:
        message += "<b>📍 Location:</b>\n"
        if location.get('coords'):
            lat, lon = location['coords']
            message += f"  • Coords: {lat}, {lon}\n"
        if location.get('accuracy'):
            message += f"  • Accuracy: {location['accuracy']}\n"
        if location.get('google_maps'):
            message += f"  • <a href='{location['google_maps']}'>View on Map</a>\n"
        message += "\n"

    # Device Intelligence
    intel = recon.get('device_intel', {})
    if intel:
        message += "<b>📋 Device Profile:</b>\n"
        # Only show old classification if we don't have new classification data
        if not classification_data and intel.get('classification'):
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

    # DHCP Fingerprint (Phase II-B)
    try:
        from core.device_classifier import DeviceClassifier
        classifier = DeviceClassifier()
        dhcp_data = classifier._get_dhcp_fingerprint(device.get('mac'))

        if dhcp_data:
            message += "<b>🔐 DHCP Fingerprint:</b>\n"
            if dhcp_data.get('os_description'):
                conf = dhcp_data.get('confidence', 0.0)
                message += f"  • OS: {dhcp_data['os_description']} ({int(conf*100)}%)\n"
            if dhcp_data.get('fingerprint'):
                fp = dhcp_data['fingerprint']
                # Show abbreviated fingerprint
                if len(fp) > 40:
                    fp = fp[:40] + "..."
                message += f"  • Signature: {fp}\n"
            if dhcp_data.get('vendor_id'):
                message += f"  • Vendor ID: {dhcp_data['vendor_id']}\n"
            message += "\n"
    except Exception as e:
        # Silently skip DHCP fingerprint if it fails
        pass

    # Multi-Candidate Classification (show ALL possibilities)
    try:
        from core.device_classifier import DeviceClassifier
        classifier = DeviceClassifier()
        candidates = classifier.classify_multi(
            mac=device['mac'],
            vendor=device.get('vendor'),
            hostname=device.get('hostname'),
            ip=device.get('ip')
        )

        if candidates and len(candidates) > 1:
            message += "<b>🤔 Classification Candidates:</b>\n"
            for i, candidate in enumerate(candidates[:5], 1):  # Top 5
                conf_pct = int(candidate['confidence'] * 100)

                # Create visual confidence bar using block elements
                # Use 10 blocks, filled based on confidence
                filled = int(candidate['confidence'] * 10)
                bar = "▰" * filled + "▱" * (10 - filled)

                # Filter out None values from signals
                signals = ", ".join([s for s in candidate.get('signals', []) if s])

                if i == 1:
                    message += f"  <b>1. {candidate['type']}</b> ({conf_pct}%)\n"
                    message += f"     {bar}\n"
                else:
                    message += f"  {i}. {candidate['type']} ({conf_pct}%)\n"
                    message += f"     {bar}\n"

                if advanced_mode and signals:
                    message += f"     <i>Signals: {signals}</i>\n"

            message += "\n"
    except Exception as e:
        print(f"⚠️  Multi-candidate classification failed: {e}")
        import traceback
        traceback.print_exc()

    # WiFi Details (Enhanced)
    wifi = recon.get('wifi')
    if wifi and 'error' not in wifi:
        message += "<b>📡 WiFi:</b>\n"
        message += f"  • IP: {wifi.get('ip', 'N/A')}\n"

        # Show vendor from device data (not wifi data)
        if device.get('vendor') and device['vendor'] != 'Unknown':
            message += f"  • Vendor: {device['vendor']}\n"
        elif wifi.get('vendor'):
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

    # External Fingerprinting Results
    if results.get('analysis', {}).get('external_fingerprint'):
        ext_fp = results['analysis']['external_fingerprint']

        if ext_fp.get('status') == 'complete':
            message += "<b>🔬 External Fingerprinting:</b>\n"

            # OS Detection
            if ext_fp.get('os_detection'):
                message += f"  • OS: {ext_fp['os_detection']}\n"

            # Services
            services = ext_fp.get('services', [])
            if services:
                message += f"  • Services: {len(services)}\n"
                for svc in services[:5]:  # Top 5
                    port = svc.get('port', '?')
                    name = svc.get('service', 'unknown')  # FIXED: was 'name', should be 'service'
                    version = svc.get('version', '')
                    if version:
                        message += f"    - {port}/{name} ({version})\n"
                    else:
                        message += f"    - {port}/{name}\n"
                if len(services) > 5:
                    message += f"    ... and {len(services) - 5} more\n"

            # Classification
            if ext_fp.get('classification'):
                conf = ext_fp.get('confidence', 0.0)
                message += f"  • Classification: {ext_fp['classification']} ({int(conf*100)}%)\n"

            message += "\n"
        elif ext_fp.get('error'):
            message += f"<b>🔬 External Fingerprinting:</b>\n  ❌ {ext_fp['error']}\n\n"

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

    # Behavioral Patterns (from sightings analysis)
    if results.get('behavior'):
        behavior = results['behavior']
        message += "<b>🕐 Behavior Patterns:</b>\n"
        message += f"  • Sightings (30d): {behavior.get('sightings_30d', 0):,}\n"
        message += f"  • Days active: {behavior.get('days_active', 0)}\n"
        message += f"  • Avg/day: {behavior.get('avg_per_day', 0)}\n"

        # Peak hours
        peak_hours = behavior.get('peak_hours', [])
        if peak_hours:
            hours = [f"{h['hour']}:00" for h in peak_hours[:3]]
            message += f"  • Peak hours: {', '.join(hours)}\n"

        # Summary
        if behavior.get('summary'):
            message += f"  • {behavior['summary']}\n"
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

        vendor = device.get('vendor', '').lower() if device.get('vendor') else ''
        # Use actual classification from investigation results, not device dict
        classification = classification_data.get('device_type', 'unknown') if classification_data else 'unknown'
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

    # Mark investigation as complete and process queue
    with investigation_lock:
        investigation_in_progress = False
        current_investigation = None

    # Process next queued investigation
    _process_investigation_queue()

def handle_wifi_command(args: List[str]):
    """Handle /wifi <subcommand> [args]"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ WiFi features not available")
        return

    if not args:
        send_telegram_message(
            "📡 <b>WiFi Commands</b>\n\n"
            "<b>Scanning:</b>\n"
            "/wifi scan - Scan WiFi clients\n"
            "/wifi list - List networks (APs)\n"
            "/wifi target &lt;mac&gt; - Scan specific device\n\n"
            "<b>Attacks:</b>\n"
            "/wifi monitor [on|off] - Monitor mode\n"
            "/wifi handshake [-d] &lt;ssid&gt; - Capture handshake\n"
            "/wifi pmkid &lt;ssid|bssid&gt; - PMKID attack\n"
            "/wifi crack &lt;file&gt; - Crack capture\n"
            "/wifi deauth &lt;bssid&gt; [client] - Deauth\n\n"
            "<b>Options:</b>\n"
            "  -d = deauth clients during capture\n\n"
            "<i>⚠️ Use on your own networks only!</i>"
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

    elif subcommand == 'list' or subcommand == 'detailed':
        send_telegram_message("📡 Scanning WiFi networks...")
        networks = wifi.scan_detailed()

        if not networks:
            send_telegram_message("No WiFi networks found")
            return

        # Save networks to database for handshake/pmkid lookup
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            for net in networks:
                ssid = net.get('ssid', '')
                # Clean BSSID - remove anything after MAC address
                raw_bssid = net.get('bssid', '')
                bssid = raw_bssid.split('(')[0].strip() if raw_bssid else ''
                # Validate MAC format
                if bssid and ':' in bssid and len(bssid.replace(':', '')) == 12:
                    channel = net.get('channel', 0)
                    signal = net.get('signal_strength', 0)
                    encryption = net.get('encryption', 'Unknown')
                    # Schema uses mac for BSSID, signal_strength for signal
                    cursor.execute("""
                        INSERT OR REPLACE INTO wifi_scans (ssid, mac, channel, signal_strength, encryption, seen_at)
                        VALUES (?, ?, ?, ?, ?, datetime('now'))
                    """, (ssid, bssid.upper(), channel, signal, encryption))
            conn.commit()
            conn.close()
        except Exception as e:
            log_msg(f"Failed to save wifi scan: {e}", "WARN")

        message = f"📡 Found {len(networks)} WiFi networks:\n\n"
        for net in networks[:10]:
            ssid = net.get('ssid', '') or 'Hidden'
            raw_bssid = net.get('bssid', 'Unknown')
            # Clean BSSID for display
            bssid = raw_bssid.split('(')[0].strip() if raw_bssid else 'Unknown'
            signal = net.get('signal_strength', 'N/A')
            encryption = net.get('encryption', 'Unknown')
            channel = net.get('channel', '')
            ch_str = f" (Ch {channel})" if channel else ""
            message += f"• <b>{ssid}</b>{ch_str}\n  <code>{bssid}</code>\n  Signal: {signal} dBm | {encryption}\n\n"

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

    elif subcommand == 'monitor':
        action = args[1].lower() if len(args) > 1 else 'on'

        try:
            from core.wifi_attacker import WiFiAttacker
            attacker = WiFiAttacker()

            if action == 'off' or action == 'disable':
                result = attacker.disable_monitor_mode()
                if result['success']:
                    send_telegram_message(f"✅ {result['message']}")
                else:
                    send_telegram_message(f"❌ Failed: {result['error']}")
            else:
                result = attacker.enable_monitor_mode()
                if result['success']:
                    send_telegram_message(
                        f"✅ <b>Monitor Mode Enabled</b>\n\n"
                        f"<b>Interface:</b> <code>{result['interface']}</code>\n\n"
                        f"💡 Disable with: <code>/wifi monitor off</code>"
                    )
                else:
                    send_telegram_message(f"❌ Failed: {result['error']}")
        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")

    elif subcommand == 'pmkid':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /wifi pmkid &lt;ssid|bssid&gt; [duration]")
            return

        target = args[1]
        duration = int(args[2]) if len(args) > 2 else 120

        # Check if target is BSSID (MAC format) or SSID name
        is_mac = ':' in target and len(target.replace(':', '')) == 12

        if is_mac:
            bssid = target.upper()
            ssid = None
        else:
            # Lookup BSSID from SSID in wifi_scans (case-insensitive)
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT mac, channel, ssid FROM wifi_scans
                WHERE LOWER(ssid) = LOWER(?) ORDER BY seen_at DESC LIMIT 1
            """, (target,))
            row = cursor.fetchone()
            conn.close()

            if not row:
                send_telegram_message(f"❌ Network '{target}' not found.\n\nRun <code>/wifi list</code> first to scan networks.")
                return
            bssid, channel, ssid = row[0], row[1], row[2]  # Use actual SSID from DB

        try:
            display_target = f"{ssid} ({bssid})" if ssid else bssid
            send_telegram_message(
                f"📡 <b>PMKID Attack</b>\n\n"
                f"<b>Target:</b> <code>{display_target}</code>\n"
                f"<b>Duration:</b> {duration}s\n\n"
                f"<i>⚠️ Clientless attack - no deauth needed!</i>\n"
                f"<i>Capturing PMKID...</i>"
            )

            from core.wifi_attacker import WiFiAttacker
            attacker = WiFiAttacker()
            result = attacker.capture_pmkid(bssid, duration)

            if result['success'] and result.get('pmkid_captured'):
                message = f"✅ <b>PMKID Captured!</b>\n\n"
                message += f"<b>Target:</b> <code>{display_target}</code>\n"
                message += f"<b>Hash File:</b> <code>{os.path.basename(result['hash_file'])}</code>\n\n"
                message += f"💡 Crack with hashcat:\n"
                message += f"<code>hashcat -m 22000 {os.path.basename(result['hash_file'])} wordlist.txt</code>\n\n"
                message += f"Or use: <code>/wifi crack {os.path.basename(result['hash_file'])}</code>"
                send_telegram_message(message)
            elif result['success']:
                send_telegram_message(f"❌ No PMKID captured: {result.get('error', 'AP may not be vulnerable')}")
            else:
                send_telegram_message(f"❌ Attack failed: {result.get('error', 'Unknown error')}")

        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")

    elif subcommand == 'handshake':
        # Parse args: /wifi handshake [-d] <ssid|bssid> [duration]
        # -d = deauth clients to force handshake
        use_deauth = '-d' in args
        filtered_args = [a for a in args if a != '-d']

        if len(filtered_args) < 2:
            send_telegram_message(
                "❌ Usage: /wifi handshake [-d] &lt;ssid&gt; [duration]\n\n"
                "Options:\n"
                "  -d  Deauth clients to force handshake\n\n"
                "Example:\n"
                "  <code>/wifi handshake skynet</code>\n"
                "  <code>/wifi handshake -d skynet 120</code>"
            )
            return

        target = filtered_args[1]
        duration = int(filtered_args[2]) if len(filtered_args) > 2 else 60

        # Check if target is BSSID (MAC) or SSID name
        is_mac = ':' in target and len(target.replace(':', '')) == 12

        try:
            if is_mac:
                bssid = target.upper()
                # Try to get SSID and channel from DB
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT ssid, channel FROM wifi_scans
                    WHERE mac = ? ORDER BY seen_at DESC LIMIT 1
                """, (bssid,))
                row = cursor.fetchone()
                conn.close()
                ssid = row[0] if row else 'Unknown'
                channel = row[1] if row else 1
            else:
                ssid = target
                # Lookup BSSID and channel from SSID (case-insensitive)
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT mac, channel, ssid FROM wifi_scans
                    WHERE LOWER(ssid) = LOWER(?)
                    ORDER BY seen_at DESC LIMIT 1
                """, (ssid,))
                row = cursor.fetchone()
                conn.close()

                if not row:
                    send_telegram_message(f"❌ Network '{ssid}' not found.\n\nRun <code>/wifi list</code> first to scan networks.")
                    return

                bssid, channel, ssid = row  # Use actual SSID from DB

            deauth_msg = "\n⚡ <b>Deauth enabled</b> - forcing clients to reconnect" if use_deauth else ""
            send_telegram_message(
                f"📡 <b>Capturing handshake</b>\n\n"
                f"<b>SSID:</b> {ssid}\n"
                f"<b>BSSID:</b> <code>{bssid}</code>\n"
                f"<b>Channel:</b> {channel}\n"
                f"<b>Duration:</b> {duration}s{deauth_msg}\n\n"
                f"<i>This may take a while...</i>"
            )

            from core.wifi_attacker import WiFiAttacker
            attacker = WiFiAttacker()

            # If deauth enabled, start deauth in background thread
            if use_deauth:
                import threading
                def deauth_loop():
                    for _ in range(duration // 10):  # Deauth every 10 seconds
                        try:
                            attacker.deauth_attack(bssid, count=5)
                            import time
                            time.sleep(10)
                        except:
                            pass
                deauth_thread = threading.Thread(target=deauth_loop, daemon=True)
                deauth_thread.start()

            result = attacker.capture_handshake(ssid, bssid, str(channel), duration)

            if result['success'] and result.get('handshake_captured'):
                message = f"✅ <b>Handshake Captured!</b>\n\n"
                message += f"<b>SSID:</b> {ssid}\n"
                message += f"<b>File:</b> <code>{result['capture_file']}</code>\n\n"
                message += f"💡 Crack it with:\n<code>/wifi crack {os.path.basename(result['capture_file'])}</code>"
                send_telegram_message(message)
            else:
                error_msg = result.get('error', 'No handshake detected')
                hint = "\n\n💡 Try with <code>-d</code> flag to deauth clients" if not use_deauth else ""
                send_telegram_message(f"❌ Failed to capture handshake: {error_msg}{hint}")

        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")

    elif subcommand == 'crack':
        if len(args) < 2:
            send_telegram_message(
                "❌ Usage: /wifi crack &lt;id|file&gt; [wordlist]\n\n"
                "Examples:\n"
                "  <code>/wifi crack 1</code> - Crack capture #1\n"
                "  <code>/wifi crack skynet</code> - Crack by SSID\n"
                "  <code>/wifi crack handshake_skynet.cap</code> - Full filename"
            )
            return

        target = args[1]
        wordlist = args[2] if len(args) > 2 else "/opt/netpet/data/wordlists/probable-v2-wpa-top4800.txt"

        # Find capture file - support ID, SSID match, or filename
        capture_dir = "/opt/netpet/data/captures"
        capture_file = None

        try:
            captures = sorted([f for f in os.listdir(capture_dir) if f.endswith(('.cap', '.pcapng'))])

            # Try as numeric ID first (1-indexed for user friendliness)
            if target.isdigit():
                idx = int(target) - 1
                if 0 <= idx < len(captures):
                    capture_file = f"{capture_dir}/{captures[idx]}"

            # Try as SSID match (case-insensitive)
            if not capture_file:
                for cap in captures:
                    if target.lower() in cap.lower():
                        capture_file = f"{capture_dir}/{cap}"
                        break

            # Try as exact/partial filename
            if not capture_file:
                if target.startswith('/'):
                    capture_file = target
                else:
                    capture_file = f"{capture_dir}/{target}"
                    if not os.path.exists(capture_file):
                        # Try with extension
                        for ext in ['.cap', '.pcapng']:
                            if os.path.exists(f"{capture_dir}/{target}{ext}"):
                                capture_file = f"{capture_dir}/{target}{ext}"
                                break

            if not capture_file or not os.path.exists(capture_file):
                # List available captures
                if captures:
                    msg = "❌ Capture not found.\n\n<b>Available captures:</b>\n"
                    for i, cap in enumerate(captures[-5:], 1):  # Show last 5
                        msg += f"  {i}. <code>{cap}</code>\n"
                    send_telegram_message(msg)
                else:
                    send_telegram_message("❌ No capture files found. Run /wifi handshake first.")
                return

        except Exception as e:
            send_telegram_message(f"❌ Error finding capture: {e}")
            return

        try:
            send_telegram_message(
                f"🔓 Cracking handshake...\n"
                f"<b>File:</b> <code>{os.path.basename(capture_file)}</code>\n"
                f"<b>Wordlist:</b> {os.path.basename(wordlist)}\n\n"
                f"<i>⚠️ This may take a while...</i>"
            )

            from core.wifi_attacker import WiFiAttacker
            attacker = WiFiAttacker()
            result = attacker.crack_handshake(capture_file, wordlist)

            if result['success'] and result.get('password'):
                message = f"🎉 <b>PASSWORD FOUND!</b>\n\n"
                message += f"<b>Password:</b> <code>{result['password']}</code>\n"
                message += f"<b>Duration:</b> {result['duration']}\n"
                send_telegram_message(message)
            else:
                send_telegram_message(f"❌ Cracking failed: {result.get('error', 'Password not in wordlist')}")

        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")

    elif subcommand == 'captures':
        # List all capture files with IDs
        capture_dir = "/opt/netpet/data/captures"
        try:
            captures = sorted([f for f in os.listdir(capture_dir) if f.endswith(('.cap', '.pcapng'))])
            if not captures:
                send_telegram_message("📂 No capture files found.\n\nRun <code>/wifi handshake</code> or <code>/wifi pmkid</code> first.")
                return

            msg = f"📂 <b>Capture Files</b> ({len(captures)})\n\n"
            for i, cap in enumerate(captures, 1):
                # Extract SSID from filename
                parts = cap.replace('handshake_', '').replace('pmkid_', '').split('_')
                ssid = parts[0] if parts else 'unknown'
                size = os.path.getsize(f"{capture_dir}/{cap}")
                msg += f"<b>{i}.</b> {ssid}\n   <code>{cap}</code>\n   {size} bytes\n\n"

            msg += "💡 <code>/wifi crack 1</code> to crack by ID"
            send_telegram_message(msg)
        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")

    elif subcommand == 'clients':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /wifi clients &lt;bssid&gt; [duration]")
            return

        bssid = args[1]
        duration = int(args[2]) if len(args) > 2 else 30

        try:
            send_telegram_message(f"📡 Scanning clients for <code>{bssid}</code>...\n<i>Duration: {duration}s</i>")

            from core.wifi_attacker import WiFiAttacker
            attacker = WiFiAttacker()
            result = attacker.list_clients(bssid, duration)

            if not result['success']:
                send_telegram_message(f"❌ Scan failed: {result.get('error', 'Unknown error')}")
                return

            clients = result['clients']

            if clients:
                message = f"📱 <b>Clients Connected: {len(clients)}</b>\n\n"
                message += f"<b>AP:</b> <code>{bssid}</code>\n\n"

                for client in clients:
                    message += f"• <code>{client['mac']}</code>\n"
                    message += f"  Power: {client['power']}\n\n"

                message += f"💡 Deauth a client:\n<code>/wifi deauth {bssid} &lt;client_mac&gt;</code>"
            else:
                message = f"❌ No clients found for <code>{bssid}</code>"

            send_telegram_message(message)

        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")

    elif subcommand == 'deauth':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /wifi deauth &lt;bssid&gt; [client_mac] [count]")
            return

        bssid = args[1]
        client_mac = args[2] if len(args) > 2 and ':' in args[2] else None
        count = int(args[3]) if len(args) > 3 else (int(args[2]) if len(args) > 2 and ':' not in args[2] else 10)

        try:
            target = f"client {client_mac}" if client_mac else "all clients (broadcast)"

            send_telegram_message(
                f"⚠️ <b>Deauth Attack</b>\n\n"
                f"<b>Target AP:</b> <code>{bssid}</code>\n"
                f"<b>Target:</b> {target}\n"
                f"<b>Packets:</b> {count}\n\n"
                f"<i>Sending deauth packets...</i>"
            )

            from core.wifi_attacker import WiFiAttacker
            attacker = WiFiAttacker()
            result = attacker.deauth_attack(bssid, client_mac, count)

            if result['success']:
                message = f"✅ <b>Deauth Attack Complete</b>\n\n"
                message += f"<b>AP:</b> <code>{bssid}</code>\n"
                message += f"<b>Target:</b> {result['client']}\n"
                message += f"<b>Packets Sent:</b> {result['packets_sent']}\n"
                send_telegram_message(message)
            else:
                send_telegram_message(f"❌ Attack failed: {result.get('error', 'Unknown error')}")

        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")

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
            "📱 <b>BLE Commands</b>\n\n"
            "<b>View:</b>\n"
            "/ble list - Show known BLE devices from DB\n"
            "/ble sightings [limit] - Recent BLE sightings\n\n"
            "<b>Scanning:</b>\n"
            "/ble scan [duration] - Scan BLE devices\n"
            "/ble detailed [duration] - Detailed scan (RSSI, services)\n"
            "/ble sniff &lt;uid|mac&gt; [duration] - Capture BLE traffic\n\n"
            "<b>Interaction:</b>\n"
            "/ble info &lt;uid|mac&gt; - Get services + characteristics\n"
            "/ble read &lt;uid|mac&gt; &lt;uuid&gt; - Read characteristic\n"
            "/ble write &lt;uid|mac&gt; &lt;uuid&gt; &lt;hex&gt; - Write characteristic"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'list':
        # Show known BLE devices from database (devices with protocol='ble' or BLE-capable)
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row

            # Get devices that are BLE or have been seen via BLE
            cursor = conn.execute("""
                SELECT d.uid, d.mac, d.vendor, d.last_seen, d.signal_strength,
                       dd.custom_name, dd.model, dr.friendly_name, dr.emoji,
                       dc.device_type, dc.ownership
                FROM devices d
                LEFT JOIN device_details dd ON d.id = dd.device_id
                LEFT JOIN device_relationships dr ON d.id = dr.device_id
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                WHERE d.protocol = 'ble'
                   OR d.mac IN (SELECT DISTINCT mac FROM ble_sightings)
                ORDER BY d.last_seen DESC
                LIMIT 20
            """)

            devices = cursor.fetchall()
            conn.close()

            if not devices:
                send_telegram_message("📱 No BLE devices in database.\n\n<code>/ble scan</code> to discover devices")
                return

            message = f"📱 <b>Known BLE Devices</b> ({len(devices)})\n\n"
            for dev in devices:
                uid = dev['uid'].upper() if dev['uid'] else dev['mac'][-4:].replace(':', '').upper()
                emoji = dev['emoji'] or '📱'
                name = dev['friendly_name'] or dev['custom_name'] or dev['model'] or dev['vendor'] or 'Unknown'
                rssi = dev['signal_strength']

                # Signal indicator
                if rssi:
                    if rssi >= -50:
                        sig = "🟢"
                    elif rssi >= -70:
                        sig = "🟡"
                    else:
                        sig = "🔴"
                    sig_str = f" {sig} {rssi}dBm"
                else:
                    sig_str = ""

                message += f"{emoji} {name} [<code>{uid}</code>]{sig_str}\n"

            message += "\n<code>/ble info &lt;uid&gt;</code> for details"
            send_telegram_message(message)

        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")

    elif subcommand == 'sightings':
        # Show recent BLE sightings (from ble_sightings table)
        limit = int(args[1]) if len(args) > 1 else 15

        try:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row

            cursor = conn.execute("""
                SELECT mac, name, rssi, seen_at
                FROM ble_sightings
                ORDER BY seen_at DESC
                LIMIT ?
            """, (limit,))

            sightings = cursor.fetchall()
            conn.close()

            if not sightings:
                send_telegram_message("📱 No BLE sightings yet.\n\n<code>/ble scan</code> to discover devices")
                return

            message = f"📱 <b>Recent BLE Sightings</b> ({len(sightings)})\n\n"
            for sight in sightings:
                uid = sight['mac'][-4:].replace(':', '').upper()
                name = sight['name'] or 'Unknown'
                rssi = sight['rssi']
                time_str = sight['seen_at'][-8:-3] if sight['seen_at'] else ''  # HH:MM

                # Signal indicator
                if rssi:
                    if rssi >= -50:
                        sig = "🟢"
                    elif rssi >= -70:
                        sig = "🟡"
                    else:
                        sig = "🔴"
                    sig_str = f" {sig} {rssi}"
                else:
                    sig_str = ""

                message += f"{name} [<code>{uid}</code>]{sig_str} {time_str}\n"

            message += "\n<i>These are ephemeral sightings, not tracked devices</i>"
            send_telegram_message(message)

        except Exception as e:
            if "no such table" in str(e):
                send_telegram_message("📱 No BLE sightings yet.\n\n<code>/ble scan</code> to discover devices")
            else:
                send_telegram_message(f"❌ Error: {e}")

    elif subcommand == 'scan':
        duration = int(args[1]) if len(args) > 1 else 10
        send_telegram_message(f"📱 Scanning BLE devices for {duration}s...")

        devices = ble.scan(duration)

        if not devices:
            send_telegram_message("No BLE devices found")
            return

        # Sort by signal strength (strongest first)
        devices_sorted = sorted(devices, key=lambda d: d.get('rssi') or -999, reverse=True)

        message = f"📱 <b>BLE Devices</b> ({len(devices)})\n\n"
        for dev in devices_sorted[:20]:
            uid = dev.get('uid', dev['mac'][-4:].replace(':', '')).upper()
            name = dev.get('name', 'Unknown')
            rssi = dev.get('rssi')

            # Signal indicator
            if rssi:
                if rssi >= -50:
                    sig = "🟢"
                elif rssi >= -70:
                    sig = "🟡"
                elif rssi >= -80:
                    sig = "🟠"
                else:
                    sig = "🔴"
                sig_str = f" {sig} {rssi}dBm"
            else:
                sig_str = ""

            # Format: Name [UID] signal
            message += f"{name} [<code>{uid}</code>]{sig_str}\n"

        if len(devices) > 20:
            message += f"\n<i>... and {len(devices) - 20} more</i>"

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
            send_telegram_message("❌ Usage: /ble sniff &lt;uid|mac&gt; [duration]")
            return

        identifier = args[1]
        duration = int(args[2]) if len(args) > 2 else 60

        # Resolve UID to MAC
        device = resolve_device(identifier)
        if device:
            mac = device['mac'].upper()
        else:
            mac = identifier.upper()  # Assume it's a MAC address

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

    elif subcommand == 'info':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /ble info &lt;uid|mac&gt;")
            return

        identifier = args[1]
        device = resolve_device(identifier)

        if not device:
            send_telegram_message(f"❌ Device {identifier} not found")
            return

        mac = device['mac']
        send_telegram_message(f"📱 Connecting to {mac}...")

        result = ble.get_device_info(mac)

        if not result.get('success'):
            send_telegram_message(f"❌ {result.get('error', 'Connection failed')}")
            return

        services = result.get('services', [])
        message = f"📱 <b>BLE Device Info</b>\n\n"
        message += f"<b>MAC:</b> <code>{mac}</code>\n"
        message += f"<b>Services:</b> {len(services)}\n\n"

        for service in services[:5]:  # Show first 5 services
            uuid = service['uuid']
            desc = service.get('description', 'Unknown')
            chars = service.get('characteristics', [])

            message += f"<b>Service:</b> {desc}\n"
            message += f"<code>{uuid}</code>\n"
            message += f"• Characteristics: {len(chars)}\n"

            for char in chars[:3]:  # Show first 3 characteristics
                char_uuid = char['uuid']
                char_desc = char.get('description', 'Unknown')
                props = []
                if char.get('readable'):
                    props.append('R')
                if char.get('writable'):
                    props.append('W')
                if char.get('notifiable'):
                    props.append('N')

                message += f"  • {char_desc} [{'/'.join(props)}]\n"
                message += f"    <code>{char_uuid}</code>\n"

            message += "\n"

        if len(services) > 5:
            message += f"... and {len(services) - 5} more services\n"

        send_telegram_message(message)

    elif subcommand == 'read':
        if len(args) < 3:
            send_telegram_message("❌ Usage: /ble read &lt;uid|mac&gt; &lt;uuid&gt;")
            return

        identifier = args[1]
        uuid = args[2]

        device = resolve_device(identifier)
        if not device:
            send_telegram_message(f"❌ Device {identifier} not found")
            return

        mac = device['mac']
        send_telegram_message(f"📱 Reading characteristic from {mac}...")

        result = ble.read_characteristic(mac, uuid)

        if not result.get('success'):
            send_telegram_message(f"❌ {result.get('error', 'Read failed')}")
            return

        message = f"📱 <b>BLE Read</b>\n\n"
        message += f"<b>MAC:</b> <code>{mac}</code>\n"
        message += f"<b>UUID:</b> <code>{uuid}</code>\n\n"
        message += f"<b>Value (hex):</b> <code>{result['value_hex']}</code>\n"
        message += f"<b>Value (str):</b> {result['value_str']}\n"
        message += f"<b>Bytes:</b> {len(result['value'])}\n"

        send_telegram_message(message)

    elif subcommand == 'write':
        if len(args) < 4:
            send_telegram_message(
                "❌ Usage: /ble write &lt;uid|mac&gt; &lt;uuid&gt; &lt;hex_data&gt;\n\n"
                "Example: /ble write a920 0000180f-0000-1000-8000-00805f9b34fb 01"
            )
            return

        identifier = args[1]
        uuid = args[2]
        hex_data = args[3]

        device = resolve_device(identifier)
        if not device:
            send_telegram_message(f"❌ Device {identifier} not found")
            return

        mac = device['mac']

        # Convert hex string to bytes
        try:
            data = bytes.fromhex(hex_data)
        except ValueError:
            send_telegram_message("❌ Invalid hex data. Use format: 01 or 0102 or 010203")
            return

        send_telegram_message(f"📱 Writing to {mac}...")

        result = ble.write_characteristic(mac, uuid, data)

        if not result.get('success'):
            send_telegram_message(f"❌ {result.get('error', 'Write failed')}")
            return

        message = f"✅ <b>BLE Write Success</b>\n\n"
        message += f"<b>MAC:</b> <code>{mac}</code>\n"
        message += f"<b>UUID:</b> <code>{uuid}</code>\n"
        message += f"<b>Bytes written:</b> {result['bytes_written']}\n"

        send_telegram_message(message)

    else:
        send_telegram_message(f"❌ Unknown BLE subcommand: {subcommand}")


def handle_zigbee_command(args: List[str]):
    """Handle /zigbee commands"""
    try:
        from core.protocol_handlers import ZigbeeHandler
        zigbee = ZigbeeHandler(DB_PATH)
    except ImportError as e:
        send_telegram_message(f"❌ Zigbee handler not available: {e}")
        return

    if not args:
        send_telegram_message(
            "🐝 <b>Zigbee Commands</b>\n\n"
            "/zigbee status - Check hardware\n"
            "/zigbee scan [duration] [channel] - Scan devices\n"
            "/zigbee sniff [duration] [channel] - Capture traffic\n"
            "/zigbee channels - List channels (11-26)\n\n"
            "<i>💡 Requires KillerBee: pip install killerbee</i>"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'status':
        status = zigbee.check_available()
        if status['available']:
            tools_list = [f"{'✅' if v else '❌'} {k}" for k, v in status['tools'].items()]
            msg = (
                f"🐝 <b>Zigbee Hardware</b>\n\n"
                f"<b>Device:</b> {status['device_name']}\n"
                f"<b>USB:</b> <code>{status['device']}</code>\n\n"
                f"<b>Tools:</b>\n" + "\n".join(tools_list)
            )
            if not status['tools_installed']:
                msg += "\n\n⚠️ Install KillerBee:\n<code>pip install killerbee</code>"
        else:
            msg = "🐝 Zigbee dongle not detected\n\nPlug in CC2531 USB dongle"
        send_telegram_message(msg)

    elif subcommand == 'scan':
        status = zigbee.check_available()
        if not status['available']:
            send_telegram_message("❌ Zigbee hardware not detected")
            return
        if not status['tools_installed']:
            send_telegram_message("❌ KillerBee not installed\n\n<code>pip install killerbee</code>")
            return

        # Smart arg parsing: /zigbee scan [duration] [channel] OR /zigbee scan [channel] (if single small number)
        # Channel range is 11-26, so if single arg and 11-26, treat as channel with default duration
        if len(args) == 2:
            val = int(args[1])
            if 11 <= val <= 26:
                # Single arg 11-26 = channel with default duration
                duration = 10
                channel = val
            else:
                # Single arg outside channel range = duration with no channel
                duration = val
                channel = None
        elif len(args) >= 3:
            duration = int(args[1])
            channel = int(args[2])
        else:
            duration = 10
            channel = None

        ch_msg = f" on channel {channel}" if channel else " (all channels)"
        send_telegram_message(f"🐝 Scanning Zigbee devices for {duration}s{ch_msg}...")

        devices = zigbee.scan(duration=duration, channel=channel)

        if not devices or (len(devices) == 1 and 'error' in devices[0]):
            error = devices[0].get('error', 'No devices found') if devices else 'No devices found'
            send_telegram_message(f"🐝 {error}")
            return

        msg = f"🐝 Found {len(devices)} Zigbee devices:\n\n"
        for dev in devices[:15]:
            addr = dev.get('address', 'Unknown')
            pan = dev.get('pan_id', '?')
            ch = dev.get('channel', '?')
            msg += f"• <code>{addr}</code> PAN:{pan} CH:{ch}\n"
        send_telegram_message(msg)

    elif subcommand == 'sniff':
        status = zigbee.check_available()
        if not status['tools_installed']:
            send_telegram_message("❌ KillerBee not installed")
            return

        duration = int(args[1]) if len(args) > 1 else 30
        channel = int(args[2]) if len(args) > 2 else 15

        send_telegram_message(f"🐝 Capturing Zigbee on channel {channel} for {duration}s...")
        result = zigbee.sniff(duration=duration, channel=channel)

        if result.get('success'):
            msg = (
                f"🐝 <b>Zigbee Capture Complete</b>\n\n"
                f"<b>Channel:</b> {channel}\n"
                f"<b>Duration:</b> {duration}s\n"
                f"<b>Packets:</b> {result.get('packets', 0)}\n"
                f"<b>File:</b> <code>{result.get('file', 'N/A')}</code>"
            )
        else:
            msg = f"❌ Capture failed: {result.get('error', 'Unknown error')}"
        send_telegram_message(msg)

    elif subcommand == 'channels':
        msg = "🐝 <b>Zigbee Channels (IEEE 802.15.4)</b>\n\n"
        msg += "Channels 11-26 (2.4 GHz band)\n\n"
        msg += "Common channels:\n"
        msg += "• 11, 15, 20, 25 - Zigbee default\n"
        msg += "• 15 - Most common home automation\n"
        msg += "• 25 - Philips Hue default\n\n"
        msg += "<i>Use /zigbee scan 10 15 to scan channel 15</i>"
        send_telegram_message(msg)

    else:
        send_telegram_message(f"❌ Unknown subcommand: {subcommand}")


def handle_zwave_command(args: List[str]):
    """Handle /zwave commands"""
    try:
        from core.protocol_handlers import ZWaveHandler
        zwave = ZWaveHandler(DB_PATH)
    except ImportError as e:
        send_telegram_message(f"❌ Z-Wave handler not available: {e}")
        return

    if not args:
        send_telegram_message(
            "🌊 <b>Z-Wave Commands</b>\n\n"
            "/zwave status - Check hardware\n"
            "/zwave scan - Scan for devices\n"
            "/zwave freq [region] - Show frequency\n\n"
            "<i>💡 Full control requires zwave-js</i>"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'status':
        status = zwave.check_available()
        if status['available']:
            msg = (
                f"🌊 <b>Z-Wave Hardware</b>\n\n"
                f"<b>Device:</b> {status['device_name']}\n"
                f"<b>Port:</b> <code>{status['device']}</code>\n"
                f"<b>Status:</b> ✅ Connected\n\n"
                f"<i>{status.get('note', '')}</i>"
            )
        else:
            msg = "🌊 Z-Wave stick not detected\n\nPlug in Z-Wave USB dongle"
        send_telegram_message(msg)

    elif subcommand == 'scan':
        status = zwave.check_available()
        if not status['available']:
            send_telegram_message("❌ Z-Wave hardware not detected")
            return

        send_telegram_message("🌊 Scanning Z-Wave network...")
        devices = zwave.scan()

        if not devices or (len(devices) == 1 and 'error' in devices[0]):
            error = devices[0].get('error', 'Scan failed') if devices else 'No response'
            send_telegram_message(f"🌊 {error}")
            return

        msg = "🌊 <b>Z-Wave Network</b>\n\n"

        # First, show controller info
        controller = next((d for d in devices if d.get('type') == 'controller'), None)
        if controller:
            firmware = controller.get('firmware', 'Unknown')
            frequency = controller.get('frequency', '908.42 MHz')
            port = controller.get('port', '')
            node_count = controller.get('node_count', 0)
            nodes = controller.get('nodes_in_network', [])

            msg += f"<b>📡 Controller</b>\n"
            msg += f"  Firmware: {firmware}\n"
            msg += f"  Frequency: {frequency}\n"
            if port:
                msg += f"  Port: <code>{port}</code>\n"
            msg += f"  Nodes: {node_count}\n\n"

            # Show first 20 node IDs
            if nodes:
                nodes_preview = nodes[:20]
                nodes_str = ", ".join(str(n) for n in nodes_preview)
                if len(nodes) > 20:
                    nodes_str += f"... (+{len(nodes) - 20} more)"
                msg += f"<b>Node IDs:</b> {nodes_str}\n\n"

        # Count node types
        node_count = len([d for d in devices if d.get('type') == 'node'])
        if node_count > 0:
            msg += f"<i>💡 {node_count} nodes in network. Use zwave-js for device details.</i>"

        send_telegram_message(msg)

    elif subcommand == 'freq':
        region = args[1].upper() if len(args) > 1 else "US"
        freq = zwave.get_frequency(region)
        msg = (
            f"🌊 <b>Z-Wave Frequency</b>\n\n"
            f"<b>Region:</b> {region}\n"
            f"<b>Frequency:</b> {freq}\n\n"
            f"<i>Regions: US, EU, AU, JP</i>"
        )
        send_telegram_message(msg)

    else:
        send_telegram_message(f"❌ Unknown subcommand: {subcommand}")


def handle_rf_command(args: List[str]):
    """
    Handle /rf command - YARD Stick One sub-GHz RF operations
    """
    import subprocess

    # Check if YARD Stick One is connected
    def check_yardstick():
        try:
            result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
            if '1d50:605b' in result.stdout or 'YARD Stick' in result.stdout:
                return True
            return False
        except:
            return False

    # Check rfcat
    def check_rfcat():
        try:
            from rflib import RfCat
            return True
        except ImportError:
            return False

    # Force release USB device - kills processes and does USB reset
    def release_yardstick():
        try:
            # Kill any python processes holding rflib
            subprocess.run(['pkill', '-f', 'rflib'], capture_output=True, timeout=5)
            time.sleep(0.5)

            # Use usbreset for clean USB reset (works without physical unplug!)
            result = subprocess.run(['usbreset', '1d50:605b'],
                                    capture_output=True, text=True, timeout=10)
            if 'ok' in result.stdout.lower():
                time.sleep(1)  # Give device time to re-enumerate
                return True

            # Fallback: try to kill via fuser
            lsusb = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
            for line in lsusb.stdout.split('\n'):
                if '1d50:605b' in line:
                    parts = line.split()
                    bus = parts[1]
                    dev = parts[3].rstrip(':')
                    usb_path = f"/dev/bus/usb/{bus}/{dev}"
                    subprocess.run(['fuser', '-k', usb_path], capture_output=True, timeout=5)
                    return True
            return False
        except:
            return False

    # Auto-reset before RF operations to ensure clean state
    def ensure_yardstick_ready():
        """Reset USB and verify device is responsive"""
        import time as t

        if not check_yardstick():
            return False, "Device not connected"

        # Try usbreset first
        subprocess.run(['usbreset', '1d50:605b'], capture_output=True, timeout=10)
        t.sleep(1)

        return True, "Ready"

    # Check if YARD Stick is in bootloader mode (0x605c instead of 0x605b)
    def check_bootloader():
        try:
            result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
            if '1d50:605c' in result.stdout:
                return True
            return False
        except:
            return False

    # Check firmware version and health
    def check_firmware_health():
        """Returns (ok, version, message)"""
        if not check_yardstick():
            if check_bootloader():
                return (False, None, "Device in bootloader mode - needs firmware")
            return (False, None, "Device not found")

        try:
            import signal
            def timeout_handler(signum, frame):
                raise TimeoutError()

            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(8)

            try:
                from rflib import RfCat
                d = RfCat()
                config = d.reprRadioConfig()
                d.cleanup()
                signal.alarm(0)

                # Parse firmware version from config
                for line in config.split('\n'):
                    if 'Firmware rev:' in line:
                        version = line.split(':')[1].strip()
                        # Check for good firmware (0606 with SDCCv350)
                        if 'SDCCv350' in config and '0606' in version:
                            return (True, version, "Firmware OK")
                        elif '0101' in version or '0x0101' in version:
                            return (False, version, "Old firmware - update recommended")
                        else:
                            return (True, version, "Firmware OK")

                return (True, "unknown", "Could not parse version")
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

        except TimeoutError:
            return (False, None, "Timeout - device may need firmware update")
        except Exception as e:
            return (False, None, f"Error: {e}")

    if not args:
        send_telegram_message(
            "📻 <b>RF Commands (YARD Stick One)</b>\n\n"
            "/rf status - Check hardware\n"
            "/rf flash - Update firmware\n"
            "/rf scan [freq] - Scan frequency (MHz)\n"
            "/rf listen [freq] [secs] - Capture signals\n"
            "/rf replay - Replay last signal\n"
            "/rf freqs - Common frequencies\n"
            "/rf reset - Force release device\n\n"
            "<i>💡 Default: 315 MHz (US garage/car fobs)</i>"
        )
        return

    subcommand = args[0].lower()

    # Flash firmware command
    if subcommand == 'flash':
        import time
        import glob

        FIRMWARE_URL = "https://github.com/atlas0fd00m/rfcat/releases/download/v2.0.1/RfCatYS1CCBootloader-201231.hex"
        FIRMWARE_PATH = "/opt/netpet/data/firmware/RfCatYS1CCBootloader.hex"

        # Ensure firmware directory exists
        os.makedirs("/opt/netpet/data/firmware", exist_ok=True)

        # Check current state
        in_bootloader = check_bootloader()
        in_normal = check_yardstick()

        if not in_bootloader and not in_normal:
            send_telegram_message(
                "📻 <b>YARD Stick One not detected</b>\n\n"
                "1. Plug in the device normally, OR\n"
                "2. For forced flash: short pins 7+9 while plugging in\n\n"
                "<i>Pins 7+9 = bootloader mode</i>"
            )
            return

        # If in normal mode, check if firmware needs updating
        if in_normal and not in_bootloader:
            ok, version, msg = check_firmware_health()
            if ok:
                send_telegram_message(
                    f"📻 <b>Firmware is already up to date</b>\n\n"
                    f"Version: {version}\n\n"
                    f"<i>To force reflash, short pins 7+9 while plugging in</i>"
                )
                return
            else:
                send_telegram_message(
                    f"📻 <b>Firmware update needed</b>\n\n"
                    f"Status: {msg}\n\n"
                    "To update:\n"
                    "1. Unplug the YARD Stick\n"
                    "2. Short pins 7 and 9 on the header\n"
                    "3. Plug in while shorted\n"
                    "4. Run /rf flash again"
                )
                return

        # We're in bootloader mode - proceed with flash
        send_telegram_message("📻 <b>Flashing firmware...</b>\n\n<i>Do not unplug the device!</i>")

        # Download firmware if not present
        if not os.path.exists(FIRMWARE_PATH):
            send_telegram_message("📻 Downloading firmware...")
            try:
                result = subprocess.run(
                    ['curl', '-L', '-o', FIRMWARE_PATH, FIRMWARE_URL],
                    capture_output=True, text=True, timeout=60
                )
                if result.returncode != 0:
                    send_telegram_message(f"📻 ❌ Failed to download firmware:\n<code>{result.stderr}</code>")
                    return
            except Exception as e:
                send_telegram_message(f"📻 ❌ Download error: {e}")
                return

        # Find the bootloader serial device
        serial_devices = glob.glob('/dev/ttyACM*') + glob.glob('/dev/ttyUSB*')
        if not serial_devices:
            send_telegram_message(
                "📻 ❌ No serial device found\n\n"
                "<i>Make sure device is in bootloader mode (pins 7+9 shorted)</i>"
            )
            return

        serial_port = serial_devices[0]

        # Flash sequence: erase_all -> download -> run
        try:
            # Step 1: Erase all
            send_telegram_message(f"📻 Step 1/3: Erasing flash...")
            result = subprocess.run(
                ['rfcat_bootloader', serial_port, 'erase_all'],
                capture_output=True, text=True, timeout=30
            )
            if result.returncode != 0:
                send_telegram_message(f"📻 ❌ Erase failed:\n<code>{result.stderr}</code>")
                return

            time.sleep(1)

            # Step 2: Download firmware
            send_telegram_message(f"📻 Step 2/3: Writing firmware...")
            result = subprocess.run(
                ['rfcat_bootloader', serial_port, 'download', FIRMWARE_PATH],
                capture_output=True, text=True, timeout=120
            )
            if result.returncode != 0:
                send_telegram_message(f"📻 ❌ Write failed:\n<code>{result.stderr}</code>")
                return

            time.sleep(1)

            # Step 3: Run firmware
            send_telegram_message(f"📻 Step 3/3: Starting firmware...")
            result = subprocess.run(
                ['rfcat_bootloader', serial_port, 'run'],
                capture_output=True, text=True, timeout=10
            )

            time.sleep(3)

            # Verify device comes back in normal mode
            if check_yardstick():
                ok, version, msg = check_firmware_health()
                send_telegram_message(
                    f"📻 ✅ <b>Firmware flashed successfully!</b>\n\n"
                    f"Version: {version}\n\n"
                    f"<i>YARD Stick One is ready to use</i>"
                )
            else:
                send_telegram_message(
                    "📻 ⚠️ Flash completed but device not responding\n\n"
                    "1. Unplug and replug the device (no pin shorting)\n"
                    "2. Run /rf status to verify"
                )

        except subprocess.TimeoutExpired:
            send_telegram_message("📻 ❌ Flash timeout - try again")
        except FileNotFoundError:
            send_telegram_message(
                "📻 ❌ rfcat_bootloader not found\n\n"
                "<code>pip install rfcat</code>"
            )
        except Exception as e:
            send_telegram_message(f"📻 ❌ Flash error: {e}")

        return

    # Reset command - force release USB
    if subcommand == 'reset':
        send_telegram_message("📻 Resetting YARD Stick One...")
        if release_yardstick():
            import time
            time.sleep(2)
            if check_yardstick():
                send_telegram_message("📻 ✅ YARD Stick One reset complete\n\n<i>Try your command again</i>")
            else:
                send_telegram_message("📻 ⚠️ Reset attempted but device not found\n\n<i>Try unplugging/replugging</i>")
        else:
            send_telegram_message("📻 ❌ Could not reset device")
        return

    if subcommand == 'status':
        has_device = check_yardstick()
        has_rfcat = check_rfcat()

        if not has_device:
            send_telegram_message("📻 YARD Stick One not detected\n\nPlug in the device")
            return

        if not has_rfcat:
            send_telegram_message("📻 ❌ rfcat not installed\n\n<code>pip install rfcat</code>")
            return

        try:
            import signal

            def timeout_handler(signum, frame):
                raise TimeoutError("YARD Stick connection timed out")

            # Set 10 second timeout for connection
            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(10)

            try:
                from rflib import RfCat
                d = RfCat()
                config = d.reprRadioConfig()
                d.cleanup()
                signal.alarm(0)  # Cancel alarm

                # Parse firmware version from config
                firmware_ver = "unknown"
                compiler = ""
                bootloader = ""
                for line in config.split('\n'):
                    if 'Firmware rev:' in line:
                        firmware_ver = line.split(':')[1].strip().replace("b'", "").replace("'", "").replace("\\x00", "")
                    elif 'Compiler:' in line:
                        compiler = line.split(':')[1].strip().replace("b'", "").replace("'", "").replace("\\x00", "")
                    elif 'Bootloader:' in line:
                        bootloader = line.split(':')[1].strip()

                # Check firmware health
                fw_status = "✅" if "0606" in firmware_ver or "SDCCv350" in compiler else "⚠️"

                msg = (
                    "📻 <b>YARD Stick One Status</b>\n\n"
                    f"{fw_status} <b>Firmware:</b> {firmware_ver}\n"
                    f"✅ <b>Compiler:</b> {compiler}\n"
                    f"✅ <b>Bootloader:</b> {bootloader}\n"
                    "✅ <b>rfcat:</b> Installed\n\n"
                    "<b>Capabilities:</b>\n"
                    "• 300-348 MHz, 391-464 MHz, 782-928 MHz\n"
                    "• RX/TX up to 500 kbps\n"
                    "• ASK, FSK, GFSK, MSK, OOK modulation\n\n"
                    "<i>Ready for sub-GHz operations!</i>"
                )
                send_telegram_message(msg)
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

        except TimeoutError:
            release_yardstick()  # Auto-release on timeout
            send_telegram_message("📻 ⚠️ YARD Stick connection timed out\n\n<i>Try /rf reset or unplug/replug</i>")
        except Exception as e:
            send_telegram_message(f"📻 Error connecting to YARD Stick: {e}")

    elif subcommand == 'reset':
        log_msg("RF reset requested", "INFO")
        send_telegram_message("📻 Resetting YARD Stick USB...")

        try:
            import time
            # Kill any stuck processes
            subprocess.run(['pkill', '-9', '-f', 'rflib'], capture_output=True, timeout=3)
            subprocess.run(['pkill', '-9', '-f', 'rfcat'], capture_output=True, timeout=3)
            time.sleep(0.5)

            # Try usbreset
            result = subprocess.run(['usbreset', '1d50:605b'], capture_output=True, text=True, timeout=5)

            if result.returncode == 0:
                log_msg("USB reset successful", "INFO")
                time.sleep(1)

                # Verify device responds
                from rflib import RfCat
                d = RfCat()
                d.ping()
                d.cleanup()

                send_telegram_message("📻 ✅ YARD Stick reset successful!\n\n<i>Ready for commands</i>")
            else:
                log_msg(f"USB reset failed: {result.stderr}", "ERROR")
                send_telegram_message(f"📻 ⚠️ Reset failed\n\n<i>Try unplugging and replugging</i>")
        except subprocess.TimeoutExpired:
            log_msg("USB reset timed out", "ERROR")
            send_telegram_message("📻 ⚠️ Reset timed out - device may be stuck\n\n<i>Physical unplug required</i>")
        except Exception as e:
            log_msg(f"USB reset error: {e}", "ERROR")
            send_telegram_message(f"📻 Reset error: {e}")

    elif subcommand == 'freqs':
        msg = (
            "📻 <b>Common Sub-GHz Frequencies</b>\n\n"
            "<b>🚗 Automotive:</b>\n"
            "• 315 MHz - US car fobs\n"
            "• 433.92 MHz - EU car fobs\n"
            "• 868 MHz - EU keyless entry\n\n"
            "<b>🏠 Home:</b>\n"
            "• 315 MHz - US garage doors\n"
            "• 433.92 MHz - EU garage/remotes\n"
            "• 868 MHz - EU smart home\n"
            "• 915 MHz - US LoRa/Z-Wave\n\n"
            "<b>📡 ISM Bands:</b>\n"
            "• 315 MHz (US)\n"
            "• 433 MHz (EU/Asia)\n"
            "• 868 MHz (EU)\n"
            "• 915 MHz (US/AU)\n\n"
            "<i>Use: /rf scan 433.92</i>"
        )
        send_telegram_message(msg)

    elif subcommand == 'scan':
        log_msg(f"RF scan requested", "INFO")

        if not check_yardstick():
            log_msg("RF scan: YARD Stick not connected", "WARN")
            send_telegram_message("📻 YARD Stick One not connected")
            return

        # Parse frequency (default 433 MHz - most common)
        freq_mhz = float(args[1]) if len(args) > 1 else 433.92
        freq_hz = int(freq_mhz * 1_000_000)

        send_telegram_message(f"📻 Scanning {freq_mhz} MHz...")
        log_msg(f"RF scan: {freq_mhz} MHz", "INFO")

        try:
            import signal
            import time

            # Kill any stuck rflib processes first
            subprocess.run(['pkill', '-9', '-f', 'rflib'], capture_output=True, timeout=3)
            time.sleep(0.3)

            # Try usbreset with short timeout (don't block if stuck)
            try:
                subprocess.run(['usbreset', '1d50:605b'], capture_output=True, timeout=3)
                time.sleep(0.5)
            except subprocess.TimeoutExpired:
                log_msg("usbreset timed out, continuing anyway", "WARN")

            def timeout_handler(signum, frame):
                raise TimeoutError("Scan timed out")

            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(15)  # 15 second hard timeout

            try:
                from rflib import RfCat, MOD_ASK_OOK
                d = RfCat()
                d.setFreq(freq_hz)
                d.setMdmModulation(MOD_ASK_OOK)
                d.setMdmDRate(4800)

                # Collect ALL RSSI samples (not just above threshold)
                all_rssi = []
                start = time.time()
                scan_duration = 5  # 5 seconds

                while time.time() - start < scan_duration:
                    try:
                        raw_rssi = d.getRSSI()
                        # Convert bytes to int if needed
                        if isinstance(raw_rssi, bytes):
                            rssi_val = int.from_bytes(raw_rssi, 'big', signed=True)
                            # CC1111 RSSI offset correction
                            rssi_dbm = (rssi_val / 2) - 74
                        else:
                            rssi_dbm = raw_rssi
                        all_rssi.append(rssi_dbm)
                        time.sleep(0.05)  # 50ms = 20 samples/sec
                    except:
                        break

                d.cleanup()
                signal.alarm(0)

                if all_rssi:
                    avg_rssi = sum(all_rssi) / len(all_rssi)
                    max_rssi = max(all_rssi)
                    min_rssi = min(all_rssi)

                    # Detect activity: significant variance or high peaks
                    variance = max_rssi - min_rssi
                    has_activity = max_rssi > -70 or variance > 15

                    if has_activity:
                        msg = (
                            f"📻 <b>Activity detected at {freq_mhz} MHz!</b>\n\n"
                            f"<b>Samples:</b> {len(all_rssi)}\n"
                            f"<b>Peak:</b> {max_rssi:.1f} dBm\n"
                            f"<b>Avg:</b> {avg_rssi:.1f} dBm\n"
                            f"<b>Floor:</b> {min_rssi:.1f} dBm\n"
                            f"<b>Variance:</b> {variance:.1f} dB\n\n"
                            f"<i>Use /rf listen {freq_mhz} to capture</i>"
                        )
                    else:
                        msg = (
                            f"📻 <b>Quiet at {freq_mhz} MHz</b>\n\n"
                            f"<b>Samples:</b> {len(all_rssi)}\n"
                            f"<b>Noise floor:</b> {avg_rssi:.1f} dBm\n"
                            f"<b>Range:</b> {min_rssi:.1f} to {max_rssi:.1f} dBm\n\n"
                            f"<i>No significant activity detected</i>"
                        )
                else:
                    msg = f"📻 No RSSI data at {freq_mhz} MHz\n\n<i>Device may need reset</i>"

                send_telegram_message(msg)

            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

        except TimeoutError as e:
            log_msg(f"RF scan timeout: {e}", "ERROR")
            release_yardstick()
            send_telegram_message(f"📻 Scan timed out\n\n<i>Try /rf reset</i>")
        except Exception as e:
            log_msg(f"RF scan error: {e}", "ERROR")
            import traceback
            log_msg(traceback.format_exc(), "ERROR")
            release_yardstick()
            send_telegram_message(f"📻 Scan error: {e}")

    elif subcommand == 'listen':
        if not check_yardstick():
            send_telegram_message("📻 YARD Stick One not connected")
            return

        freq_mhz = float(args[1]) if len(args) > 1 else 315.0
        duration = int(args[2]) if len(args) > 2 else 10
        duration = min(duration, 30)  # Max 30 seconds

        freq_hz = int(freq_mhz * 1_000_000)

        send_telegram_message(f"📻 Listening on {freq_mhz} MHz for {duration}s...\n\n<i>Press remote/fob now!</i>")

        try:
            import signal
            import time

            def timeout_handler(signum, frame):
                raise TimeoutError("Listen timed out")

            old_handler = signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(duration + 10)  # Hard timeout = duration + 10s buffer

            try:
                from rflib import RfCat, MOD_ASK_OOK
                d = RfCat()
                d.setFreq(freq_hz)
                d.setMdmModulation(MOD_ASK_OOK)
                d.setMdmDRate(4800)
                d.lowball(1)

                captures = []
                start = time.time()

                while time.time() - start < duration:
                    try:
                        data, ts = d.RFrecv(timeout=500)
                        if data and len(data) > 4:
                            captures.append({
                                'data': data,
                                'hex': data.hex(),
                                'time': round(time.time() - start, 2)
                            })
                    except:
                        time.sleep(0.1)  # Brief pause on timeout

                d.cleanup()
                signal.alarm(0)

                if captures:
                    # Save last capture for replay
                    conn = get_db_connection()
                    if conn:
                        try:
                            conn.execute('''
                                INSERT OR REPLACE INTO device_metadata (key, value, updated_at)
                                VALUES ('rf_last_capture', ?, datetime('now'))
                            ''', (json.dumps({
                                'freq': freq_mhz,
                                'data': captures[-1]['hex'],
                                'captures': len(captures)
                            }),))
                            conn.commit()
                            conn.close()
                        except:
                            pass

                    msg = f"📻 <b>Captured {len(captures)} signals!</b>\n\n"
                    msg += f"<b>Frequency:</b> {freq_mhz} MHz\n\n"
                    for i, cap in enumerate(captures[:5], 1):
                        msg += f"{i}. t={cap['time']}s | {len(cap['data'])}B\n"
                        msg += f"   <code>{cap['hex'][:32]}...</code>\n"
                    msg += f"\n<i>Use /rf replay to retransmit last signal</i>"
                else:
                    msg = f"📻 No signals captured at {freq_mhz} MHz\n\n<i>No transmission detected during {duration}s window</i>"

                send_telegram_message(msg)

            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old_handler)

        except TimeoutError:
            release_yardstick()  # Auto-release on timeout
            send_telegram_message(f"📻 Listen timed out\n\n<i>Try /rf reset or unplug/replug</i>")
        except Exception as e:
            send_telegram_message(f"📻 Listen error: {e}")

    elif subcommand == 'replay':
        if not check_yardstick():
            send_telegram_message("📻 YARD Stick One not connected")
            return

        # Get last capture from db
        conn = get_db_connection()
        if not conn:
            send_telegram_message("📻 No captured signal to replay")
            return

        try:
            row = conn.execute('''
                SELECT value FROM device_metadata WHERE key = 'rf_last_capture'
            ''').fetchone()
            conn.close()

            if not row:
                send_telegram_message("📻 No captured signal to replay\n\nUse /rf listen first")
                return

            capture = json.loads(row[0])
            freq_mhz = capture['freq']
            data_hex = capture['data']
            data = bytes.fromhex(data_hex)
            freq_hz = int(freq_mhz * 1_000_000)

            send_telegram_message(f"📻 Replaying signal on {freq_mhz} MHz...\n\n<code>{data_hex[:32]}...</code>")

            from rflib import RfCat, MOD_ASK_OOK
            d = RfCat()
            d.setFreq(freq_hz)
            d.setMdmModulation(MOD_ASK_OOK)
            d.setMdmDRate(4800)
            d.setMaxPower()

            # Transmit 3 times
            for _ in range(3):
                d.RFxmit(data)
                import time
                time.sleep(0.1)

            d.cleanup()

            send_telegram_message(f"📻 ✅ Signal transmitted!\n\n<i>Replayed on {freq_mhz} MHz (3x)</i>")

        except Exception as e:
            send_telegram_message(f"📻 Replay error: {e}")

    else:
        send_telegram_message(f"❌ Unknown RF subcommand: {subcommand}\n\nUse /rf for help")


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
    """Handle /osint <subcommand> <target>"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ OSINT features not available")
        return

    if not args:
        send_telegram_message(
            "🔍 <b>OSINT Commands</b>\n\n"
            "/osint ip &lt;ip&gt; - IP intelligence (Shodan + GeoIP)\n"
            "/osint domain &lt;domain&gt; - Domain WHOIS + DNS\n"
            "/osint email &lt;email&gt; - Email intelligence\n"
            "/osint search &lt;query&gt; - General OSINT search\n\n"
            "<i>💡 Set SHODAN_API_KEY for enhanced results</i>"
        )
        return

    subcommand = args[0].lower()

    if len(args) < 2:
        send_telegram_message(f"❌ Usage: /osint {subcommand} &lt;target&gt;")
        return

    target = args[1]

    try:
        from core.osint_investigator import OSINTInvestigator
        investigator = OSINTInvestigator()

        if subcommand == 'ip':
            send_telegram_message(f"🔍 Gathering intelligence on <code>{target}</code>...")

            result = investigator.investigate_ip(target)

            message = f"🔍 <b>IP Intelligence</b>\n\n"
            message += f"<b>Target:</b> <code>{target}</code>\n\n"

            # GeoIP info
            geo = result.get('geolocation', {})
            if geo and not geo.get('error'):
                if geo.get('country'):
                    message += f"<b>Location:</b>\n"
                    message += f"• Country: {geo.get('country', 'Unknown')}\n"
                    if geo.get('city'):
                        message += f"• City: {geo.get('city')}\n"
                    if geo.get('latitude') and geo.get('longitude'):
                        message += f"• Coords: {geo['latitude']:.4f}, {geo['longitude']:.4f}\n"
                    message += "\n"

            # Shodan info
            shodan = result.get('shodan', {})
            if shodan.get('found'):
                message += f"<b>Shodan Data:</b>\n"
                if shodan.get('org'):
                    message += f"• Org: {shodan['org']}\n"
                if shodan.get('isp'):
                    message += f"• ISP: {shodan['isp']}\n"
                if shodan.get('ports'):
                    ports_str = ', '.join(map(str, shodan['ports'][:10]))
                    message += f"• Open Ports: {ports_str}\n"
                if shodan.get('vulns'):
                    message += f"• Vulnerabilities: {len(shodan['vulns'])}\n"
                if shodan.get('hostnames'):
                    message += f"• Hostnames: {', '.join(shodan['hostnames'][:3])}\n"
            elif not shodan.get('available', True):
                message += f"\n💡 {shodan.get('message', 'Shodan not available')}\n"

            send_telegram_message(message)

        elif subcommand == 'domain':
            send_telegram_message(f"🔍 Looking up domain <code>{target}</code>...")

            import socket
            import subprocess

            message = f"🔍 <b>Domain Intelligence</b>\n\n"
            message += f"<b>Domain:</b> <code>{target}</code>\n\n"

            # DNS lookup
            try:
                ip = socket.gethostbyname(target)
                message += f"<b>DNS:</b>\n"
                message += f"• A Record: <code>{ip}</code>\n\n"
            except:
                message += f"<b>DNS:</b> Unable to resolve\n\n"

            # WHOIS lookup
            try:
                whois_result = subprocess.run(
                    ['whois', target],
                    capture_output=True,
                    text=True,
                    timeout=10
                )

                if whois_result.returncode == 0:
                    # Extract key info from WHOIS
                    whois_lines = whois_result.stdout.split('\n')
                    registrar = None
                    created = None
                    expires = None

                    for line in whois_lines:
                        if 'Registrar:' in line:
                            registrar = line.split(':', 1)[1].strip()
                        elif 'Creation Date:' in line or 'Created:' in line:
                            created = line.split(':', 1)[1].strip()[:10]
                        elif 'Expir' in line:
                            expires = line.split(':', 1)[1].strip()[:10]

                    message += f"<b>WHOIS:</b>\n"
                    if registrar:
                        message += f"• Registrar: {registrar}\n"
                    if created:
                        message += f"• Created: {created}\n"
                    if expires:
                        message += f"• Expires: {expires}\n"
            except:
                message += f"<b>WHOIS:</b> Lookup failed\n"

            send_telegram_message(message)

        elif subcommand == 'email':
            send_telegram_message(f"🔍 Email intelligence for <code>{target}</code>...")

            message = f"🔍 <b>Email Intelligence</b>\n\n"
            message += f"<b>Email:</b> <code>{target}</code>\n\n"

            # Extract domain
            if '@' in target:
                domain = target.split('@')[1]
                message += f"<b>Domain:</b> {domain}\n"

                # Check if domain resolves
                try:
                    import socket
                    socket.gethostbyname(domain)
                    message += f"• Domain Status: ✅ Active\n"
                except:
                    message += f"• Domain Status: ❌ Invalid\n"

            message += f"\n💡 Use <code>/osint domain {domain}</code> for more info"

            send_telegram_message(message)

        elif subcommand == 'search':
            query = ' '.join(args[1:])
            send_telegram_message(
                f"🔍 <b>OSINT Search</b>\n\n"
                f"<b>Query:</b> {query}\n\n"
                f"💡 <b>Recommended Tools:</b>\n"
                f"• Google Dorking\n"
                f"• Shodan: shodan.io\n"
                f"• theHarvester\n"
                f"• Maltego\n"
                f"• SpiderFoot\n\n"
                f"<i>Manual OSINT recommended for complex queries</i>"
            )

        else:
            send_telegram_message(f"❌ Unknown OSINT subcommand: {subcommand}")

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")


def handle_friend_command(args: List[str]):
    """
    Handle /friend command - Manage friend devices

    Usage:
        /friend add <uid|mac|name> [friendly_name]
        /friend rm <uid|mac|name>
        /friend emoji <uid|mac|name> <emoji>
        /friend list
    """
    if not args:
        send_telegram_message(
            "😸 <b>Friend Commands</b>\n\n"
            "<code>/friend add &lt;uid&gt; [name]</code>\n"
            "<code>/friend add &lt;uid&gt; -n name -d device -e emoji</code>\n"
            "<code>/friend edit &lt;uid&gt; -n name -d device -e emoji</code>\n"
            "<code>/friend rm &lt;uid&gt;</code>\n"
            "<code>/friend emoji &lt;uid&gt; emoji</code>\n"
            "<code>/friend model &lt;uid&gt; model</code>\n"
            "<code>/friend list</code>"
        )
        return

    subcommand = args[0].lower()

    try:
        if subcommand in ('add', 'edit'):
            if len(args) < 2:
                send_telegram_message(f"❌ Usage: /friend {subcommand} &lt;uid&gt; [name] or -n -d -e flags")
                return

            # Parse flexible flags
            parsed = parse_flags(args[1:])

            # First positional arg is always the device identifier
            if not parsed['positional']:
                send_telegram_message(f"❌ No device specified")
                return

            identifier = parsed['positional'][0]

            # Name can be: flag, second positional, or None
            friendly_name = parsed['flags'].get('name') or (
                ' '.join(parsed['positional'][1:]) if len(parsed['positional']) > 1 else None
            )
            model = parsed['flags'].get('device') or parsed['flags'].get('model')
            emoji = parsed['flags'].get('emoji')

            device = resolve_device(identifier)
            if not device:
                send_telegram_message(f"❌ Device {identifier} not found")
                return

            device_id = device['id']
            mac = device['mac']
            uid = device.get('uid', mac[-4:].upper())

            conn = get_db_connection()
            cursor = conn.cursor()

            # Check if relationship exists
            cursor.execute("SELECT friendly_name, emoji FROM device_relationships WHERE device_id = ?", (device_id,))
            existing = cursor.fetchone()

            old_name = existing[0] if existing else None
            old_emoji = existing[1] if existing else None

            # For edit, preserve existing values if not provided
            if subcommand == 'edit' and existing:
                friendly_name = friendly_name or old_name
                emoji = emoji or old_emoji

            # Upsert relationship with emoji
            cursor.execute("""
                INSERT INTO device_relationships (device_id, mac, relationship, confidence_bonus, pentest_allowed, alert_priority, friendly_name, emoji)
                VALUES (?, ?, 'friend', 0.10, 1, 'normal', ?, ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    relationship = 'friend',
                    confidence_bonus = 0.10,
                    pentest_allowed = 1,
                    alert_priority = 'normal',
                    friendly_name = COALESCE(?, friendly_name),
                    emoji = COALESCE(?, emoji),
                    set_at = CURRENT_TIMESTAMP
            """, (device_id, mac, friendly_name, emoji, friendly_name, emoji))

            # If model provided, update device_details
            if model:
                cursor.execute("""
                    INSERT INTO device_details (device_id, model, updated_at)
                    VALUES (?, ?, datetime('now'))
                    ON CONFLICT(device_id) DO UPDATE SET model = ?, updated_at = datetime('now')
                """, (device_id, model, model))

            conn.commit()
            conn.close()

            action = "Updated" if subcommand == 'edit' else "Added"
            display_emoji = emoji or old_emoji or "😸"

            message = f"{display_emoji} <b>Friend {action}</b>\n\n"
            message += f"<b>Device:</b> {uid}\n"
            message += f"<b>MAC:</b> <code>{mac}</code>\n"
            if friendly_name:
                if old_name and old_name != friendly_name:
                    message += f"<b>Name:</b> {friendly_name} <i>(was: {old_name})</i>\n"
                else:
                    message += f"<b>Name:</b> {friendly_name}\n"
            if model:
                message += f"<b>Model:</b> {model}\n"
            if emoji:
                message += f"<b>Emoji:</b> {emoji}\n"

            message += f"\n<b>Relationship:</b> Friend\n"
            message += f"<b>Confidence Bonus:</b> +10%\n"
            message += f"<b>Pen-test:</b> ✅ Always allowed\n"

            if friendly_name:
                message += f"\n💡 Use <code>/info {friendly_name}</code>"

            send_telegram_message(message)

        elif subcommand == 'rm':
            if len(args) < 2:
                send_telegram_message("❌ Usage: /friend rm &lt;uid|name&gt;")
                return

            identifier = args[1]
            device = resolve_device(identifier)
            if not device:
                send_telegram_message(f"❌ Device {identifier} not found")
                return

            device_id = device['id']

            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute("DELETE FROM device_relationships WHERE device_id = ? AND relationship = 'friend'", (device_id,))
            deleted = cursor.rowcount

            conn.commit()
            conn.close()

            if deleted:
                send_telegram_message(f"✅ Removed {device.get('uid', 'device')} from friends")
            else:
                send_telegram_message(f"❌ {identifier} is not a friend")

        elif subcommand == 'emoji':
            # /friend emoji <uid|mac|name> <emoji>
            # Smart parsing: emoji could be before or after device identifier
            if len(args) < 3:
                send_telegram_message("❌ Usage: /friend emoji &lt;uid&gt; &lt;emoji&gt;")
                return

            import re
            emoji_pattern = re.compile(r'[\U0001F300-\U0001F9FF\U0001FA00-\U0001FAFF\U00002600-\U000027BF\U0001F600-\U0001F64F]+')

            # Find which arg is emoji and which is device
            arg1, arg2 = args[1], args[2]
            emoji_match1 = emoji_pattern.search(arg1)
            emoji_match2 = emoji_pattern.search(arg2)

            if emoji_match2:
                identifier = arg1
                emoji = emoji_match2.group()
            elif emoji_match1:
                identifier = arg2
                emoji = emoji_match1.group()
            else:
                send_telegram_message("❌ No emoji detected. Include an emoji like 🐬 or 🦈")
                return

            device = resolve_device(identifier)
            if not device:
                send_telegram_message(f"❌ Device {identifier} not found")
                return

            device_id = device['id']
            uid = device.get('uid', device['mac'][-4:].upper())

            conn = get_db_connection()
            cursor = conn.cursor()

            # Check if friend exists
            cursor.execute("SELECT friendly_name FROM device_relationships WHERE device_id = ? AND relationship = 'friend'", (device_id,))
            friend = cursor.fetchone()

            if not friend:
                conn.close()
                send_telegram_message(f"❌ {identifier} is not a friend. Add them first with /friend add")
                return

            # Update emoji
            cursor.execute("UPDATE device_relationships SET emoji = ? WHERE device_id = ?", (emoji, device_id))
            conn.commit()
            conn.close()

            name = friend[0] or uid
            send_telegram_message(f"{emoji} Set emoji for <b>{name}</b> [{uid}]")

        elif subcommand == 'model':
            # /friend model <uid|mac|name> <model description>
            if len(args) < 3:
                send_telegram_message("❌ Usage: /friend model &lt;uid&gt; &lt;model name&gt;")
                return

            identifier = args[1]
            model_name = ' '.join(args[2:])

            device = resolve_device(identifier)
            if not device:
                send_telegram_message(f"❌ Device {identifier} not found")
                return

            device_id = device['id']
            uid = device.get('uid', device['mac'][-4:].upper())

            conn = get_db_connection()
            cursor = conn.cursor()

            # Check if friend
            cursor.execute("SELECT friendly_name FROM device_relationships WHERE device_id = ? AND relationship = 'friend'", (device_id,))
            friend = cursor.fetchone()

            if not friend:
                conn.close()
                send_telegram_message(f"❌ {identifier} is not a friend. Add them first with /friend add")
                return

            # Update model in device_details
            cursor.execute("""
                INSERT INTO device_details (device_id, model, updated_at)
                VALUES (?, ?, datetime('now'))
                ON CONFLICT(device_id) DO UPDATE SET model = ?, updated_at = datetime('now')
            """, (device_id, model_name, model_name))
            conn.commit()
            conn.close()

            name = friend[0] or uid
            send_telegram_message(f"✅ Set model for <b>{name}</b> [{uid}]: {model_name}")

        elif subcommand == 'list':
            conn = get_db_connection()
            cursor = conn.cursor()

            # Show model (hardware), fall back to vendor (OUI)
            cursor.execute("""
                SELECT d.uid, d.mac, m.custom_name, dr.friendly_name,
                       COALESCE(m.model, d.vendor, 'Unknown') as display_model,
                       d.last_seen, dr.emoji
                FROM devices d
                JOIN device_relationships dr ON d.id = dr.device_id
                LEFT JOIN device_details m ON d.id = m.device_id
                WHERE dr.relationship = 'friend'
                ORDER BY dr.set_at DESC
            """)

            friends = cursor.fetchall()
            conn.close()

            if not friends:
                send_telegram_message("No friends yet. Use <code>/friend add &lt;uid&gt; [name]</code>")
                return

            message = f"😸 <b>Friends</b> ({len(friends)})\n\n"

            for friend in friends:
                uid = friend[0] or friend[1][-4:].upper()
                name = friend[3] or friend[2] or "Unnamed"
                model = friend[4] or "Unknown"
                emoji = friend[6] or "👾"

                message += f"{emoji} {name} [{uid}]\n"
                message += f"  {model}\n\n"

            send_telegram_message(message)

        else:
            send_telegram_message(f"❌ Unknown subcommand: {subcommand}\n\nUse: add, edit, rm, emoji, model, list")

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")


def handle_enemy_command(args: List[str]):
    """
    Handle /enemy command - Manage enemy/target devices

    Usage:
        /enemy add <uid|mac|name> [friendly_name]
        /enemy rm <uid|mac|name>
        /enemy list
    """
    if not args:
        send_telegram_message(
            "❌ Usage:\n"
            "/enemy add &lt;uid&gt; [name]\n"
            "/enemy rm &lt;uid&gt;\n"
            "/enemy list"
        )
        return

    subcommand = args[0].lower()

    try:
        if subcommand == 'add':
            if len(args) < 2:
                send_telegram_message("❌ Usage: /enemy add &lt;uid&gt; [name]")
                return

            identifier = args[1]
            friendly_name = ' '.join(args[2:]) if len(args) > 2 else None

            device = resolve_device(identifier)
            if not device:
                send_telegram_message(f"❌ Device {identifier} not found")
                return

            device_id = device['id']
            mac = device['mac']
            uid = device.get('uid', mac[-4:].upper())

            conn = get_db_connection()
            cursor = conn.cursor()

            # Check if relationship exists
            cursor.execute("SELECT friendly_name FROM device_relationships WHERE device_id = ?", (device_id,))
            existing = cursor.fetchone()

            old_name = existing[0] if existing else None

            # Upsert relationship
            cursor.execute("""
                INSERT INTO device_relationships (device_id, mac, relationship, confidence_bonus, pentest_allowed, alert_priority, friendly_name)
                VALUES (?, ?, 'enemy', 0.0, 1, 'high', ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    relationship = 'enemy',
                    confidence_bonus = 0.0,
                    pentest_allowed = 1,
                    alert_priority = 'high',
                    friendly_name = ?,
                    set_at = CURRENT_TIMESTAMP
            """, (device_id, mac, friendly_name, friendly_name))

            conn.commit()
            conn.close()

            message = f"⚠️ <b>Enemy Added</b>\n\n"
            message += f"<b>Device:</b> {uid}\n"
            message += f"<b>MAC:</b> <code>{mac}</code>\n"
            if friendly_name:
                if old_name and old_name != friendly_name:
                    message += f"<b>Name:</b> {friendly_name} <i>(was: {old_name})</i>\n"
                else:
                    message += f"<b>Name:</b> {friendly_name}\n"
            message += f"\n<b>Relationship:</b> Enemy/Target\n"
            message += f"<b>Confidence Bonus:</b> 0%\n"
            message += f"<b>Pen-test:</b> ✅ Encouraged\n"
            message += f"<b>Alerts:</b> 🚨 High priority\n"
            message += f"<b>Game Points:</b> HIGH rewards\n"

            if friendly_name:
                message += f"\n💡 You can now use <code>/investigate {friendly_name}</code>"

            send_telegram_message(message)

        elif subcommand == 'rm':
            if len(args) < 2:
                send_telegram_message("❌ Usage: /enemy rm &lt;uid|name&gt;")
                return

            identifier = args[1]
            device = resolve_device(identifier)
            if not device:
                send_telegram_message(f"❌ Device {identifier} not found")
                return

            device_id = device['id']

            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute("DELETE FROM device_relationships WHERE device_id = ? AND relationship = 'enemy'", (device_id,))
            deleted = cursor.rowcount

            conn.commit()
            conn.close()

            if deleted:
                send_telegram_message(f"✅ Removed {device.get('uid', 'device')} from enemies")
            else:
                send_telegram_message(f"❌ {identifier} is not an enemy")

        elif subcommand == 'list':
            conn = get_db_connection()
            cursor = conn.cursor()

            # NORMALIZED SCHEMA - join with device_details for custom_name
            cursor.execute("""
                SELECT d.uid, d.mac, m.custom_name, dr.friendly_name, d.vendor, d.last_seen, dr.game_points
                FROM devices d
                JOIN device_relationships dr ON d.id = dr.device_id
                LEFT JOIN device_details m ON d.id = m.device_id
                WHERE dr.relationship = 'enemy'
                ORDER BY dr.set_at DESC
            """)

            enemies = cursor.fetchall()
            conn.close()

            if not enemies:
                send_telegram_message("No enemies yet. Use <code>/enemy add &lt;uid&gt; [name]</code>")
                return

            message = f"⚠️ <b>Enemies/Targets</b> ({len(enemies)})\n\n"

            for enemy in enemies:
                uid = enemy[0] or enemy[1][-4:].upper()
                name = enemy[3] or enemy[2] or "Unnamed"
                vendor = enemy[4] or "Unknown"
                points = enemy[6] or 0

                message += f"• {name} [{uid}]\n"
                message += f"  {vendor}"
                if points > 0:
                    message += f" | 🎯 {points} pts"
                message += f"\n\n"

            send_telegram_message(message)

        else:
            send_telegram_message(f"❌ Unknown subcommand: {subcommand}\n\nUse: add, rm, list")

    except Exception as e:
        send_telegram_message(f"❌ Error: {e}")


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

    try:
        mac = device['mac']
        device_id = device['id']
        tags = ",".join(args[1:]).split(',')
        tags = [t.strip() for t in tags]

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if metadata row exists
        cursor.execute("SELECT id FROM device_metadata WHERE device_id = ?", (device_id,))
        existing = cursor.fetchone()

        if existing:
            # Update existing
            cursor.execute("""
                UPDATE device_metadata
                SET tags = ?, updated_at = CURRENT_TIMESTAMP
                WHERE device_id = ?
            """, (json.dumps(tags), device_id))
        else:
            # Insert new
            cursor.execute("""
                INSERT INTO device_metadata (device_id, user_id, tags, metadata)
                VALUES (?, 1, ?, '{}')
            """, (device_id, json.dumps(tags)))

        conn.commit()
        conn.close()

        send_telegram_message(f"✅ Tagged [{device['uid']}] with: {', '.join(tags)}")
    except Exception as e:
        send_telegram_message(f"❌ Failed to tag device: {e}")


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


def link_devices(identifier1: str, identifier2: str, confidence: float = 1.0) -> str:
    """
    Link two device identifiers to the same logical device.
    The first device becomes the "primary" and the second gets linked to it.
    Uses device_identifiers table for multi-MAC/IP tracking.
    """
    # Resolve both devices
    device1 = resolve_device(identifier1)
    device2 = resolve_device(identifier2)

    if not device1:
        return f"❌ Device not found: {identifier1}"
    if not device2:
        return f"❌ Device not found: {identifier2}"

    if device1['id'] == device2['id']:
        return f"❌ Same device! {identifier1} and {identifier2} already linked"

    primary_id = device1['id']
    secondary_id = device2['id']
    primary_uid = device1.get('uid', device1['mac'][-4:].upper())
    secondary_uid = device2.get('uid', device2['mac'][-4:].upper())
    secondary_mac = device2['mac']

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Add secondary MAC to device_identifiers pointing to primary device
        cursor.execute("""
            INSERT INTO device_identifiers (device_id, identifier_type, identifier_value, confidence, link_method, notes)
            VALUES (?, 'mac', ?, ?, 'manual', ?)
            ON CONFLICT(identifier_type, identifier_value) DO UPDATE SET
                device_id = ?,
                confidence = ?,
                link_method = 'manual',
                last_seen = CURRENT_TIMESTAMP
        """, (primary_id, secondary_mac, confidence, f"Linked from {secondary_uid}", primary_id, confidence))

        # Also link any IPs from secondary device
        cursor.execute("SELECT ip FROM devices WHERE id = ? AND ip IS NOT NULL", (secondary_id,))
        ip_row = cursor.fetchone()
        if ip_row and ip_row[0]:
            cursor.execute("""
                INSERT INTO device_identifiers (device_id, identifier_type, identifier_value, confidence, link_method)
                VALUES (?, 'ip', ?, ?, 'manual')
                ON CONFLICT(identifier_type, identifier_value) DO UPDATE SET
                    device_id = ?,
                    confidence = ?,
                    link_method = 'manual',
                    last_seen = CURRENT_TIMESTAMP
            """, (primary_id, ip_row[0], confidence, primary_id, confidence))

        # Copy useful data from secondary to primary (if primary is missing it)
        cursor.execute("""
            UPDATE device_details SET
                custom_name = COALESCE(custom_name, (SELECT custom_name FROM device_details WHERE device_id = ?)),
                model = COALESCE(model, (SELECT model FROM device_details WHERE device_id = ?)),
                hostname = COALESCE(hostname, (SELECT hostname FROM device_details WHERE device_id = ?))
            WHERE device_id = ?
        """, (secondary_id, secondary_id, secondary_id, primary_id))

        conn.commit()

        # Get linked identifiers count for primary
        cursor.execute("SELECT COUNT(*) FROM device_identifiers WHERE device_id = ?", (primary_id,))
        link_count = cursor.fetchone()[0]

        conn.close()

        return (
            f"✅ Linked!\n\n"
            f"🔗 <b>{primary_uid}</b> ← {secondary_uid}\n"
            f"   MAC: {secondary_mac}\n"
            f"   Total identifiers: {link_count}\n\n"
            f"Use <code>/info {primary_uid}</code> to see all linked identifiers"
        )

    except Exception as e:
        conn.close()
        return f"❌ Link failed: {e}"


def get_linked_identifiers(device_id: int) -> List[Dict]:
    """Get all identifiers linked to a device"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT identifier_type, identifier_value, confidence, link_method, last_seen
        FROM device_identifiers
        WHERE device_id = ?
        ORDER BY identifier_type, last_seen DESC
    """, (device_id,))
    results = [{'type': r[0], 'value': r[1], 'confidence': r[2], 'method': r[3], 'last_seen': r[4]}
               for r in cursor.fetchall()]
    conn.close()
    return results


def handle_link_command(args: List[str]):
    """Manually link two devices/MACs to same logical device"""
    if len(args) < 2:
        send_telegram_message(
            "🔗 <b>Link Devices</b>\n\n"
            "Usage: /link &lt;uid1&gt; &lt;uid2&gt;\n\n"
            "Links two MACs to the same device.\n"
            "First device becomes primary.\n\n"
            "Examples:\n"
            "<code>/link 1a3a 5566</code>\n"
            "<code>/link iPhone broosie</code>"
        )
        return

    identifier1 = args[0]
    identifier2 = args[1]

    result = link_devices(identifier1, identifier2)
    send_telegram_message(result)


def handle_claim_command(args: List[str]):
    """Claim devices/networks for your profile"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Profile system not available")
        return

    from core.profile_linker import ProfileLinker
    from core.profile_manager import ProfileManager

    pl = ProfileLinker(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_telegram_message("❌ No profile. Create with /profile create")
        return

    profile_id = profile['id']

    if not args:
        # Show what's claimed
        devices = pl.get_profile_devices(profile_id)

        msg = f"👤 <b>{profile['username']}'s Claimed Devices</b>\n\n"

        if not devices:
            msg += "No devices claimed yet.\n\n"
        else:
            for d in devices:
                name = d.get('friendly_name') or d.get('custom_name') or d.get('hostname') or d.get('uid', '?')
                rel = d.get('relationship', 'owned')
                primary = " ⭐" if d.get('is_primary') else ""
                msg += f"• {name} [{rel}]{primary}\n"

        msg += "\n<b>Commands:</b>\n"
        msg += "/claim &lt;uid&gt; - Claim device\n"
        msg += "/claim &lt;uid&gt; -r borrowed - Set relationship\n"
        msg += "/claim &lt;uid&gt; -n \"My Phone\" - Set name\n"
        msg += "/claim &lt;uid&gt; -p - Set as primary\n"
        msg += "/unclaim &lt;uid&gt; - Remove claim\n\n"
        msg += "<i>Relationships: owned, borrowed, managed, monitored, target</i>"

        send_telegram_message(msg)
        return

    uid = args[0].upper()

    # Parse flags
    relationship = 'owned'
    friendly_name = None
    is_primary = False

    i = 1
    while i < len(args):
        # Accept both -- and — (emdash from Apple keyboards)
        arg = args[i].replace('—', '--')
        if arg in ['-r', '--rel'] and i + 1 < len(args):
            relationship = args[i + 1].lower()
            i += 2
        elif arg in ['-n', '--name'] and i + 1 < len(args):
            # Normalize Apple smart quotes to regular quotes, then strip
            friendly_name = args[i + 1].replace('"', '"').replace('"', '"').strip('"')
            i += 2
        elif arg in ['-p', '--primary']:
            is_primary = True
            i += 1
        else:
            i += 1

    # Find device by UID
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, uid FROM devices WHERE uid LIKE ?", (f"%{uid}%",))
    row = cursor.fetchone()
    conn.close()

    if not row:
        send_telegram_message(f"❌ Device not found: {uid}")
        return

    device_id = row[0]
    device_uid = row[1]

    if pl.link_device(profile_id, device_id, relationship=relationship,
                      is_primary=is_primary, friendly_name=friendly_name):

        # Auto-set classification ownership based on relationship
        ownership_map = {
            'owned': 'personal',
            'borrowed': 'friend',
            'managed': 'work',
            'monitored': 'unknown',
            'target': 'enemy'
        }
        ownership = ownership_map.get(relationship, 'unknown')

        cursor.execute("""
            UPDATE device_classifications
            SET ownership = ?, classified_by = 'user', is_locked = 1
            WHERE device_id = ?
        """, (ownership, device_id))
        conn.commit()
        conn.close()

        name_str = f' as "{friendly_name}"' if friendly_name else ""
        primary_str = " ⭐ (primary)" if is_primary else ""
        send_telegram_message(
            f"✅ Claimed [{device_uid[-4:]}]{name_str}\n"
            f"   Relationship: {relationship} → {ownership}{primary_str}"
        )
    else:
        conn.close()
        send_telegram_message("❌ Failed to claim device")


def handle_unclaim_command(args: List[str]):
    """Remove device from profile"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Profile system not available")
        return

    if not args:
        send_telegram_message("Usage: /unclaim <uid>")
        return

    from core.profile_linker import ProfileLinker
    from core.profile_manager import ProfileManager

    pl = ProfileLinker(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_telegram_message("❌ No profile")
        return

    uid = args[0].upper()

    # Find device
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM devices WHERE uid LIKE ?", (f"%{uid}%",))
    row = cursor.fetchone()
    conn.close()

    if not row:
        send_telegram_message(f"❌ Device not found: {uid}")
        return

    if pl.unlink_device(profile['id'], row[0]):
        send_telegram_message(f"✅ Unclaimed [{uid[-4:]}]")
    else:
        send_telegram_message("❌ Failed to unclaim")


def handle_network_command(args: List[str]):
    """
    Manage networks - /network add, list, trust, creds

    Usage:
        /network                     - List all networks
        /network <ssid>              - Show network details
        /network add <ssid> [pass] [-t trust] [-h] [-w]
        /network home <ssid>         - Mark as home network
        /network work <ssid>         - Mark as work network
        /network trust <ssid> [level] - Show/set trust level
        /network creds <ssid>        - Show saved password
        /network pass <ssid> <pass>  - Set password
        /network rm <ssid>           - Remove network
    """
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Profile system not available")
        return

    from core.profile_linker import ProfileLinker
    from core.profile_manager import ProfileManager

    pl = ProfileLinker(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_telegram_message("❌ No profile. Create with /profile create")
        return

    profile_id = profile['id']

    if not args:
        # List networks
        networks = pl.get_profile_networks(profile_id)

        msg = "🌐 <b>Your Networks</b>\n\n"

        if not networks:
            msg += "No networks saved.\n\n"
        else:
            for net in networks:
                trust = net.get('trust_level', 'unknown')
                trust_emoji = {'trusted': '🟢', 'home': '🏠', 'work': '🏢',
                              'public': '🟡', 'hostile': '🔴'}.get(trust, '⚪')
                home = " 🏠" if net.get('is_home_network') else ""
                work = " 🏢" if net.get('is_work_network') else ""
                ssid = net.get('ssid') or net.get('name')
                has_pass = " 🔐" if net.get('wifi_password') else ""
                msg += f"{trust_emoji} <b>{ssid}</b>{home}{work}{has_pass}\n"

        msg += "\n<b>Commands:</b>\n"
        msg += "/network status - Current network\n"
        msg += "/network add &lt;ssid&gt; [pass] -t trust\n"
        msg += "/network home &lt;ssid&gt; - Mark as home\n"
        msg += "/network work &lt;ssid&gt; - Mark as work\n"
        msg += "/network creds &lt;ssid&gt; - Show password\n"
        msg += "/network pass &lt;ssid&gt; &lt;pass&gt; - Set password\n"
        msg += "/network rm &lt;ssid&gt; - Remove\n\n"
        msg += "<i>Trust: trusted, home, work, public, hostile</i>"

        send_telegram_message(msg)
        return

    subcmd = args[0].lower()

    # Status - show current network and security context
    if subcmd == 'status':
        try:
            from core.network_security import NetworkSecurity
            ns = NetworkSecurity(DB_PATH)
            ctx = ns.get_security_context()

            if not ctx.ssid:
                send_telegram_message("📡 <b>Network Status</b>\n\n⚪ Not connected to WiFi")
                return

            trust_emoji = {
                'home': '🏠', 'work': '🏢', 'trusted': '🟢',
                'public': '🟡', 'hostile': '🔴', 'unknown': '⚪'
            }.get(ctx.trust_level.value, '⚪')

            msg = f"📡 <b>Network Status</b>\n\n"
            msg += f"{trust_emoji} <b>{ctx.ssid}</b>\n"
            msg += f"   Trust: {ctx.trust_level.value}\n"
            if ctx.bssid:
                msg += f"   BSSID: <code>{ctx.bssid}</code>\n"

            msg += "\n<b>Security Context:</b>\n"
            msg += f"   {'✅' if ctx.can_view_passwords else '🔒'} View passwords\n"
            msg += f"   {'✅' if ctx.can_generate_totp else '🔒'} Generate TOTP\n"
            msg += f"   {'✅' if ctx.can_view_wifi_creds else '🔒'} View WiFi creds\n"
            msg += f"   {'✅' if ctx.can_pentest else '🔒'} Pentesting\n"
            msg += f"   {'⚠️' if ctx.requires_auth else '✅'} Auth {'required' if ctx.requires_auth else 'not required'}\n"
            if ctx.stealth_mode:
                msg += f"   🥷 <b>STEALTH MODE ACTIVE</b>\n"

            if ctx.trust_level.value == 'unknown':
                msg += f"\n<i>Set trust: /network trust {ctx.ssid} &lt;level&gt;</i>"

            send_telegram_message(msg)
        except ImportError:
            send_telegram_message("❌ Network security module not available")
        except Exception as e:
            send_telegram_message(f"❌ Error: {e}")
        return

    # Quick location shortcuts: /network home <ssid> or /network work <ssid>
    if subcmd == 'home':
        if len(args) < 2:
            send_telegram_message("Usage: /network home <ssid>")
            return

        ssid = args[1]
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE networks SET is_home_network = 1, trust_level = 'home' WHERE ssid = ?", (ssid,))
        if cursor.rowcount == 0:
            conn.close()
            network_id = pl.create_network(name=ssid, ssid=ssid, trust_level='home', is_home=True)
            if network_id:
                pl.link_network(profile_id, network_id, relationship='owner')
            send_telegram_message(f"🏠 {ssid} set as home network")
        else:
            conn.commit()
            conn.close()
            send_telegram_message(f"🏠 {ssid} set as home network")
        return

    if subcmd == 'work':
        if len(args) < 2:
            send_telegram_message("Usage: /network work <ssid>")
            return

        ssid = args[1]
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE networks SET is_work_network = 1, trust_level = 'work' WHERE ssid = ?", (ssid,))
        if cursor.rowcount == 0:
            conn.close()
            network_id = pl.create_network(name=ssid, ssid=ssid, trust_level='work', is_work=True)
            if network_id:
                pl.link_network(profile_id, network_id, relationship='owner')
            send_telegram_message(f"🏢 {ssid} set as work network")
        else:
            conn.commit()
            conn.close()
            send_telegram_message(f"🏢 {ssid} set as work network")
        return

    if subcmd == 'add':
        if len(args) < 2:
            send_telegram_message("Usage: /network add <ssid> [password] [-t trust] [-h] [-w]")
            return

        ssid = args[1]
        password = None
        trust_level = 'unknown'
        is_home = False
        is_work = False

        # Parse remaining args
        i = 2
        while i < len(args):
            arg = args[i].replace('—', '--')
            if arg in ['-t', '--trust'] and i + 1 < len(args):
                trust_level = args[i + 1].lower()
                i += 2
            elif arg in ['-h', '--home']:
                is_home = True
                trust_level = 'home'
                i += 1
            elif arg in ['-w', '--work']:
                is_work = True
                trust_level = 'work'
                i += 1
            elif not arg.startswith('-') and password is None:
                # First non-flag arg after ssid is password
                password = args[i]
                i += 1
            else:
                i += 1

        network_id = pl.create_network(
            name=ssid, ssid=ssid, trust_level=trust_level,
            is_home=is_home, is_work=is_work
        )

        if network_id:
            pl.link_network(profile_id, network_id, relationship='owner')

            # Save password if provided
            if password:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                cursor.execute("UPDATE networks SET wifi_password = ? WHERE id = ?", (password, network_id))
                conn.commit()
                conn.close()

            home_str = " 🏠" if is_home else ""
            work_str = " 🏢" if is_work else ""
            pass_str = " 🔐" if password else ""
            send_telegram_message(f"✅ Added: {ssid}{home_str}{work_str}{pass_str}\n   Trust: {trust_level}")
        else:
            send_telegram_message("❌ Failed to add network")
        return

    if subcmd == 'trust':
        if len(args) < 2:
            send_telegram_message("Usage: /network trust <ssid> [level] or -t <level>\nLevels: trusted, home, work, public, hostile")
            return

        ssid = args[1]
        net = pl.get_network_by_ssid(ssid)
        if not net:
            send_telegram_message(f"❌ Network not found: {ssid}")
            return

        # Parse trust level - support both positional and -t flag
        trust_level = None
        i = 2
        while i < len(args):
            arg = args[i].replace('—', '--')
            if arg in ['-t', '--trust'] and i + 1 < len(args):
                trust_level = args[i + 1].lower()
                i += 2
            elif not arg.startswith('-'):
                trust_level = arg.lower()
                i += 1
            else:
                i += 1

        # If no level provided, show current trust
        if not trust_level:
            trust = net.get('trust_level', 'unknown')
            trust_emoji = {'trusted': '🟢', 'home': '🏠', 'work': '🏢',
                          'public': '🟡', 'hostile': '🔴'}.get(trust, '⚪')
            send_telegram_message(f"{trust_emoji} {ssid} trust: {trust}")
            return

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE networks SET trust_level = ? WHERE ssid = ?", (trust_level, ssid))
        conn.commit()
        conn.close()

        trust_emoji = {'trusted': '🟢', 'home': '🏠', 'work': '🏢',
                      'public': '🟡', 'hostile': '🔴'}.get(trust_level, '⚪')
        send_telegram_message(f"{trust_emoji} {ssid} trust → {trust_level}")
        return

    if subcmd == 'creds':
        # Show saved password for network - SECURITY CHECK
        if not check_network_permission('view_wifi_creds'):
            return

        if len(args) < 2:
            send_telegram_message("Usage: /network creds <ssid>")
            return

        ssid = args[1]
        net = pl.get_network_by_ssid(ssid)
        if not net:
            send_telegram_message(f"❌ Network not found: {ssid}")
            return

        password = net.get('wifi_password')
        if password:
            send_telegram_message(f"🔐 <b>{ssid}</b>\nPassword: <tg-spoiler>{password}</tg-spoiler>")
        else:
            send_telegram_message(f"❌ No password saved for {ssid}\nUse /network pass {ssid} <password>")
        return

    if subcmd == 'pass':
        # Set password for network
        if len(args) < 3:
            send_telegram_message("Usage: /network pass <ssid> <password>")
            return

        ssid = args[1]
        password = ' '.join(args[2:])  # Allow spaces in password

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE networks SET wifi_password = ? WHERE ssid = ?", (password, ssid))

        if cursor.rowcount == 0:
            conn.close()
            network_id = pl.create_network(name=ssid, ssid=ssid, trust_level='unknown')
            if network_id:
                pl.link_network(profile_id, network_id, relationship='owner')
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                cursor.execute("UPDATE networks SET wifi_password = ? WHERE id = ?", (password, network_id))
                conn.commit()
                conn.close()
        else:
            conn.commit()
            conn.close()

        send_telegram_message(f"🔐 Password saved for {ssid}")
        return

    if subcmd == 'rm':
        if len(args) < 2:
            send_telegram_message("Usage: /network rm <ssid>")
            return

        ssid = args[1]
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM networks WHERE ssid = ?", (ssid,))
        if cursor.rowcount > 0:
            conn.commit()
            send_telegram_message(f"✅ Removed: {ssid}")
        else:
            send_telegram_message(f"❌ Network not found: {ssid}")
        conn.close()
        return

    # Default: assume it's an SSID - show details
    ssid = args[0]
    net = pl.get_network_by_ssid(ssid)

    if not net:
        send_telegram_message(f"❌ Network not found: {ssid}\nUse /network add {ssid} to add it")
        return

    trust_emoji = {'trusted': '🟢', 'home': '🏠', 'work': '🏢',
                  'public': '🟡', 'hostile': '🔴'}.get(net.get('trust_level', ''), '⚪')

    msg = f"🌐 <b>{net.get('ssid', net.get('name'))}</b>\n\n"
    msg += f"Trust: {trust_emoji} {net.get('trust_level', 'unknown')}\n"
    if net.get('is_home_network'):
        msg += "🏠 Home network\n"
    if net.get('is_work_network'):
        msg += "🏢 Work network\n"
    if net.get('bssid'):
        msg += f"BSSID: <code>{net['bssid']}</code>\n"
    if net.get('security_type'):
        msg += f"Security: {net['security_type']}\n"
    if net.get('wifi_password'):
        msg += f"Password: <tg-spoiler>{net['wifi_password']}</tg-spoiler>\n"

    msg += f"\n<code>{net['id']}</code>"
    send_telegram_message(msg)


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


def handle_account_command(args: List[str]):
    """Handle /account command - Account management for OPSEC liberation"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Account management not available")
        return

    from core.account_manager import AccountManager
    from core.profile_manager import ProfileManager

    am = AccountManager(DB_PATH)
    pm = ProfileManager(DB_PATH)

    # Get current profile (default to first)
    profile = pm.get_profile()
    if not profile:
        send_telegram_message("❌ No profile found. Create one with /profile create")
        return

    profile_id = profile['id']

    if not args:
        send_telegram_message(
            "💼 <b>Account Commands</b>\n\n"
            "<b>Manage:</b>\n"
            "/account add &lt;service&gt; - Add new account\n"
            "/account list [category] - List accounts\n"
            "/account show &lt;id&gt; - Show account details\n"
            "/account rm &lt;id&gt; - Remove account\n\n"
            "<b>TOTP (Authenticator):</b>\n"
            "/account totp set &lt;id&gt; &lt;secret&gt; - Store TOTP\n"
            "/account totp &lt;service&gt; - Get code(s)\n"
            "/account totp list - All TOTP accounts\n\n"
            "<b>Security:</b>\n"
            "/account secure &lt;id&gt; - Mark as secured (MFA on)\n"
            "/account breach &lt;id&gt; &lt;source&gt; - Mark as breached\n\n"
            "<b>Migration:</b>\n"
            "/account migrate &lt;id&gt; &lt;status&gt; - Update migration\n"
            "/account trackers - Show corporate trackers\n"
            "/account liberation - Liberation progress\n\n"
            "<i>Flags: -u username, -e email, -c category, -l label</i>"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'add':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /account add &lt;service&gt; [-u username] [-e email] [-c category] [-l label]")
            return

        service = args[1]
        username = None
        email = None
        category = None
        label = None

        # Parse flags
        i = 2
        while i < len(args):
            if args[i] == '-u' and i + 1 < len(args):
                username = args[i + 1]
                i += 2
            elif args[i] == '-e' and i + 1 < len(args):
                email = args[i + 1]
                i += 2
            elif args[i] == '-c' and i + 1 < len(args):
                category = args[i + 1]
                i += 2
            elif args[i] == '-l' and i + 1 < len(args):
                label = args[i + 1]
                i += 2
            else:
                i += 1

        account_id = am.create_account(
            profile_id=profile_id,
            service=service,
            username=username,
            email=email,
            service_category=category,
            label=label
        )

        if account_id:
            account = am.get_account(account_id)
            send_telegram_message(f"✅ Account added!\n\n{am.format_account(account, verbose=True)}")
        else:
            send_telegram_message("❌ Failed to add account")

    elif subcommand == 'totp':
        # TOTP Authenticator subcommands
        if len(args) < 2:
            send_telegram_message(
                "🔐 <b>TOTP Authenticator</b>\n\n"
                "/account totp set &lt;id&gt; &lt;secret&gt; - Store TOTP secret\n"
                "/account totp &lt;service&gt; - Get code for service\n"
                "/account totp list - List all TOTP accounts\n"
                "/account totp rm &lt;id&gt; - Remove TOTP from account"
            )
            return

        totp_cmd = args[1].lower()

        if totp_cmd == 'set':
            if len(args) < 4:
                send_telegram_message("❌ Usage: /account totp set &lt;account_id&gt; &lt;secret&gt;")
                return

            account_id = args[2]
            secret = args[3].upper().replace(' ', '')  # Clean up secret

            # Find account (support partial ID match)
            account = am.get_account(account_id)
            if not account:
                # Try finding by service name
                accounts = am.get_accounts_for_profile(profile_id)
                for acc in accounts:
                    if acc['id'].endswith(account_id) or acc['service'].lower() == account_id.lower():
                        account = acc
                        account_id = acc['id']
                        break

            if not account:
                send_telegram_message(f"❌ Account not found: {account_id}")
                return

            if am.set_totp_secret(account_id, secret):
                send_telegram_message(
                    f"✅ TOTP added to {account['service']}!\n\n"
                    f"Use /account totp {account['service']} to get codes"
                )
            else:
                send_telegram_message("❌ Invalid TOTP secret")

        elif totp_cmd == 'list':
            totp_accounts = am.get_all_totp_accounts(profile_id)
            if not totp_accounts:
                send_telegram_message("📭 No TOTP accounts. Add with /account totp set &lt;id&gt; &lt;secret&gt;")
                return

            message = f"🔐 <b>TOTP Accounts</b> ({len(totp_accounts)})\n\n"
            for acc in totp_accounts:
                label_str = f" ({acc['label']})" if acc.get('label') else ""
                user_str = f" - {acc.get('username') or acc.get('email') or ''}"
                message += f"• {acc['service']}{label_str}{user_str}\n"
                message += f"  <code>{acc['id']}</code>\n"

            send_telegram_message(message)

        elif totp_cmd == 'rm':
            if len(args) < 3:
                send_telegram_message("❌ Usage: /account totp rm &lt;account_id&gt;")
                return

            account_id = args[2]
            if am.remove_totp_secret(account_id):
                send_telegram_message("✅ TOTP removed")
            else:
                send_telegram_message("❌ Failed to remove TOTP")

        else:
            # Assume it's a service name - get codes - SECURITY CHECK
            if not check_network_permission('generate_totp'):
                return

            service = totp_cmd
            codes = am.get_totp_codes_by_service(profile_id, service)

            if not codes:
                send_telegram_message(f"❌ No TOTP found for {service}")
                return

            message = f"🔐 <b>{service.title()} TOTP</b>\n\n"
            for code_data in codes:
                message += am.format_totp_code(code_data) + "\n\n"

            send_telegram_message(message)

    elif subcommand == 'list':
        category = args[1] if len(args) > 1 else None
        accounts = am.get_accounts_for_profile(profile_id, category=category)

        if not accounts:
            send_telegram_message("📭 No accounts found")
            return

        message = f"💼 <b>Accounts</b> ({len(accounts)})\n\n"
        for acc in accounts[:20]:  # Limit to 20
            message += am.format_account(acc) + "\n"

        if len(accounts) > 20:
            message += f"\n<i>...and {len(accounts) - 20} more</i>"

        send_telegram_message(message)

    elif subcommand == 'show':
        # Show account details - may contain sensitive info - SECURITY CHECK
        if not check_network_permission('view_passwords'):
            return

        if len(args) < 2:
            send_telegram_message("❌ Usage: /account show &lt;id&gt;")
            return

        account = am.get_account(args[1])
        if account:
            send_telegram_message(am.format_account(account, verbose=True))
        else:
            send_telegram_message(f"❌ Account not found: {args[1]}")

    elif subcommand == 'rm':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /account rm &lt;id&gt;")
            return

        if am.delete_account(args[1]):
            send_telegram_message(f"✅ Account deleted: {args[1]}")
        else:
            send_telegram_message(f"❌ Account not found: {args[1]}")

    elif subcommand == 'secure':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /account secure &lt;id&gt;")
            return

        if am.set_security_status(args[1], mfa_enabled=True, has_password=True):
            send_telegram_message(f"✅ Account marked as secured: {args[1]}")
        else:
            send_telegram_message(f"❌ Failed to update: {args[1]}")

    elif subcommand == 'breach':
        if len(args) < 3:
            send_telegram_message("❌ Usage: /account breach &lt;id&gt; &lt;source&gt;")
            return

        if am.mark_breach(args[1], args[2]):
            send_telegram_message(f"⚠️ Account marked as breached: {args[1]}\nSource: {args[2]}")
        else:
            send_telegram_message(f"❌ Failed to update: {args[1]}")

    elif subcommand == 'migrate':
        if len(args) < 3:
            send_telegram_message("❌ Usage: /account migrate &lt;id&gt; &lt;status&gt;\nStatuses: pending, exported, migrated, deleted")
            return

        if am.set_migration_status(args[1], args[2]):
            send_telegram_message(f"✅ Migration status updated: {args[1]} → {args[2].upper()}")
        else:
            send_telegram_message(f"❌ Invalid status or account: {args[1]}")

    elif subcommand == 'trackers':
        trackers = am.get_corporate_trackers(profile_id)
        if not trackers:
            send_telegram_message("🎉 No corporate trackers! You're liberated!")
            return

        message = f"👁️ <b>Corporate Trackers</b> ({len(trackers)})\n\n"
        for acc in trackers:
            message += am.format_account(acc) + "\n"
        send_telegram_message(message)

    elif subcommand == 'liberation':
        stats = am.get_liberation_stats(profile_id)
        send_telegram_message(am.format_liberation_stats(stats))

    else:
        send_telegram_message(f"❌ Unknown subcommand: {subcommand}")


def handle_game_command(args: List[str]):
    """Handle /game command - Gamification and progression"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Game system not available")
        return

    from core.game_engine import GameEngine
    from core.profile_manager import ProfileManager

    ge = GameEngine(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_telegram_message("❌ No profile found. Create one with /profile create")
        return

    profile_id = profile['id']

    if not args:
        # Show game profile
        game_profile = ge.get_or_create_game_profile(profile_id)
        send_telegram_message(ge.format_game_profile(game_profile))
        return

    subcommand = args[0].lower()

    if subcommand == 'checkin':
        streak, xp, is_record = ge.check_daily_streak(profile_id)
        message = f"✅ <b>Daily Check-in!</b>\n\n"
        message += f"🔥 Streak: {streak} days\n"
        message += f"⭐ XP earned: +{xp}\n"
        if is_record:
            message += f"\n🎉 <b>NEW RECORD!</b>"
        send_telegram_message(message)

    elif subcommand == 'stats':
        game_profile = ge.get_or_create_game_profile(profile_id)
        send_telegram_message(ge.format_game_profile(game_profile))

    elif subcommand == 'ranks':
        game_profile = ge.get_or_create_game_profile(profile_id)
        ge.update_ranks(profile_id)

        message = "🏆 <b>Your Ranks</b>\n\n"

        for threshold, name, emoji in ge.OPSEC_RANKS:
            current = '→ ' if game_profile['opsec_rank'] == name else '  '
            message += f"{current}{emoji} {name.replace('_', ' ').title()} ({threshold}+ pts)\n"

        message += "\n"
        for threshold, name, emoji in ge.HACKER_RANKS:
            current = '→ ' if game_profile['hacker_rank'] == name else '  '
            message += f"{current}{emoji} {name.replace('_', ' ').title()} ({threshold}+ pts)\n"

        send_telegram_message(message)

    elif subcommand == 'spells':
        # Show available spells (commands) and their XP
        message = "📜 <b>Spells (Commands)</b>\n\n"
        message += "<b>Reconnaissance (Air)</b>\n"
        message += "  /scan +5 XP\n"
        message += "  /devices +2 XP\n"
        message += "  /investigate +15 XP\n"
        message += "  /wifi scan +5 XP\n"
        message += "  /ble scan +5 XP\n"
        message += "  /zigbee scan +10 XP\n"
        message += "  /zwave scan +10 XP\n\n"
        message += "<b>Divination (Water)</b>\n"
        message += "  /gps +3 XP\n"
        message += "  /astro +5 XP\n"
        message += "  /morning +10 XP\n"
        message += "  /evening +10 XP\n\n"
        message += "<b>Protection (Fire)</b>\n"
        message += "  /stance +5 XP\n"
        message += "  /trust +8 XP\n"
        message += "  /block +10 XP\n\n"
        message += "<b>Transmutation (Earth)</b>\n"
        message += "  /classify +10 XP\n"
        message += "  /name +5 XP\n"
        message += "  /link +15 XP"
        send_telegram_message(message)

    elif subcommand == 'rituals':
        # Show active rituals (daemons)
        message = "🕯️ <b>Active Rituals (Daemons)</b>\n\n"
        rituals = ge.list_active_rituals()
        if rituals:
            for r in rituals:
                status_emoji = "🟢" if r.get("status") == "active" else "🔴"
                message += f"{status_emoji} <b>{r['ritual_name']}</b>\n"
                message += f"   Daemon: {r['daemon']}\n"
                message += f"   Purpose: {r['purpose']}\n\n"
        else:
            message += "No active rituals detected.\n\n"
        message += "<i>Rituals are background processes that maintain your security posture.</i>"
        send_telegram_message(message)

    elif subcommand == 'ceremonies':
        # Show available ceremonies
        message = "🎭 <b>Ceremonies (Multi-Device Sync)</b>\n\n"
        message += "<b>Available:</b>\n"
        message += "• <b>fleet_awakening</b> - All devices sync on Pi return\n"
        message += "• <b>coordinated_recon</b> - Multi-device simultaneous scan\n"
        message += "• <b>guardian_handoff</b> - Pi leaves, Potato takes over\n\n"
        message += "<i>Ceremonies require multiple NetPet devices working together.</i>\n"
        message += "Use /sync status to see connected nodes."
        send_telegram_message(message)

    else:
        send_telegram_message(
            "🎮 <b>Game Commands</b>\n\n"
            "/game - Show your game profile\n"
            "/game checkin - Daily check-in for XP\n"
            "/game stats - View detailed stats\n"
            "/game ranks - View rank progression\n"
            "/game spells - View commands & XP rewards\n"
            "/game rituals - View active daemons\n"
            "/game ceremonies - View multi-device ops"
        )


def handle_sync_command(args: List[str]):
    """Handle /sync command - Device synchronization"""
    try:
        from core.sync_coordinator import SyncCoordinator
        sc = SyncCoordinator("potato", DB_PATH)
    except ImportError:
        send_telegram_message("❌ Sync coordinator not available")
        return

    if not args:
        # Show sync status
        location = sc.detect_location()
        pending = sc.get_pending_sync()

        message = "🔄 <b>Sync Status</b>\n\n"
        message += f"📍 Location: {location}\n"
        message += f"📦 Pending packets: {len(pending)}\n\n"

        message += "<b>Nodes:</b>\n"
        for node_name in sc.NODES:
            status = sc.get_node_status(node_name)
            emoji = "🟢" if status.get("reachable") else "🔴"
            role = status.get("role", "unknown")
            message += f"{emoji} <b>{node_name}</b> ({role})\n"
            if status.get("reachable"):
                message += f"   IP: {status.get('tailscale_ip')}\n"

        send_telegram_message(message)
        return

    subcommand = args[0].lower()

    if subcommand == 'status':
        # Detailed status
        message = "🔄 <b>Sync Details</b>\n\n"
        for node_name in sc.NODES:
            status = sc.get_node_status(node_name)
            message += f"<b>{node_name}</b>\n"
            message += f"  Hostname: {status.get('hostname')}\n"
            message += f"  Role: {status.get('role')}\n"
            message += f"  Reachable: {'✅' if status.get('reachable') else '❌'}\n"
            message += f"  Capabilities: {', '.join(status.get('capabilities', []))}\n\n"
        send_telegram_message(message)

    elif subcommand == 'push':
        # Push pending data to master
        result = sc.home_return_sync()
        send_telegram_message(f"🔄 {result.get('message', 'Sync attempted')}")

    elif subcommand == 'queue':
        # Show pending queue
        pending = sc.get_pending_sync()
        if not pending:
            send_telegram_message("📦 No pending sync packets")
            return

        message = f"📦 <b>Pending Sync ({len(pending)} packets)</b>\n\n"
        for i, p in enumerate(pending[:10]):  # Show first 10
            message += f"{i+1}. {p.get('packet_type')} → {p.get('target_node')}\n"
        if len(pending) > 10:
            message += f"\n... and {len(pending) - 10} more"
        send_telegram_message(message)

    else:
        send_telegram_message(
            "🔄 <b>Sync Commands</b>\n\n"
            "/sync - Show sync status\n"
            "/sync status - Detailed node status\n"
            "/sync push - Push pending data\n"
            "/sync queue - Show pending packets"
        )


def handle_ceremony_command(args: List[str]):
    """Handle /ceremony command - Multi-device operations"""
    try:
        from core.sync_coordinator import SyncCoordinator
        from core.game_engine import GameEngine
        sc = SyncCoordinator("potato", DB_PATH)
        ge = GameEngine(DB_PATH)
    except ImportError:
        send_telegram_message("❌ Ceremony system not available")
        return

    if not args:
        send_telegram_message(
            "🎭 <b>Ceremonies</b>\n\n"
            "Multi-device synchronized operations.\n\n"
            "/ceremony list - Available ceremonies\n"
            "/ceremony start <name> - Start a ceremony\n"
            "/ceremony status - Current ceremony status"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'list':
        message = "🎭 <b>Available Ceremonies</b>\n\n"
        message += "• <b>fleet_awakening</b>\n"
        message += "  All devices sync when Pi returns home\n\n"
        message += "• <b>coordinated_recon</b>\n"
        message += "  Multi-device simultaneous scan\n\n"
        message += "• <b>guardian_handoff</b>\n"
        message += "  Pi leaves, Potato takes over Pi-hole\n"
        send_telegram_message(message)

    elif subcommand == 'start' and len(args) > 1:
        ceremony_name = args[1].lower()

        # Check which nodes are available
        available = [n for n in sc.NODES if sc.is_node_reachable(n)]

        if len(available) < 2:
            send_telegram_message(
                f"❌ Ceremonies require 2+ nodes.\n"
                f"Currently available: {', '.join(available) or 'none'}"
            )
            return

        # Start ceremony
        session = ge.start_ceremony(ceremony_name, "potato", available)
        result = sc.broadcast_ceremony_start(ceremony_name, available)

        message = f"🎭 <b>Ceremony Started: {ceremony_name}</b>\n\n"
        message += f"Participants: {', '.join(available)}\n"
        message += f"Status: {session.status}\n\n"
        for node, status in result.items():
            message += f"  {node}: {status}\n"
        send_telegram_message(message)

    elif subcommand == 'status':
        send_telegram_message("🎭 No active ceremony. Use /ceremony start <name>")

    else:
        send_telegram_message(
            "🎭 <b>Ceremony Commands</b>\n\n"
            "/ceremony list - Available ceremonies\n"
            "/ceremony start <name> - Start a ceremony\n"
            "/ceremony status - Current ceremony status"
        )


def handle_auth_command(args: List[str]):
    """Handle /auth command - Authentication management"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Auth system not available")
        return

    from core.auth_manager import AuthManager
    from core.profile_manager import ProfileManager

    am = AuthManager(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_telegram_message("❌ No profile found. Create one with /profile create")
        return

    profile_id = profile['id']
    # Get telegram_id from environment or use profile_id as fallback
    telegram_id = int(os.environ.get('TELEGRAM_USER_ID', profile_id))

    if not args:
        # Show auth status
        status = am.format_session_status(telegram_id)
        totp_status = "✅ Enabled" if profile.get('totp_enabled') else "❌ Not set up"

        send_telegram_message(
            f"🔐 <b>Authentication</b>\n\n"
            f"Status: {status}\n"
            f"TOTP: {totp_status}\n\n"
            f"<b>Commands:</b>\n"
            f"/auth setup - Set up TOTP\n"
            f"/auth verify &lt;code&gt; - Authenticate\n"
            f"/auth logout - End session\n"
            f"/auth code - Show current TOTP (testing)"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'setup':
        secret, uri = am.setup_totp(profile_id)
        if secret:
            send_telegram_message(
                f"🔑 <b>TOTP Setup</b>\n\n"
                f"Secret: <code>{secret}</code>\n\n"
                f"Add to your authenticator app, then:\n"
                f"/auth enable &lt;code&gt; to activate\n\n"
                f"<i>Or scan: {uri}</i>"
            )
        else:
            send_telegram_message("❌ Failed to set up TOTP")

    elif subcommand == 'enable':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /auth enable <code>")
            return

        code = args[1]
        if am.enable_totp(profile_id, code):
            # Auto-create session on enable
            timeout = am.get_preference(profile_id, 'auth_timeout_minutes', 30)
            am.create_session(profile_id, telegram_id, 'totp', timeout)
            send_telegram_message(
                f"✅ TOTP enabled!\n\n"
                f"You're now authenticated for {timeout} minutes."
            )
        else:
            send_telegram_message("❌ Invalid code. Try again.")

    elif subcommand == 'verify':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /auth verify <code>")
            return

        code = args[1]
        if am.verify_totp(profile_id, code):
            timeout = am.get_preference(profile_id, 'auth_timeout_minutes', 30)
            am.create_session(profile_id, telegram_id, 'totp', timeout)
            send_telegram_message(f"✅ Authenticated for {timeout} minutes")
        else:
            send_telegram_message("❌ Invalid code")

    elif subcommand == 'logout':
        am.end_session(telegram_id)
        send_telegram_message("🔒 Logged out")

    elif subcommand == 'code':
        # For testing - show current TOTP code
        code = am.get_current_totp(profile_id)
        if code:
            send_telegram_message(f"🔢 Current TOTP: <code>{code}</code>")
        else:
            send_telegram_message("❌ TOTP not set up. Use /auth setup")

    elif subcommand == 'status':
        send_telegram_message(am.format_session_status(telegram_id))

    else:
        send_telegram_message(f"❌ Unknown subcommand: {subcommand}")


def handle_prefs_command(args: List[str]):
    """Handle /prefs command - User preferences"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Preferences not available")
        return

    from core.auth_manager import AuthManager
    from core.profile_manager import ProfileManager

    am = AuthManager(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_telegram_message("❌ No profile found")
        return

    profile_id = profile['id']

    if not args:
        prefs = am.get_all_preferences(profile_id)

        message = "⚙️ <b>Your Preferences</b>\n\n"

        # Group by category
        security = {k: v for k, v in prefs.items() if 'auth' in k or 'require' in k}
        display = {k: v for k, v in prefs.items() if k in ['show_zodiac', 'compact_mode']}
        notify = {k: v for k, v in prefs.items() if 'notify' in k}

        if security:
            message += "<b>🔐 Security:</b>\n"
            for k, v in security.items():
                emoji = '✅' if v else '❌'
                name = k.replace('_', ' ').title()
                message += f"  {emoji} {name}\n"

        if display:
            message += "\n<b>📱 Display:</b>\n"
            for k, v in display.items():
                emoji = '✅' if v else '❌'
                name = k.replace('_', ' ').title()
                message += f"  {emoji} {name}\n"

        if notify:
            message += "\n<b>🔔 Notifications:</b>\n"
            for k, v in notify.items():
                emoji = '✅' if v else '❌'
                name = k.replace('_', ' ').title()
                message += f"  {emoji} {name}\n"

        message += "\n<i>/prefs set &lt;key&gt; &lt;value&gt; to change</i>"
        send_telegram_message(message)
        return

    if args[0].lower() == 'set' and len(args) >= 3:
        key = args[1]
        value = args[2].lower()

        # Detect type
        if value in ('true', 'false', 'yes', 'no', 'on', 'off'):
            ptype = 'bool'
            value = value in ('true', 'yes', 'on')
        elif value.isdigit():
            ptype = 'int'
            value = int(value)
        else:
            ptype = 'string'

        am.set_preference(profile_id, key, value, ptype)
        send_telegram_message(f"✅ Set {key} = {value}")
    else:
        send_telegram_message(
            "⚙️ <b>Preferences</b>\n\n"
            "/prefs - View all preferences\n"
            "/prefs set &lt;key&gt; &lt;value&gt; - Change a preference\n\n"
            "<b>Keys:</b>\n"
            "• auth_timeout_minutes (default: 30)\n"
            "• require_auth_for_passwords (true/false)\n"
            "• require_auth_for_accounts (true/false)\n"
            "• require_auth_for_delete (true/false)\n"
            "• show_zodiac (true/false)\n"
            "• compact_mode (true/false)\n"
            "• notify_new_devices (true/false)\n"
            "• notify_breach_alerts (true/false)"
        )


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
    elif command == '/health':
        handle_health_command()
    elif command == '/hardware':
        handle_hardware_command(args)
    elif command == '/settings':
        handle_settings_command(args)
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
    elif command == '/zigbee':
        handle_zigbee_command(args)
    elif command == '/zwave':
        handle_zwave_command(args)
    elif command == '/rf':
        handle_rf_command(args)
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
    elif command == '/friend':
        handle_friend_command(args)
    elif command == '/enemy':
        handle_enemy_command(args)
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
    elif command == '/claim':
        handle_claim_command(args)
    elif command == '/unclaim':
        handle_unclaim_command(args)
    elif command == '/network':
        handle_network_command(args)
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
    elif command == '/account':
        handle_account_command(args)
    elif command == '/game':
        handle_game_command(args)
    elif command == '/auth':
        handle_auth_command(args)
    elif command == '/prefs':
        handle_prefs_command(args)
    elif command == '/totp':
        # Shortcut for /account totp
        handle_account_command(['totp'] + args)
    elif command == '/sync':
        handle_sync_command(args)
    elif command == '/ceremony':
        handle_ceremony_command(args)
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