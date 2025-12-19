"""
NetPet /prefs command
"""
import os
import time
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

# Check if core modules are available
CORE_MODULES_AVAILABLE = False
try:
    from core.auth_manager import AuthManager
    from core.profile_manager import ProfileManager
    CORE_MODULES_AVAILABLE = True
except ImportError:
    pass

def handle_prefs_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /prefs command - User preferences"""
    if not CORE_MODULES_AVAILABLE:
        send_msg("❌ Preferences not available - core modules missing")
        return

    from core.auth_manager import AuthManager
    from core.profile_manager import ProfileManager

    am = AuthManager(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No profile found")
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
        send_msg(message)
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
        send_msg(f"✅ Set {key} = {value}")
    else:
        send_msg(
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


