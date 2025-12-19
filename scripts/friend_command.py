"""
Friend Command Handler - Unified friend management

Software Friends: Network devices marked as trusted (device_relationships)
Hardware Friends: USB devices like Flipper/Bruce (friends table + device_anchors)

Usage:
    /friend                     - Show all friends
    /friend add <uid> [name]    - Add network device as friend
    /friend rm <uid>            - Remove network friend
    /friend scan                - Scan for USB hardware friends
    /friend pair                - Pair all detected hardware friends
    /friend hw                  - List hardware friends only
"""
import sqlite3
from typing import List, Dict

DB_PATH = "/opt/netpet/db/grimoire.db"

def handle_friend_command(args: List[str], send_message, resolve_device, get_db) -> None:
    """
    Main /friend command handler.
    
    Args:
        args: Command arguments
        send_message: Function to send Telegram message
        resolve_device: Function to resolve device from UID/MAC
        get_db: Function to get DB connection
    """
    if not args:
        # Show all friends (both software and hardware)
        _show_all_friends(send_message, get_db)
        return
    
    subcommand = args[0].lower()
    
    if subcommand == 'add':
        _add_software_friend(args[1:], send_message, resolve_device, get_db)
    elif subcommand == 'rm' or subcommand == 'remove':
        _remove_software_friend(args[1:], send_message, resolve_device, get_db)
    elif subcommand == 'list':
        _show_all_friends(send_message, get_db)
    elif subcommand == 'scan':
        _scan_hardware_friends(send_message)
    elif subcommand == 'pair':
        _pair_hardware_friends(args[1:], send_message)
    elif subcommand == 'hw' or subcommand == 'hardware':
        _show_hardware_friends(send_message)
    elif subcommand == 'status' or subcommand == 's':
        _live_friend_status(send_message, get_db)
    elif subcommand == 'emoji':
        _set_friend_emoji(args[1:], send_message, get_db)
    else:
        send_message(
            "❌ Unknown subcommand\n\n"
            "<b>Usage:</b>\n"
            "<code>/friend</code> - Show all friends\n"
            "<code>/friend status</code> - Live detection (USB/BLE/WiFi)\n"
            "<code>/friend add uid [name]</code> - Add network friend\n"
            "<code>/friend rm uid</code> - Remove friend\n"
            "<code>/friend scan</code> - Scan USB for hardware\n"
            "<code>/friend pair</code> - Pair detected hardware\n"
            "<code>/friend hw</code> - List hardware friends\n"
            "<code>/friend emoji uid 🎯</code> - Set custom emoji"
        )


def _show_all_friends(send_message, get_db) -> None:
    """Show both software and hardware friends"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Software friends (network devices)
    cursor.execute("""
        SELECT d.uid, d.mac, dd.custom_name, dr.friendly_name, d.vendor, d.last_seen
        FROM devices d
        JOIN device_relationships dr ON d.id = dr.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE dr.relationship = 'friend'
        ORDER BY dr.set_at DESC
    """)
    soft_friends = cursor.fetchall()
    
    # Hardware friends (USB devices)
    cursor.execute("""
        SELECT f.friend_type, a.friendly_name, a.emoji, a.uid, f.is_connected, f.last_activity
        FROM friends f
        JOIN device_anchors a ON f.anchor_id = a.id
        ORDER BY f.last_activity DESC
    """)
    hw_friends = cursor.fetchall()
    conn.close()
    
    if not soft_friends and not hw_friends:
        send_message(
            "No friends yet!\n\n"
            "<b>Add a network friend:</b>\n"
            "<code>/friend add &lt;uid&gt; [name]</code>\n\n"
            "<b>Scan for hardware friends:</b>\n"
            "<code>/friend scan</code>"
        )
        return
    
    message = "🤝 <b>Friends</b>\n\n"
    
    # Hardware friends section
    if hw_friends:
        message += "⚡ <b>Hardware</b>\n"
        for f in hw_friends:
            ftype, name, emoji, uid, connected, last_seen = f
            status = "🟢" if connected else "⚪"
            message += f"{emoji or '🔧'} {name or ftype.title()} [{uid}] {status}\n"
        message += "\n"
    
    # Software friends section
    if soft_friends:
        message += "🌐 <b>Network</b>\n"
        for f in soft_friends:
            uid = f[0] or f[1][-4:].upper()
            name = f[3] or f[2] or "Unnamed"
            vendor = f[4] or "Unknown"
            message += f"• {name} [{uid}]\n  {vendor}\n"
    
    send_message(message)


def _scan_hardware_friends(send_message) -> None:
    """Scan USB for potential hardware friends"""
    try:
        from core.identity.usb_identity import USBIdentity

        devices = USBIdentity.scan_all()
        friends = [d for d in devices if d.get('is_friend')]

        if not friends:
            send_message(
                "🔍 No hardware friends detected\n\n"
                "Connect Flipper Zero, Bruce, or other supported devices and try again."
            )
            return

        message = f"🔍 <b>Found {len(friends)} Hardware Friend(s)</b>\n\n"
        for f in friends:
            emoji = f.get('emoji', '🔧')
            name = f.get('name', f.get('type', 'Unknown'))
            serial = f.get('serial', 'No serial')
            message += f"{emoji} <b>{name}</b>\n"
            message += f"   Serial: <code>{serial}</code>\n"
            message += f"   ID: {f['vendor_id']}:{f['product_id']}\n\n"

        message += "Use <code>/friend pair</code> to register them."
        send_message(message)

    except Exception as e:
        send_message(f"❌ Scan failed: {e}")


def _pair_hardware_friends(args: List[str], send_message) -> None:
    """Pair all detected USB hardware friends"""
    try:
        from core.identity.usb_identity import USBIdentity
        from core.friends.friend_manager import pair_friend, get_friends

        devices = USBIdentity.find_friends()

        if not devices:
            send_message("🔍 No hardware friends connected. Connect a device and try again.")
            return

        paired = []
        already = []
        failed = []

        for dev in devices:
            serial = dev.get('serial')
            if not serial:
                failed.append(f"{dev.get('name', 'Unknown')}: No serial number")
                continue

            result = pair_friend(
                usb_serial=serial,
                friend_type=dev.get('type', 'unknown'),
                usb_vendor_id=dev.get('vendor_id'),
                usb_product_id=dev.get('product_id'),
                friendly_name=dev.get('name'),
                emoji=dev.get('emoji'),
                profile_id=2  # Default profile
            )

            if result.get('status') == 'paired':
                paired.append(f"{dev.get('emoji', '🔧')} {result['name']} [{result['uid']}]")
            elif result.get('status') == 'already_paired':
                already.append(f"{dev.get('emoji', '🔧')} {dev.get('name')} [{result['uid']}]")
            else:
                failed.append(f"{dev.get('name', 'Unknown')}: {result.get('error', 'Unknown error')}")

        message = "🤝 <b>Friend Pairing Results</b>\n\n"

        if paired:
            message += "<b>✅ Newly Paired:</b>\n"
            for p in paired:
                message += f"  {p}\n"
            message += "\n"

        if already:
            message += "<b>📋 Already Paired:</b>\n"
            for a in already:
                message += f"  {a}\n"
            message += "\n"

        if failed:
            message += "<b>❌ Failed:</b>\n"
            for f in failed:
                message += f"  {f}\n"

        send_message(message)

    except Exception as e:
        send_message(f"❌ Pairing failed: {e}")


def _show_hardware_friends(send_message) -> None:
    """Show hardware friends only"""
    try:
        from core.friends.friend_manager import get_friends

        friends = get_friends()

        if not friends:
            send_message(
                "🔧 No hardware friends registered\n\n"
                "Use <code>/friend scan</code> to find connected devices\n"
                "Use <code>/friend pair</code> to register them"
            )
            return

        message = f"⚡ <b>Hardware Friends</b> ({len(friends)})\n\n"

        for f in friends:
            emoji = f.get('emoji', '🔧')
            name = f.get('friendly_name') or f.get('friend_type', 'Unknown').title()
            uid = f.get('uid', '????')
            status = "🟢 Connected" if f.get('is_connected') else "⚪ Disconnected"
            ftype = f.get('friend_type', 'unknown')

            message += f"{emoji} <b>{name}</b> [{uid}]\n"
            message += f"   Type: {ftype}\n"
            message += f"   Status: {status}\n"
            if f.get('capabilities'):
                import json
                caps = json.loads(f['capabilities']) if isinstance(f['capabilities'], str) else f['capabilities']
                message += f"   Capabilities: {', '.join(caps[:3])}{'...' if len(caps) > 3 else ''}\n"
            message += "\n"

        send_message(message)

    except Exception as e:
        send_message(f"❌ Error: {e}")


def _add_software_friend(args: List[str], send_message, resolve_device, get_db) -> None:
    """Add a network device as software friend"""
    if len(args) < 1:
        send_message("❌ Usage: <code>/friend add &lt;uid&gt; [name]</code>")
        return

    identifier = args[0]
    friendly_name = ' '.join(args[1:]) if len(args) > 1 else None

    device = resolve_device(identifier)
    if not device:
        send_message(f"❌ Device {identifier} not found")
        return

    device_id = device['id']
    mac = device['mac']
    uid = device.get('uid', mac[-4:].upper())

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO device_relationships (device_id, mac, relationship, confidence_bonus, pentest_allowed, alert_priority, friendly_name)
        VALUES (?, ?, 'friend', 0.10, 1, 'normal', ?)
        ON CONFLICT(device_id) DO UPDATE SET
            relationship = 'friend',
            confidence_bonus = 0.10,
            pentest_allowed = 1,
            friendly_name = COALESCE(?, device_relationships.friendly_name),
            set_at = CURRENT_TIMESTAMP
    """, (device_id, mac, friendly_name, friendly_name))

    conn.commit()
    conn.close()

    message = f"🤝 <b>Friend Added</b>\n\n"
    message += f"<b>Device:</b> {uid}\n"
    message += f"<b>MAC:</b> <code>{mac}</code>\n"
    if friendly_name:
        message += f"<b>Name:</b> {friendly_name}\n"
    message += f"\n✅ +10% confidence bonus\n✅ Pen-test allowed"

    send_message(message)


def _remove_software_friend(args: List[str], send_message, resolve_device, get_db) -> None:
    """Remove a network device from friends"""
    if len(args) < 1:
        send_message("❌ Usage: <code>/friend rm &lt;uid&gt;</code>")
        return

    identifier = args[0]
    device = resolve_device(identifier)
    if not device:
        send_message(f"❌ Device {identifier} not found")
        return

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM device_relationships WHERE device_id = ? AND relationship = 'friend'",
        (device['id'],)
    )
    deleted = cursor.rowcount
    conn.commit()
    conn.close()

    if deleted:
        send_message(f"✅ Removed {device.get('uid', 'device')} from friends")
    else:
        send_message(f"❌ {identifier} is not a friend")


def _live_friend_status(send_message, get_db) -> None:
    """
    Live multi-signal friend detection.
    Checks USB (primary), then BLE recent sightings, then WiFi scans.
    """
    import json
    from datetime import datetime, timedelta

    conn = get_db()
    cursor = conn.cursor()

    # Get all hardware friends with their identifiers
    cursor.execute("""
        SELECT f.id, f.friend_type, f.usb_serial, f.is_connected,
               a.friendly_name, a.emoji, a.uid,
               GROUP_CONCAT(fi.identifier_type || ':' || fi.identifier_value, '|') as identifiers
        FROM friends f
        JOIN device_anchors a ON f.anchor_id = a.id
        LEFT JOIN friend_identifiers fi ON fi.friend_id = f.id
        GROUP BY f.id
        ORDER BY a.friendly_name
    """)
    friends = cursor.fetchall()

    if not friends:
        send_message("🔧 No hardware friends registered.\nUse <code>/friend scan</code> → <code>/friend pair</code>")
        conn.close()
        return

    # Detect currently connected USB devices
    try:
        from core.identity.usb_identity import USBIdentity
        usb_devices = USBIdentity.find_friends()
        usb_serials = {d.get('serial') for d in usb_devices if d.get('serial')}
    except Exception:
        usb_serials = set()

    # Get recent BLE sightings (last 5 minutes)
    five_min_ago = (datetime.now() - timedelta(minutes=5)).isoformat()
    cursor.execute("""
        SELECT mac, name, rssi FROM ble_scans
        WHERE timestamp > ?
        ORDER BY timestamp DESC
    """, (five_min_ago,))
    ble_recent = {row[0].upper(): {'name': row[1], 'rssi': row[2]} for row in cursor.fetchall()}

    # Get recent WiFi clients (last 5 minutes)
    cursor.execute("""
        SELECT mac FROM wifi_scans
        WHERE timestamp > ? AND scan_type = 'client'
    """, (five_min_ago,))
    wifi_recent = {row[0].upper() for row in cursor.fetchall()}

    conn.close()

    # Build status for each friend
    message = "⚡ <b>Friend Status</b> (Live)\n\n"

    online_count = 0
    for friend in friends:
        fid, ftype, usb_serial, db_connected, name, emoji, uid, identifiers_str = friend

        # Parse identifiers
        ble_macs = set()
        wifi_macs = set()
        if identifiers_str:
            for ident in identifiers_str.split('|'):
                if ':' in ident:
                    itype, ival = ident.split(':', 1)
                    if itype == 'ble_mac':
                        ble_macs.add(ival.upper())
                    elif itype == 'wifi_mac':
                        wifi_macs.add(ival.upper())

        # Determine connection status
        connection_type = None
        signal_info = ""

        # 1. Check USB (highest priority, most reliable)
        if usb_serial in usb_serials:
            connection_type = 'usb'
            signal_info = "USB"

        # 2. Check BLE (for wireless friends like Bruce)
        elif ble_macs:
            for mac in ble_macs:
                if mac in ble_recent:
                    connection_type = 'ble'
                    rssi = ble_recent[mac].get('rssi', 0)
                    signal_info = f"BLE {rssi}dBm"
                    break

        # 3. Check WiFi
        if not connection_type and wifi_macs:
            for mac in wifi_macs:
                if mac in wifi_recent:
                    connection_type = 'wifi'
                    signal_info = "WiFi"
                    break

        # Format output
        if connection_type:
            status_icon = "🟢"
            status_text = signal_info
            online_count += 1
        else:
            status_icon = "⚫"
            status_text = "Offline"

        message += f"{emoji or '🔧'} <b>{name or ftype.title()}</b> [{uid}]\n"
        message += f"   {status_icon} {status_text}\n"

    message += f"\n📊 {online_count}/{len(friends)} online"
    send_message(message)


def _set_friend_emoji(args: List[str], send_message, get_db) -> None:
    """Set custom emoji for a friend"""
    if len(args) < 2:
        send_message("❌ Usage: <code>/friend emoji &lt;uid&gt; 🎯</code>")
        return

    # Smart parse - figure out which arg is the emoji
    uid = None
    emoji = None

    for arg in args:
        # Check if it's an emoji (starts with high unicode)
        if any(ord(c) > 127 for c in arg):
            emoji = arg
        else:
            uid = arg.upper()

    if not uid or not emoji:
        send_message("❌ Provide both UID and emoji\nExample: <code>/friend emoji C06D 🐬</code>")
        return

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE device_anchors SET emoji = ?
        WHERE uid = ? AND device_class = 'friend'
    """, (emoji, uid))

    if cursor.rowcount:
        conn.commit()
        send_message(f"✅ Updated emoji for [{uid}] → {emoji}")
    else:
        send_message(f"❌ Friend [{uid}] not found")

    conn.close()

