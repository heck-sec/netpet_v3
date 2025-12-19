"""
NetPet /settings command
"""
import os
import sqlite3
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

def get_user_setting(key: str, default: str = None) -> str:
    """Get a user setting from the database"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM user_settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else default
    except:
        return default

def set_user_setting(key: str, value: str) -> None:
    """Set a user setting in the database"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO user_settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """, (key, value))
        conn.commit()
        conn.close()
    except Exception as e:
        pass  # Settings table might not exist

def handle_settings_command(args: List[str], send_msg: Callable, get_db: Callable):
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

        send_msg(message)
        return

    # Parse command
    if len(args) >= 2 and args[0].lower() == 'devices':
        mode = args[1].lower()

        if mode not in ['compact', 'full', 'minimal']:
            send_msg(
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

        send_msg(message)
    else:
        send_msg(
            "❌ Invalid command\n\n"
            "Usage:\n"
            "/settings devices compact\n"
            "/settings devices full\n"
            "/settings devices minimal"
        )


