"""
NetPet /ceremony command
"""
import os
import time
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

def handle_ceremony_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /ceremony command - Multi-device operations"""
    try:
        from core.sync_coordinator import SyncCoordinator
        from core.game_engine import GameEngine
        sc = SyncCoordinator("potato", DB_PATH)
        ge = GameEngine(DB_PATH)
    except ImportError:
        send_msg("❌ Ceremony system not available")
        return

    if not args:
        send_msg(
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
        send_msg(message)

    elif subcommand == 'start' and len(args) > 1:
        ceremony_name = args[1].lower()

        # Check which nodes are available
        available = [n for n in sc.NODES if sc.is_node_reachable(n)]

        if len(available) < 2:
            send_msg(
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
        send_msg(message)

    elif subcommand == 'status':
        send_msg("🎭 No active ceremony. Use /ceremony start <name>")

    else:
        send_msg(
            "🎭 <b>Ceremony Commands</b>\n\n"
            "/ceremony list - Available ceremonies\n"
            "/ceremony start <name> - Start a ceremony\n"
            "/ceremony status - Current ceremony status"
        )


