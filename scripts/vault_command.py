"""
Vault Command Handler - HeckSec Vault integration

Usage:
    /vault           - Show vault status
    /vault status    - Same as above
    /vault stats     - Show vault statistics
"""
import sqlite3
import sys
import os
from typing import List

# Add parent for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = "/opt/netpet/db/grimoire.db"


def handle_vault_command(args: List[str], send_message, get_db) -> None:
    """
    Handle /vault command - HeckSec Vault integration

    Usage:
        /vault           - Show vault status
        /vault status    - Same as above
        /vault stats     - Show vault statistics
    """
    subcommand = args[0].lower() if args else 'status'

    # Try to import HeckSec bridge
    try:
        sys.path.insert(0, '/opt/netpet/core')
        from hecksec.vault_bridge import get_bridge
    except ImportError:
        send_message(
            "❌ HeckSec module not installed\n\n"
            "Deploy with: scp -r core/hecksec/ root@potato:/opt/netpet/core/"
        )
        return

    bridge = get_bridge()

    if subcommand in ['status', 'show']:
        status = bridge.get_status()

        # Build status message
        usb_icon = "🟢" if status['usb_mounted'] else "⚫"
        api_icon = "🟢" if status['api_online'] else "⚫"
        web_icon = "🟢" if status['web_ui_online'] else "⚫"

        message = "🔐 <b>HeckSec Vault Status</b>\n\n"

        message += f"{usb_icon} USB: "
        if status['usb_mounted']:
            message += f"Mounted at <code>{status['usb_path']}</code>\n"
        else:
            message += "Not detected\n"

        message += f"{web_icon} Web UI: "
        if status['web_ui_online']:
            message += "Online (port 8080)\n"
        else:
            message += "Offline\n"

        message += f"{api_icon} API: "
        if status['api_online']:
            message += f"Online ({status['api_host']}:5001)\n"
        else:
            message += "Offline\n"

        if status['entry_count'] > 0:
            message += f"\n📊 <b>{status['entry_count']}</b> vault entries"

        # Overall status
        if status['usb_mounted'] and status['web_ui_online']:
            message += "\n\n✅ Vault is ready"
        elif status['usb_mounted']:
            message += "\n\n⚠️ USB mounted but services not running"
        else:
            message += "\n\n❌ Vault not connected"

        send_message(message)

    elif subcommand == 'stats':
        status = bridge.get_status()

        if not status['usb_mounted']:
            send_message("❌ HeckSec USB not mounted")
            return

        message = "📊 <b>HeckSec Vault Stats</b>\n\n"
        message += f"Entries: <b>{status['entry_count']}</b>\n"

        # Try to get more stats from API
        if status['api_online']:
            stats = bridge.get_stats()
            if stats:
                message += f"Accounts: {stats.get('accounts', 'N/A')}\n"
                message += f"Projects: {stats.get('projects', 'N/A')}\n"

        send_message(message)

    else:
        send_message(
            f"❌ Unknown subcommand: {subcommand}\n\n"
            "Usage:\n"
            "  /vault - Show status\n"
            "  /vault stats - Show statistics"
        )

