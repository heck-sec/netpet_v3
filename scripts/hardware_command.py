"""
NetPet /hardware command - Show detected hardware and protocol status

Usage:
    /hardware              → Show all hardware on current device (hint: use /hardware online for all)
    /hardware fleet        → Show NetPet devices (Potato, Spud, Zero)
    /hardware online       → Show all active hardware across all online NetPet devices
    /hardware offline      → Show hardware that was connected but now inactive
    /hardware all          → Show ALL hardware ever connected
    /hardware <device>     → Show hardware on specific NetPet (potato, spud, zero)
    /hardware <uid>        → Show hardware by 4-char UID
    /hardware <type>       → Filter by protocol (wifi, ble, zigbee, zwave, gps, subghz, audio)
"""

import subprocess
import sqlite3
from typing import List, Callable, Optional, Dict

DB_PATH = '/opt/netpet/db/grimoire.db'

# Archetype emojis
ARCHETYPE_EMOJI = {
    'sprite': '✨',
    'scout': '🔭',
    'core': '🏛️',
    'guardian': '🛡️',
    'sentinel': '👁️'
}

# Protocol emojis
PROTOCOL_EMOJI = {
    'wifi': '📶',
    'ble': '📱',
    'zigbee': '🐝',
    'zwave': '🌊',
    'gps': '🛰️',
    'subghz': '📻',
    'audio': '🎤',
    'ir': '🔴',
    'sdr': '📡',
    'other': '🔧'
}

# Status indicators
STATUS_EMOJI = {
    'active': '🟢',
    'offline': '🔴',
    'maintenance': '🟡',
    'mobile': '🚗',
    'error': '❌',
    'disconnected': '⚪'
}

# Valid protocol types for filtering
VALID_PROTOCOLS = {'wifi', 'ble', 'zigbee', 'zwave', 'gps', 'subghz', 'audio', 'ir', 'sdr'}


def get_fleet_status(db_path: str = DB_PATH) -> List[Dict]:
    """Get all NetPet devices from database"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT device_id, nickname, archetype, class, mode, status,
               hardware_short, ram_mb, local_ip, tailscale_ip,
               capabilities, is_master
        FROM netpet_nodes
        ORDER BY
            CASE archetype
                WHEN 'sentinel' THEN 1
                WHEN 'guardian' THEN 2
                WHEN 'core' THEN 3
                WHEN 'scout' THEN 4
                WHEN 'sprite' THEN 5
            END
    """)

    nodes = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return nodes


def get_device_hardware(device_id: str, db_path: str = DB_PATH) -> List[Dict]:
    """Get hardware attached to a specific NetPet device"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT usb_id, name, short_name, protocol, port, interface_name, status, capabilities
        FROM netpet_hardware
        WHERE device_id = ?
        ORDER BY protocol, name
    """, (device_id,))

    hardware = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return hardware


def get_device_by_nickname(nickname: str, db_path: str = DB_PATH) -> Optional[Dict]:
    """Find a NetPet device by nickname (case-insensitive)"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM netpet_nodes
        WHERE LOWER(nickname) = LOWER(?)
    """, (nickname,))

    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def format_fleet_summary(nodes: List[Dict]) -> str:
    """Format fleet overview"""
    msg = "<b>🤖 NetPet Fleet</b>\n\n"

    for node in nodes:
        emoji = ARCHETYPE_EMOJI.get(node['archetype'], '❓')
        status = STATUS_EMOJI.get(node['status'], '❓')
        master = " 👑" if node.get('is_master') else ""
        mode_str = f" [{node['mode']}]" if node['mode'] != 'normal' else ""

        msg += f"{emoji} <b>{node['nickname']}</b>{master}\n"
        msg += f"   {node['archetype'].title()} · {node['class']}{mode_str}\n"
        msg += f"   {status} {node['status']} · {node['hardware_short']}\n"
        if node['local_ip']:
            msg += f"   📍 {node['local_ip']}\n"
        msg += "\n"

    return msg


def format_device_hardware(device: Dict, hardware: List[Dict]) -> str:
    """Format hardware list for a specific device"""
    emoji = ARCHETYPE_EMOJI.get(device['archetype'], '❓')
    status = STATUS_EMOJI.get(device['status'], '❓')

    msg = f"{emoji} <b>{device['nickname']}</b> Hardware\n"
    msg += f"{status} {device['status']} · {device['hardware_short']}\n\n"

    if not hardware:
        msg += "<i>No hardware registered</i>\n"
        return msg

    # Group by protocol
    by_protocol = {}
    for hw in hardware:
        proto = hw['protocol'] or 'other'
        if proto not in by_protocol:
            by_protocol[proto] = []
        by_protocol[proto].append(hw)

    for proto, items in by_protocol.items():
        proto_emoji = PROTOCOL_EMOJI.get(proto, '🔧')
        msg += f"<b>{proto_emoji} {proto.upper()}</b>\n"

        for hw in items:
            hw_status = STATUS_EMOJI.get(hw['status'], '⚪')
            iface = f" <code>{hw['interface_name']}</code>" if hw['interface_name'] else ""
            port = f" ({hw['port']})" if hw['port'] else ""
            msg += f"  {hw_status} {hw['short_name'] or hw['name']}{iface}{port}\n"
        msg += "\n"

    return msg


def get_all_hardware(status_filter: str = None, db_path: str = DB_PATH) -> List[Dict]:
    """Get all hardware across all devices, optionally filtered by status."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    if status_filter:
        cursor.execute("""
            SELECT h.*, n.nickname as device_nickname, n.status as device_status
            FROM netpet_hardware h
            JOIN netpet_nodes n ON h.device_id = n.device_id
            WHERE h.status = ?
            ORDER BY n.nickname, h.protocol, h.name
        """, (status_filter,))
    else:
        cursor.execute("""
            SELECT h.*, n.nickname as device_nickname, n.status as device_status
            FROM netpet_hardware h
            JOIN netpet_nodes n ON h.device_id = n.device_id
            ORDER BY n.nickname, h.protocol, h.name
        """)

    hardware = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return hardware


def get_hardware_by_uid(uid: str, db_path: str = DB_PATH) -> Optional[Dict]:
    """Find hardware by 4-char UID (last 4 of USB ID)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # UID is last 4 chars of usb_id (e.g., "0604" from "2357:0604")
    cursor.execute("""
        SELECT h.*, n.nickname as device_nickname
        FROM netpet_hardware h
        JOIN netpet_nodes n ON h.device_id = n.device_id
        WHERE SUBSTR(REPLACE(h.usb_id, ':', ''), -4) = UPPER(?)
    """, (uid,))

    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def format_all_hardware(hardware: List[Dict], title: str) -> str:
    """Format hardware list across multiple devices."""
    if not hardware:
        return f"<b>{title}</b>\n\n<i>No hardware found</i>"

    msg = f"<b>{title}</b>\n\n"

    # Group by device
    by_device = {}
    for hw in hardware:
        dev = hw.get('device_nickname', 'Unknown')
        if dev not in by_device:
            by_device[dev] = []
        by_device[dev].append(hw)

    for device_name, items in by_device.items():
        msg += f"<b>📦 {device_name}</b>\n"
        for hw in items:
            proto_emoji = PROTOCOL_EMOJI.get(hw['protocol'], '🔧')
            status_emoji = STATUS_EMOJI.get(hw['status'], '⚪')
            iface = f" <code>{hw['interface_name']}</code>" if hw.get('interface_name') else ""
            uid = hw['usb_id'].replace(':', '')[-4:].upper() if hw.get('usb_id') else ""
            uid_str = f" [{uid}]" if uid else ""
            msg += f"  {status_emoji} {proto_emoji} {hw['short_name'] or hw['name']}{uid_str}{iface}\n"
        msg += "\n"

    return msg


def handle_hardware_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /hardware command"""

    # Parse arguments
    filter_arg = args[0].lower() if args else None

    # === FLEET: Show NetPet devices themselves ===
    if filter_arg == 'fleet':
        nodes = get_fleet_status()
        msg = format_fleet_summary(nodes)

        total_hw = 0
        for node in nodes:
            hw = get_device_hardware(node['device_id'])
            total_hw += len(hw)

        msg += f"<i>📦 {len(nodes)} devices · {total_hw} hardware attached</i>"
        send_msg(msg)
        return

    # === ONLINE: All active hardware across all online devices ===
    if filter_arg == 'online':
        hardware = get_all_hardware(status_filter='active')
        msg = format_all_hardware(hardware, "🟢 Online Hardware")
        msg += f"\n<i>{len(hardware)} active hardware items</i>"
        send_msg(msg)
        return

    # === OFFLINE: Hardware that's disconnected ===
    if filter_arg == 'offline':
        hardware = get_all_hardware(status_filter='disconnected')
        msg = format_all_hardware(hardware, "⚪ Offline Hardware")
        if not hardware:
            msg = "<b>⚪ Offline Hardware</b>\n\n<i>No disconnected hardware tracked</i>"
        send_msg(msg)
        return

    # === ALL: Everything ever connected ===
    if filter_arg == 'all':
        hardware = get_all_hardware()
        msg = format_all_hardware(hardware, "📦 All Hardware")
        msg += f"\n<i>{len(hardware)} total hardware items</i>"
        send_msg(msg)
        return

    # === Check if it's a device nickname ===
    if filter_arg:
        device = get_device_by_nickname(filter_arg)
        if device:
            hardware = get_device_hardware(device['device_id'])
            msg = format_device_hardware(device, hardware)
            send_msg(msg)
            return

    # === Check if it's a 4-char UID ===
    if filter_arg and len(filter_arg) == 4:
        hw = get_hardware_by_uid(filter_arg)
        if hw:
            proto_emoji = PROTOCOL_EMOJI.get(hw['protocol'], '🔧')
            status_emoji = STATUS_EMOJI.get(hw['status'], '⚪')
            msg = f"<b>{proto_emoji} {hw['name']}</b>\n\n"
            msg += f"Status: {status_emoji} {hw['status']}\n"
            msg += f"USB ID: <code>{hw['usb_id']}</code>\n"
            msg += f"Device: {hw.get('device_nickname', 'Unknown')}\n"
            if hw.get('interface_name'):
                msg += f"Interface: <code>{hw['interface_name']}</code>\n"
            if hw.get('port'):
                msg += f"Port: <code>{hw['port']}</code>\n"
            if hw.get('capabilities'):
                msg += f"Capabilities: {hw['capabilities']}\n"
            send_msg(msg)
            return

    # === Check if it's a protocol type ===
    if filter_arg and filter_arg in VALID_PROTOCOLS:
        hardware = get_all_hardware()
        filtered = [h for h in hardware if h['protocol'] == filter_arg]
        proto_emoji = PROTOCOL_EMOJI.get(filter_arg, '🔧')
        msg = format_all_hardware(filtered, f"{proto_emoji} {filter_arg.upper()} Hardware")
        send_msg(msg)
        return

    # === DEFAULT: Show current device hardware with hint ===
    device = get_device_by_nickname('potato')
    if not device:
        nodes = get_fleet_status()
        device = next((n for n in nodes if n['archetype'] == 'core'), None)

    if not device:
        send_msg("❌ No NetPet devices registered. Run setup first.")
        return

    hardware = get_device_hardware(device['device_id'])
    msg = format_device_hardware(device, hardware)

    # Live USB check
    msg += "<b>🔍 Live Check</b>\n"
    try:
        result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
        usb_lines = [l for l in result.stdout.strip().split('\n') if l and 'hub' not in l.lower()]
        msg += f"  USB devices: {len(usb_lines)} connected\n"
    except:
        pass

    try:
        result = subprocess.run(['ip', 'link'], capture_output=True, text=True, timeout=5)
        wlan_count = result.stdout.count('wl')
        hci_count = result.stdout.count('hci')
        msg += f"  WiFi interfaces: {wlan_count}\n"
    except:
        pass

    msg += "\n<i>💡 /hardware online - see all active hardware</i>"
    send_msg(msg)

