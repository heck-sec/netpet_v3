"""
NetPet /zwave command
"""
import os
import time
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

def handle_zwave_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /zwave commands"""
    try:
        from core.protocol_handlers import ZWaveHandler
        zwave = ZWaveHandler(DB_PATH)
    except ImportError as e:
        send_msg(f"❌ Z-Wave handler not available: {e}")
        return

    if not args:
        send_msg(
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
        send_msg(msg)

    elif subcommand == 'scan':
        status = zwave.check_available()
        if not status['available']:
            send_msg("❌ Z-Wave hardware not detected")
            return

        send_msg("🌊 Scanning Z-Wave network...")
        devices = zwave.scan()

        if not devices or (len(devices) == 1 and 'error' in devices[0]):
            error = devices[0].get('error', 'Scan failed') if devices else 'No response'
            send_msg(f"🌊 {error}")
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

        send_msg(msg)

    elif subcommand == 'freq':
        region = args[1].upper() if len(args) > 1 else "US"
        freq = zwave.get_frequency(region)
        msg = (
            f"🌊 <b>Z-Wave Frequency</b>\n\n"
            f"<b>Region:</b> {region}\n"
            f"<b>Frequency:</b> {freq}\n\n"
            f"<i>Regions: US, EU, AU, JP</i>"
        )
        send_msg(msg)

    else:
        send_msg(f"❌ Unknown subcommand: {subcommand}")


