"""
NetPet /auth command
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

def handle_auth_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /auth command - Authentication management"""
    if not CORE_MODULES_AVAILABLE:
        send_msg("❌ Auth system not available - core modules missing")
        return

    from core.auth_manager import AuthManager
    from core.profile_manager import ProfileManager

    am = AuthManager(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No profile found. Create one with /profile create")
        return

    profile_id = profile['id']
    # Get telegram_id from environment or use profile_id as fallback
    telegram_id = int(os.environ.get('TELEGRAM_USER_ID', profile_id))

    if not args:
        # Show auth status
        status = am.format_session_status(telegram_id)
        totp_status = "✅ Enabled" if profile.get('totp_enabled') else "❌ Not set up"

        send_msg(
            f"🔐 <b>Authentication</b>\n\n"
            f"Status: {status}\n"
            f"TOTP: {totp_status}\n\n"
            f"<b>Commands:</b>\n"
            f"/auth setup - Set up TOTP\n"
            f"/auth verify &lt;code&gt; - Authenticate\n"
            f"/auth logout - End session\n"
            f"/auth code - Show current TOTP (testing)"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'setup':
        secret, uri = am.setup_totp(profile_id)
        if secret:
            send_msg(
                f"🔑 <b>TOTP Setup</b>\n\n"
                f"Secret: <code>{secret}</code>\n\n"
                f"Add to your authenticator app, then:\n"
                f"/auth enable &lt;code&gt; to activate\n\n"
                f"<i>Or scan: {uri}</i>"
            )
        else:
            send_msg("❌ Failed to set up TOTP")

    elif subcommand == 'enable':
        if len(args) < 2:
            send_msg("❌ Usage: /auth enable <code>")
            return

        code = args[1]
        if am.enable_totp(profile_id, code):
            # Auto-create session on enable
            timeout = am.get_preference(profile_id, 'auth_timeout_minutes', 30)
            am.create_session(profile_id, telegram_id, 'totp', timeout)
            send_msg(
                f"✅ TOTP enabled!\n\n"
                f"You're now authenticated for {timeout} minutes."
            )
        else:
            send_msg("❌ Invalid code. Try again.")

    elif subcommand == 'verify':
        if len(args) < 2:
            send_msg("❌ Usage: /auth verify <code>")
            return

        code = args[1]
        if am.verify_totp(profile_id, code):
            timeout = am.get_preference(profile_id, 'auth_timeout_minutes', 30)
            am.create_session(profile_id, telegram_id, 'totp', timeout)
            send_msg(f"✅ Authenticated for {timeout} minutes")
        else:
            send_msg("❌ Invalid code")

    elif subcommand == 'logout':
        am.end_session(telegram_id)
        send_msg("🔒 Logged out")

    elif subcommand == 'code':
        # For testing - show current TOTP code
        code = am.get_current_totp(profile_id)
        if code:
            send_msg(f"🔢 Current TOTP: <code>{code}</code>")
        else:
            send_msg("❌ TOTP not set up. Use /auth setup")

    elif subcommand == 'status':
        send_msg(am.format_session_status(telegram_id))

    else:
        send_msg(f"❌ Unknown subcommand: {subcommand}")


