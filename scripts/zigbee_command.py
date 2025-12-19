"""
NetPet /zigbee command - Zigbee scanning and sniffing

Usage:
    /zigbee status              → Check hardware across fleet
    /zigbee scan [dur] [ch]     → Scan devices
    /zigbee sniff [dur] [ch]    → Capture traffic
    /zigbee channels            → List channels (11-26)

Fleet-aware: Routes to device with Zigbee hardware (Spud has CC2531)
"""

from typing import List, Callable

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_zigbee_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /zigbee commands - fleet-aware"""

    # Check for Zigbee hardware in fleet
    try:
        from core.hardware_registry import get_registry
        registry = get_registry()
        zigbee_hw = registry.get_fleet_hardware_for('zigbee')

        if not zigbee_hw:
            send_msg(
                "🐝 No Zigbee hardware detected in fleet\n\n"
                "Plug CC2531 into any NetPet device"
            )
            return

        # Show which device has it
        hw = zigbee_hw[0]
        hw_info = f"📍 {hw['node']} ({hw['short_name'] or hw['name']})"
    except ImportError:
        hw_info = "📍 Local"

    try:
        from core.protocol_handlers import ZigbeeHandler
        zigbee = ZigbeeHandler(DB_PATH)
    except ImportError as e:
        send_msg(f"❌ Zigbee handler not available: {e}")
        return

    if not args:
        send_msg(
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
        _handle_status(zigbee, send_msg, hw_info)
    elif subcommand == 'scan':
        _handle_scan(zigbee, args, send_msg, hw_info)
    elif subcommand == 'sniff':
        _handle_sniff(zigbee, args, send_msg)
    elif subcommand == 'channels':
        _handle_channels(send_msg)
    else:
        send_msg(f"❌ Unknown subcommand: {subcommand}")


def _handle_status(zigbee, send_msg: Callable, hw_info: str = ""):
    """Check Zigbee hardware status - fleet-aware"""
    # First check fleet
    try:
        from core.hardware_registry import get_registry
        registry = get_registry()
        fleet_hw = registry.get_fleet_hardware_for('zigbee')

        if fleet_hw:
            msg = "🐝 <b>Zigbee Hardware (Fleet)</b>\n\n"
            for hw in fleet_hw:
                status_emoji = "🟢" if hw['node_online'] else "🔴"
                msg += f"{status_emoji} <b>{hw['node']}</b>: {hw['short_name'] or hw['name']}\n"
                msg += f"   USB: <code>{hw['usb_id']}</code>\n"
                if hw['port']:
                    msg += f"   Port: <code>{hw['port']}</code>\n"
                msg += "\n"
            send_msg(msg)
            return
    except ImportError:
        pass

    # Fallback to local check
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
    send_msg(msg)


def _handle_scan(zigbee, args: List[str], send_msg: Callable, hw_info: str = ""):
    """Scan for Zigbee devices - fleet-aware"""
    status = zigbee.check_available()
    if not status['available']:
        send_msg("❌ Zigbee hardware not detected")
        return
    if not status['tools_installed']:
        send_msg("❌ KillerBee not installed\n\n<code>pip install killerbee</code>")
        return

    # Smart arg parsing: channel 11-26, else duration
    if len(args) == 2:
        val = int(args[1])
        if 11 <= val <= 26:
            duration, channel = 10, val
        else:
            duration, channel = val, None
    elif len(args) >= 3:
        duration, channel = int(args[1]), int(args[2])
    else:
        duration, channel = 10, None

    ch_msg = f" on channel {channel}" if channel else " (all channels)"
    location = f" via {hw_info}" if hw_info else ""
    send_msg(f"🐝 Scanning Zigbee{location} for {duration}s{ch_msg}...")

    devices = zigbee.scan(duration=duration, channel=channel)

    if not devices or (len(devices) == 1 and 'error' in devices[0]):
        error = devices[0].get('error', 'No devices found') if devices else 'No devices found'
        send_msg(f"🐝 {error}")
        return

    msg = f"🐝 Found {len(devices)} Zigbee devices:\n\n"
    for dev in devices[:15]:
        addr = dev.get('address', 'Unknown')
        pan = dev.get('pan_id', '?')
        ch = dev.get('channel', '?')
        msg += f"• <code>{addr}</code> PAN:{pan} CH:{ch}\n"
    send_msg(msg)


def _handle_sniff(zigbee, args: List[str], send_msg: Callable):
    """Capture Zigbee traffic"""
    status = zigbee.check_available()
    if not status['tools_installed']:
        send_msg("❌ KillerBee not installed")
        return

    duration = int(args[1]) if len(args) > 1 else 30
    channel = int(args[2]) if len(args) > 2 else 15

    send_msg(f"🐝 Capturing Zigbee on channel {channel} for {duration}s...")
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
    send_msg(msg)


def _handle_channels(send_msg: Callable):
    """Show Zigbee channel info"""
    msg = "🐝 <b>Zigbee Channels (IEEE 802.15.4)</b>\n\n"
    msg += "Channels 11-26 (2.4 GHz band)\n\n"
    msg += "Common channels:\n"
    msg += "• 11, 15, 20, 25 - Zigbee default\n"
    msg += "• 15 - Most common home automation\n"
    msg += "• 25 - Philips Hue default\n\n"
    msg += "<i>Use /zigbee scan 10 15 to scan channel 15</i>"
    send_msg(msg)

