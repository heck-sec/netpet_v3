"""
NetPet /sync command
"""
import os
import time
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

def handle_sync_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /sync command - Device synchronization"""
    try:
        from core.sync_coordinator import SyncCoordinator
        sc = SyncCoordinator("potato", DB_PATH)
    except ImportError:
        send_msg("❌ Sync coordinator not available")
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

        send_msg(message)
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
        send_msg(message)

    elif subcommand == 'push':
        # Push pending data to master
        result = sc.home_return_sync()
        send_msg(f"🔄 {result.get('message', 'Sync attempted')}")

    elif subcommand == 'queue':
        # Show pending queue
        pending = sc.get_pending_sync()
        if not pending:
            send_msg("📦 No pending sync packets")
            return

        message = f"📦 <b>Pending Sync ({len(pending)} packets)</b>\n\n"
        for i, p in enumerate(pending[:10]):  # Show first 10
            message += f"{i+1}. {p.get('packet_type')} → {p.get('target_node')}\n"
        if len(pending) > 10:
            message += f"\n... and {len(pending) - 10} more"
        send_msg(message)

    else:
        send_msg(
            "🔄 <b>Sync Commands</b>\n\n"
            "/sync - Show sync status\n"
            "/sync status - Detailed node status\n"
            "/sync push - Push pending data\n"
            "/sync queue - Show pending packets"
        )


