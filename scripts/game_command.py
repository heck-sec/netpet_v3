"""
NetPet /game command
"""
import os
import time
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

# Check if core modules are available
CORE_MODULES_AVAILABLE = False
try:
    from core.game_engine import GameEngine
    from core.profile_manager import ProfileManager
    CORE_MODULES_AVAILABLE = True
except ImportError:
    pass

def handle_game_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /game command - Gamification and progression"""
    if not CORE_MODULES_AVAILABLE:
        send_msg("❌ Game system not available - core modules missing")
        return

    from core.game_engine import GameEngine
    from core.profile_manager import ProfileManager

    ge = GameEngine(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No profile found. Create one with /profile create")
        return

    profile_id = profile['id']

    if not args:
        # Show game profile
        game_profile = ge.get_or_create_game_profile(profile_id)
        send_msg(ge.format_game_profile(game_profile))
        return

    subcommand = args[0].lower()

    if subcommand == 'checkin':
        streak, xp, is_record = ge.check_daily_streak(profile_id)
        message = f"✅ <b>Daily Check-in!</b>\n\n"
        message += f"🔥 Streak: {streak} days\n"
        message += f"⭐ XP earned: +{xp}\n"
        if is_record:
            message += f"\n🎉 <b>NEW RECORD!</b>"
        send_msg(message)

    elif subcommand == 'stats':
        game_profile = ge.get_or_create_game_profile(profile_id)
        send_msg(ge.format_game_profile(game_profile))

    elif subcommand == 'ranks':
        game_profile = ge.get_or_create_game_profile(profile_id)
        ge.update_ranks(profile_id)

        message = "🏆 <b>Your Ranks</b>\n\n"

        for threshold, name, emoji in ge.OPSEC_RANKS:
            current = '→ ' if game_profile['opsec_rank'] == name else '  '
            message += f"{current}{emoji} {name.replace('_', ' ').title()} ({threshold}+ pts)\n"

        message += "\n"
        for threshold, name, emoji in ge.HACKER_RANKS:
            current = '→ ' if game_profile['hacker_rank'] == name else '  '
            message += f"{current}{emoji} {name.replace('_', ' ').title()} ({threshold}+ pts)\n"

        send_msg(message)

    elif subcommand == 'spells':
        # Show available spells (commands) and their XP
        message = "📜 <b>Spells (Commands)</b>\n\n"
        message += "<b>Reconnaissance (Air)</b>\n"
        message += "  /scan +5 XP\n"
        message += "  /devices +2 XP\n"
        message += "  /investigate +15 XP\n"
        message += "  /wifi scan +5 XP\n"
        message += "  /ble scan +5 XP\n"
        message += "  /zigbee scan +10 XP\n"
        message += "  /zwave scan +10 XP\n\n"
        message += "<b>Divination (Water)</b>\n"
        message += "  /gps +3 XP\n"
        message += "  /astro +5 XP\n"
        message += "  /morning +10 XP\n"
        message += "  /evening +10 XP\n\n"
        message += "<b>Protection (Fire)</b>\n"
        message += "  /stance +5 XP\n"
        message += "  /trust +8 XP\n"
        message += "  /block +10 XP\n\n"
        message += "<b>Transmutation (Earth)</b>\n"
        message += "  /classify +10 XP\n"
        message += "  /name +5 XP\n"
        message += "  /link +15 XP"
        send_msg(message)

    elif subcommand == 'rituals':
        # Show active rituals (daemons)
        message = "🕯️ <b>Active Rituals (Daemons)</b>\n\n"
        rituals = ge.list_active_rituals()
        if rituals:
            for r in rituals:
                status_emoji = "🟢" if r.get("status") == "active" else "🔴"
                message += f"{status_emoji} <b>{r['ritual_name']}</b>\n"
                message += f"   Daemon: {r['daemon']}\n"
                message += f"   Purpose: {r['purpose']}\n\n"
        else:
            message += "No active rituals detected.\n\n"
        message += "<i>Rituals are background processes that maintain your security posture.</i>"
        send_msg(message)

    elif subcommand == 'ceremonies':
        # Show available ceremonies
        message = "🎭 <b>Ceremonies (Multi-Device Sync)</b>\n\n"
        message += "<b>Available:</b>\n"
        message += "• <b>fleet_awakening</b> - All devices sync on Pi return\n"
        message += "• <b>coordinated_recon</b> - Multi-device simultaneous scan\n"
        message += "• <b>guardian_handoff</b> - Pi leaves, Potato takes over\n\n"
        message += "<i>Ceremonies require multiple NetPet devices working together.</i>\n"
        message += "Use /sync status to see connected nodes."
        send_msg(message)

    else:
        send_msg(
            "🎮 <b>Game Commands</b>\n\n"
            "/game - Show your game profile\n"
            "/game checkin - Daily check-in for XP\n"
            "/game stats - View detailed stats\n"
            "/game ranks - View rank progression\n"
            "/game spells - View commands & XP rewards\n"
            "/game rituals - View active daemons\n"
            "/game ceremonies - View multi-device ops"
        )


