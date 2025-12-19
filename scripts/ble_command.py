"""
BLE Command Handler for NetPet Telegram Bot
Extracted from telegram_bot.py for modularity

Usage:
    from scripts.ble_command import handle_ble_command
    handle_ble_command(args, send_msg, get_db, resolve_device, ble_handler)
"""
from typing import List, Callable, Optional, Dict, Any

# BLE Fingerprinting for MAC randomization tracking
try:
    from core.ble_fingerprinter import BLEFingerprinter
    _fingerprinter = BLEFingerprinter()
except ImportError:
    _fingerprinter = None


def handle_ble_command(
    args: List[str],
    send_msg: Callable[[str], None],
    get_db: Callable,
    resolve_device: Callable[[str], Optional[Dict]],
    ble_handler: Any
):
    """Handle /ble <subcommand> [args]"""
    
    if not ble_handler:
        send_msg("❌ BLE features not available")
        return

    if not ble_handler.check_available():
        send_msg("❌ BLE adapter not available on this device")
        return

    if not args:
        send_msg(
            "📱 <b>BLE Commands</b>\n\n"
            "<b>Scanning:</b>\n"
            "/ble scan [duration] - Scan BLE devices\n"
            "/ble detailed [duration] - Detailed scan\n"
            "/ble list [limit] - Show from database\n"
            "/ble sniff &lt;mac&gt; [duration] - Capture traffic\n\n"
            "<b>Tracking:</b>\n"
            "/ble fingerprints - View tracked fingerprints\n"
            "<i>(Auto-tracks across MAC randomization)</i>\n\n"
            "<b>Interaction:</b>\n"
            "/ble info &lt;mac&gt; - Services + characteristics\n"
            "/ble read &lt;mac&gt; &lt;uuid&gt; - Read characteristic\n"
            "/ble write &lt;mac&gt; &lt;uuid&gt; &lt;hex&gt; - Write"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'scan':
        _handle_scan(args, send_msg, ble_handler)
    elif subcommand == 'detailed':
        _handle_detailed(args, send_msg, ble_handler)
    elif subcommand == 'list':
        _handle_list(args, send_msg, get_db)
    elif subcommand == 'sniff':
        _handle_sniff(args, send_msg, ble_handler)
    elif subcommand == 'captures':
        _handle_captures(send_msg)
    elif subcommand == 'info':
        _handle_info(args, send_msg, resolve_device, ble_handler)
    elif subcommand == 'read':
        _handle_read(args, send_msg, resolve_device, ble_handler)
    elif subcommand == 'write':
        _handle_write(args, send_msg, resolve_device, ble_handler)
    elif subcommand in ['fingerprints', 'fp', 'tracked']:
        _handle_fingerprints(args, send_msg)
    else:
        send_msg(f"❌ Unknown BLE subcommand: {subcommand}")


def _handle_list(args: List[str], send_msg: Callable, get_db: Callable):
    """Show BLE devices from database using SignalProtocol

    Uses SignalProtocol.get_recent_ble() which properly integrates with
    DeviceProtocol for device linking and all engines.

    Sorted by RSSI (strongest first - higher values closer to 0 are strongest)
    UIDs displayed in UPPERCASE
    """
    # Use Protocol Layer instead of direct SQL
    try:
        from core.protocols import SignalProtocol, DeviceProtocol
        sp = SignalProtocol()
        dp = DeviceProtocol()
        use_protocols = True
    except ImportError:
        use_protocols = False

    limit = 20
    if len(args) > 1 and args[1].isdigit():
        limit = min(int(args[1]), 50)

    if use_protocols:
        # Get BLE signals via protocol (last 30 days, any strength)
        # Using 30 days because BLE scanning may be sporadic
        ble_signals = sp.get_recent_ble(minutes=43200, min_rssi=-100)

        # Group by MAC, keep strongest RSSI
        # Signal objects have attributes: mac, rssi, name, seen_at, device_id, etc.
        by_mac = {}
        for sig in ble_signals:
            mac = sig.mac.upper()
            if mac not in by_mac or (sig.rssi or -999) > (by_mac[mac].rssi or -999):
                by_mac[mac] = sig

        # Sort by RSSI (strongest first) and limit
        sorted_signals = sorted(by_mac.values(), key=lambda x: x.rssi or -999, reverse=True)[:limit]

        # Enrich with device info from DeviceProtocol
        devices = []
        for sig in sorted_signals:
            device = dp.get_by_mac(sig.mac)
            devices.append({
                'mac': sig.mac,
                'name': sig.name,
                'rssi': sig.rssi,
                'last_seen': sig.seen_at,
                'sightings': 1,  # Protocol doesn't track count yet
                'device_id': device.id if device else None,
                'linked_uid': device.uid if device else None,
                'device_type': device.device_type if device else None,
                'custom_name': device.custom_name if device else None,
            })
        total = len(by_mac)
    else:
        # Fallback to direct SQL if protocols unavailable
        import sqlite3
        conn = sqlite3.connect("/opt/netpet/db/grimoire.db")
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("""
            SELECT bs.mac, bs.name, bs.rssi, MAX(bs.seen_at) as last_seen,
                   COUNT(*) as sightings, d.id as device_id, d.uid as linked_uid,
                   dc.device_type, dd.custom_name
            FROM ble_sightings bs
            LEFT JOIN devices d ON UPPER(bs.mac) = UPPER(d.mac)
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            GROUP BY bs.mac ORDER BY bs.rssi DESC LIMIT ?
        """, (limit,))
        devices = [dict(row) for row in cursor.fetchall()]
        total_cursor = conn.execute("SELECT COUNT(DISTINCT mac) FROM ble_sightings")
        total = total_cursor.fetchone()[0]
        conn.close()

    if not devices:
        send_msg("📱 No BLE devices in database\n\nRun /ble scan to discover devices")
        return

    # Signal strength emoji (RSSI: -30 excellent, -90 very weak)
    def rssi_emoji(rssi):
        if rssi is None: return "❓"
        if rssi > -50: return "🟢"  # Excellent
        if rssi > -70: return "🟡"  # Good
        if rssi > -85: return "🟠"  # Fair
        return "🔴"  # Weak

    # Device type emoji
    def type_emoji(dtype):
        return {
            'phone': '📱', 'tablet': '📱', 'laptop': '💻', 'computer': '💻',
            'tv': '📺', 'audio': '🎧', 'watch': '⌚', 'tracker': '📍',
            'speaker': '🔊', 'controller': '🎮', 'peripheral': '🖱️',
            'lighting': '💡', 'lock': '🔒', 'camera': '📷', 'printer': '🖨️',
            'gaming': '🎮', 'netpet': '🐾', 'router': '📡', 'iot': '🏠',
        }.get(dtype, '📶')

    msg = f"📱 <b>BLE Devices</b> ({total} unique)\n\n"

    for dev in devices:
        # UID: Use linked device UID if exists, else generate from MAC - UPPERCASE
        uid = (dev['linked_uid'] or dev['mac'][-4:].replace(':', '')).upper()

        # Name priority: custom_name > BLE broadcast name > device_type > "Unknown"
        name = dev['custom_name'] or dev['name'] or dev['device_type'] or "Unknown"

        rssi = dev['rssi']
        sightings = dev['sightings']
        device_type = dev['device_type']
        is_linked = dev['device_id'] is not None

        # Try classifier if no device_type and we have name
        if not device_type and dev['name']:
            try:
                from core.ble_classifier import get_classifier
                classifier = get_classifier()
                if classifier:
                    classification = classifier.classify(dev['name'], None, None, rssi)
                    if classification.get('type') != 'unknown':
                        device_type = classification['type']
                        name = classification.get('display_name') or name
            except ImportError:
                pass

        # Build display
        sig = rssi_emoji(rssi)
        emoji = type_emoji(device_type) if device_type else sig
        rssi_str = f" {rssi}dB" if rssi else ""
        link_indicator = " 🔗" if is_linked else ""

        msg += f"{emoji} [{uid}] {name[:22]}{rssi_str}{link_indicator}"
        if sightings > 1:
            msg += f" ({sightings}x)"
        msg += "\n"

    if total > limit:
        msg += f"\n<i>Showing {limit}/{total}. Use /ble list {limit+20}</i>"

    send_msg(msg)


def _handle_scan(args: List[str], send_msg: Callable, ble_handler: Any):
    """Basic BLE scan with classification and fingerprinting"""
    duration = int(args[1]) if len(args) > 1 else 10
    send_msg(f"📱 Scanning BLE devices for {duration}s...")

    devices = ble_handler.scan(duration)

    if not devices:
        send_msg("No BLE devices found")
        return

    # Fingerprint all devices for MAC tracking
    linked_count = 0
    if _fingerprinter:
        for dev in devices:
            scan_data = {
                'mac': dev.get('mac'),
                'name': dev.get('name'),
                'service_uuids': dev.get('service_uuids', []),
                'manufacturer_id': dev.get('company_id'),
                'manufacturer_data': dev.get('manufacturer_data'),
                'tx_power': dev.get('tx_power')
            }
            device_id = _fingerprinter.identify_device(scan_data)
            if device_id:
                dev['linked_device_id'] = device_id
                linked_count += 1

    # Try to use classifier
    try:
        from core.ble_classifier import get_classifier
        classifier = get_classifier()
    except ImportError:
        classifier = None

    fp_info = f" ({linked_count} linked)" if linked_count > 0 else ""
    message = f"📱 Found {len(devices)} BLE devices{fp_info}:\n\n"
    for dev in devices[:20]:
        uid = dev.get('uid', dev['mac'][-4:]).lower()
        name = dev.get('name', 'Unknown')
        rssi = dev.get('rssi')
        company_id = dev.get('company_id')
        services = dev.get('service_uuids', [])

        if classifier:
            info = classifier.classify(name, company_id, services, rssi)
            emoji = info['emoji']
            signal = info['signal']
            display = info['display_name'] or f"BLE {uid.upper()}"
            mfr = info['manufacturer']

            line = f"{emoji} [{uid}] {display} {signal}"
            if rssi:
                line += f" {rssi}dB"
            if mfr and display != f"{mfr} Device":
                line += f"\n   └─ {mfr}"
        else:
            # Fallback without classifier
            line = f"📶 [{uid}] {name}"
            if rssi:
                line += f" ({rssi}dB)"

        message += line + "\n"

    if len(devices) > 20:
        message += f"\n... and {len(devices) - 20} more"

    send_msg(message)


def _handle_detailed(args: List[str], send_msg: Callable, ble_handler: Any):
    """Detailed BLE scan with classification and full info"""
    duration = int(args[1]) if len(args) > 1 else 10
    send_msg(f"📱 Detailed BLE scan for {duration}s...")

    # Use regular scan() which returns company_id, service_uuids, rssi
    devices = ble_handler.scan(duration)

    if not devices:
        send_msg("No BLE devices found")
        return

    # Try to use classifier
    try:
        from core.ble_classifier import get_classifier
        classifier = get_classifier()
    except ImportError:
        classifier = None

    message = f"📱 Found {len(devices)} BLE devices:\n\n"
    for dev in devices[:10]:
        uid = dev.get('uid', dev.get('mac', '????')[-4:]).lower()
        name = dev.get('name', 'Unknown')
        mac = dev.get('mac', 'Unknown')
        rssi = dev.get('rssi')
        services = dev.get('services', [])
        company_id = dev.get('company_id')
        tx_power = dev.get('tx_power')

        if classifier:
            info = classifier.classify(name, company_id, services, rssi)
            emoji = info['emoji']
            signal = info['signal']
            display = info['display_name'] or f"BLE {uid.upper()}"
            mfr = info['manufacturer']
        else:
            emoji = '📶'
            signal = '❓'
            display = name
            mfr = None

        # Header line
        rssi_str = f"{rssi}dB" if rssi else "N/A"
        message += f"{emoji} [{uid}] {display} {signal} {rssi_str}\n"

        # Details
        if mfr:
            message += f"   Mfr: {mfr}\n"
        if tx_power:
            message += f"   TX: {tx_power}dBm\n"
        if services:
            message += f"   Svc: {len(services)} services\n"
        message += f"   MAC: `{mac}`\n\n"

    send_msg(message)


def _handle_sniff(args: List[str], send_msg: Callable, ble_handler: Any):
    """Capture BLE traffic from a device"""
    if len(args) < 2:
        send_msg("❌ Usage: /ble sniff <uid|mac> [duration]")
        return

    identifier = args[1].upper().replace('-', ':')
    duration = int(args[2]) if len(args) > 2 else 60

    # Support UID (4 chars) - need to resolve
    if len(identifier) == 4:
        # TODO: resolve_device lookup
        send_msg(f"📱 Sniffing device [{identifier.lower()}] for {duration}s...")
    else:
        send_msg(f"📱 Sniffing {identifier} for {duration}s...")

    result = ble_handler.sniff(duration, identifier)

    if result.get('status') == 'complete':
        # Extract capture ID from filename
        file_path = result.get('file_path', '')
        # /opt/netpet/captures/ble_20251205_183147.log -> ble_183147
        import os
        filename = os.path.basename(file_path)
        # ble_20251205_183147.log -> 183147
        cap_id = filename.replace('ble_', '').replace('.log', '').split('_')[-1] if filename else '?'

        send_msg(
            f"✅ BLE capture complete\n\n"
            f"🆔 Capture: `{cap_id}`\n"
            f"📦 Packets: {result['packet_count']}\n"
            f"💾 Size: {result['file_size_bytes']} bytes\n\n"
            f"📖 Read: `/ble read {cap_id}`"
        )
    else:
        send_msg(f"❌ Capture failed: {result.get('error', 'Unknown')}")


def _handle_captures(send_msg: Callable):
    """List BLE capture files"""
    import glob
    import os
    from datetime import datetime

    captures_dir = "/opt/netpet/captures"
    pattern = f"{captures_dir}/ble_*.log"

    files = sorted(glob.glob(pattern), reverse=True)  # newest first

    if not files:
        send_msg("📱 No BLE captures found\n\nUse /ble sniff <mac> to capture")
        return

    message = f"📱 BLE Captures ({len(files)}):\n\n"
    for f in files[:10]:
        filename = os.path.basename(f)
        # ble_20251205_183147.log -> capture ID is 183147
        parts = filename.replace('.log', '').split('_')
        cap_id = parts[-1] if len(parts) >= 3 else '?'
        date_str = parts[1] if len(parts) >= 2 else '?'

        # Format date
        try:
            date = datetime.strptime(date_str, '%Y%m%d')
            date_display = date.strftime('%b %d')
        except:
            date_display = date_str

        size = os.path.getsize(f)
        message += f"📁 `{cap_id}` - {date_display} ({size}B)\n"

    if len(files) > 10:
        message += f"\n... and {len(files) - 10} more"

    message += "\n\n📖 Read: /ble read <id>"
    send_msg(message)


def _handle_info(args: List[str], send_msg: Callable, resolve_device: Callable, ble_handler: Any):
    """Get BLE device services and characteristics"""
    if len(args) < 2:
        send_msg("❌ Usage: /ble info &lt;uid|mac&gt;")
        return

    identifier = args[1]
    device = resolve_device(identifier)

    if not device:
        send_msg(f"❌ Device {identifier} not found")
        return

    mac = device['mac']
    send_msg(f"📱 Connecting to {mac}...")

    result = ble_handler.get_device_info(mac)

    if not result.get('success'):
        send_msg(f"❌ {result.get('error', 'Connection failed')}")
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

    send_msg(message)


def _handle_read(args: List[str], send_msg: Callable, resolve_device: Callable, ble_handler: Any):
    """Read BLE characteristic OR capture file"""
    if len(args) < 2:
        send_msg("❌ Usage:\n  /ble read <capture_id> - read capture\n  /ble read <uid> <uuid> - read characteristic")
        return

    identifier = args[1]

    # Check if this is a capture ID (6 digits like 183147)
    if identifier.isdigit() and len(identifier) == 6:
        _read_capture(identifier, send_msg)
        return

    # Otherwise it's characteristic read - need UUID
    if len(args) < 3:
        send_msg("❌ Usage: /ble read <uid|mac> <uuid>")
        return

    uuid = args[2]

    device = resolve_device(identifier)
    if not device:
        send_msg(f"❌ Device {identifier} not found")
        return

    mac = device['mac']
    send_msg(f"📱 Reading characteristic from {mac}...")

    result = ble_handler.read_characteristic(mac, uuid)

    if not result.get('success'):
        send_msg(f"❌ {result.get('error', 'Read failed')}")
        return

    message = f"📱 <b>BLE Read</b>\n\n"
    message += f"<b>MAC:</b> <code>{mac}</code>\n"
    message += f"<b>UUID:</b> <code>{uuid}</code>\n\n"
    message += f"<b>Value (hex):</b> <code>{result['value_hex']}</code>\n"
    message += f"<b>Value (str):</b> {result['value_str']}\n"
    message += f"<b>Bytes:</b> {len(result['value'])}\n"

    send_msg(message)


def _read_capture(capture_id: str, send_msg: Callable):
    """Read a BLE capture file by ID"""
    import glob
    import os

    captures_dir = "/opt/netpet/captures"
    pattern = f"{captures_dir}/ble_*_{capture_id}.log"

    files = glob.glob(pattern)
    if not files:
        send_msg(f"❌ Capture `{capture_id}` not found\n\nUse /ble captures to list available")
        return

    file_path = files[0]
    filename = os.path.basename(file_path)
    file_size = os.path.getsize(file_path)

    try:
        # Try text first, fall back to binary/hex
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            content_type = "text"
        except UnicodeDecodeError:
            with open(file_path, 'rb') as f:
                raw = f.read()
            # Show as hex dump
            lines = []
            for i in range(0, min(len(raw), 512), 16):
                chunk = raw[i:i+16]
                hex_part = ' '.join(f'{b:02x}' for b in chunk)
                ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
                lines.append(f"{i:04x}: {hex_part:<48} {ascii_part}")
            content = '\n'.join(lines)
            if len(raw) > 512:
                content += f"\n\n... ({len(raw) - 512} more bytes)"
            content_type = "binary"

        # Truncate text if too long
        if content_type == "text" and len(content) > 3500:
            content = content[:3500] + "\n\n... (truncated)"

        msg = f"📱 Capture `{capture_id}`\n📁 {filename} ({file_size}B)\n"
        if content_type == "binary":
            msg += "🔢 Binary (hex dump):\n"
        msg += f"\n<pre>{content}</pre>"
        send_msg(msg)
    except Exception as e:
        send_msg(f"❌ Error reading capture: {e}")


def _handle_write(args: List[str], send_msg: Callable, resolve_device: Callable, ble_handler: Any):
    """Write to BLE characteristic"""
    if len(args) < 4:
        send_msg(
            "❌ Usage: /ble write &lt;uid|mac&gt; &lt;uuid&gt; &lt;hex_data&gt;\n\n"
            "Example: /ble write a920 0000180f-0000-1000-8000-00805f9b34fb 01"
        )
        return

    identifier = args[1]
    uuid = args[2]
    hex_data = args[3]

    device = resolve_device(identifier)
    if not device:
        send_msg(f"❌ Device {identifier} not found")
        return

    mac = device['mac']

    # Convert hex string to bytes
    try:
        data = bytes.fromhex(hex_data)
    except ValueError:
        send_msg("❌ Invalid hex data. Use format: 01 or 0102 or 010203")
        return

    send_msg(f"📱 Writing to {mac}...")

    result = ble_handler.write_characteristic(mac, uuid, data)

    if not result.get('success'):
        send_msg(f"❌ {result.get('error', 'Write failed')}")
        return

    message = f"✅ <b>BLE Write Success</b>\n\n"
    message += f"<b>MAC:</b> <code>{mac}</code>\n"
    message += f"<b>UUID:</b> <code>{uuid}</code>\n"
    message += f"<b>Bytes written:</b> {result['bytes_written']}\n"

    send_msg(message)


def _handle_fingerprints(args: List[str], send_msg: Callable):
    """Show tracked BLE fingerprints"""
    if not _fingerprinter:
        send_msg("❌ BLE fingerprinting not available")
        return

    import sqlite3
    conn = sqlite3.connect("/opt/netpet/db/grimoire.db")
    conn.row_factory = sqlite3.Row

    cursor = conn.execute("""
        SELECT * FROM ble_fingerprints
        ORDER BY last_seen DESC
        LIMIT 20
    """)
    fingerprints = cursor.fetchall()

    if not fingerprints:
        conn.close()
        send_msg("📱 No BLE fingerprints tracked yet\n\nRun /ble scan to start tracking")
        return

    message = f"🔏 <b>Tracked BLE Fingerprints</b>\n\n"

    for fp in fingerprints:
        fp_hash = fp['fingerprint_hash'][:8]
        name_pattern = fp['name_pattern'] or 'Unknown'
        mfr_id = fp['manufacturer_id']
        seen_count = fp['seen_count']
        confidence = fp['confidence']
        device_id = fp['device_id']

        # Manufacturer name
        mfr_names = {76: 'Apple', 6: 'Microsoft', 117: 'Samsung', 224: 'Google'}
        mfr = mfr_names.get(mfr_id, f'ID:{mfr_id}') if mfr_id else '?'

        # Parse MACs
        import json
        macs = json.loads(fp['all_macs'] or '[]')
        mac_count = len(macs)

        # Status - lookup device name if linked
        if device_id:
            dev_cursor = conn.execute(
                "SELECT device_type FROM device_classifications WHERE device_id = ?",
                (device_id,)
            )
            dev_row = dev_cursor.fetchone()
            device_name = dev_row['device_type'] if dev_row else f'Device #{device_id}'
            status = f"✅ → {device_name}"
        else:
            status = "⚪ Unlinked"

        conf_bar = "█" * int(confidence * 5) + "░" * (5 - int(confidence * 5))

        message += f"<code>{fp_hash}</code> {name_pattern} ({mfr})\n"
        message += f"   {conf_bar} {mac_count} MACs, {seen_count}x seen\n"
        message += f"   {status}\n\n"

    conn.close()
    message += "<i>Fingerprints track devices across MAC randomization</i>"
    send_msg(message)
