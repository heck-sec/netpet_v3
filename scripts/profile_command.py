"""
Profile Command Handler - User profile management with OPSEC security

Profiles are the central entity linking:
- Devices (physical manifestations)
- Accounts (digital identities)
- Networks (WiFi/VPN membership)
- Locations (physical places)
- Game state (progression, achievements)

Usage:
    /profile                    - Show current profile
    /profile list               - List all profiles
    /profile show [username]    - Show profile details
    /profile create <name> <pw> - Create new profile
    /profile switch <name> <pw> - Switch to profile
    /profile password <name> <pw> - Change password
    /profile security <name> <lvl> - Set security level
    /profile birthday <m> <d> [y] - Set birthday
    /profile timezone <tz>      - Set timezone
    /profile avatar <emoji>     - Set avatar emoji
    /profile delete <name>      - Delete profile
"""

from typing import List, Callable, Any

DB_PATH = "/opt/netpet/db/grimoire.db"


def handle_profile_command(args: List[str], send_msg: Callable, get_db: Callable) -> None:
    """
    Main /profile command handler
    
    Args:
        args: Command arguments
        send_msg: Function to send Telegram message
        get_db: Function to get DB connection
    """
    try:
        from core.profile_manager import ProfileManager
        pm = ProfileManager(DB_PATH)
    except ImportError as e:
        send_msg(f"❌ Profile manager not available: {e}")
        return

    if not args:
        # Show current profile + help
        profile = pm.get_profile()
        if profile:
            send_msg(pm.format_profile(profile))
        else:
            _show_help(send_msg)
        return

    subcommand = args[0].lower()

    if subcommand == 'help':
        _show_help(send_msg)

    elif subcommand == 'list':
        _handle_list(pm, send_msg)

    elif subcommand == 'show':
        _handle_show(args, pm, send_msg)

    elif subcommand == 'create':
        _handle_create(args, pm, send_msg)

    elif subcommand == 'switch':
        _handle_switch(args, pm, send_msg)

    elif subcommand == 'password' or subcommand == 'pw':
        _handle_password(args, pm, send_msg)

    elif subcommand == 'security' or subcommand == 'sec':
        _handle_security(args, pm, send_msg)

    elif subcommand == 'birthday' or subcommand == 'bday':
        _handle_birthday(args, pm, send_msg)

    elif subcommand == 'timezone' or subcommand == 'tz':
        _handle_timezone(args, pm, send_msg)

    elif subcommand == 'avatar':
        _handle_avatar(args, pm, send_msg, get_db)

    elif subcommand == 'delete' or subcommand == 'rm':
        _handle_delete(args, pm, send_msg)

    elif subcommand == 'stats':
        _handle_stats(args, pm, send_msg, get_db)

    elif subcommand == 'devices':
        show_all = '-a' in args or '--all' in args
        _handle_devices(pm, send_msg, get_db, show_all=show_all)

    elif subcommand == 'networks':
        _handle_networks(pm, send_msg, get_db)

    else:
        send_msg(f"❌ Unknown subcommand: {subcommand}\n\nUse /profile help")


def _show_help(send_msg: Callable):
    """Show profile help"""
    send_msg(
        "👤 <b>Profile Commands</b>\n\n"
        "<b>View:</b>\n"
        "/profile - Show current profile\n"
        "/profile list - List all profiles\n"
        "/profile show [name] - Show details\n"
        "/profile stats - Statistics\n"
        "/profile devices - Your devices\n"
        "/profile devices -a - All linked\n"
        "/profile networks - Linked networks\n\n"
        "<b>Manage:</b>\n"
        "/profile create &lt;name&gt; &lt;pw&gt;\n"
        "/profile switch &lt;name&gt; &lt;pw&gt;\n"
        "/profile pw &lt;name&gt; &lt;new_pw&gt;\n"
        "/profile sec &lt;name&gt; &lt;level&gt;\n"
        "/profile delete &lt;name&gt;\n\n"
        "<b>Personalize:</b>\n"
        "/profile bday &lt;m&gt; &lt;d&gt; [y]\n"
        "/profile tz &lt;timezone&gt;\n"
        "/profile avatar &lt;emoji&gt;\n\n"
        "<i>Security: self | friend | foe</i>"
    )


def _handle_list(pm: Any, send_msg: Callable):
    """List all profiles"""
    profiles = pm.get_all_profiles()
    if not profiles:
        send_msg("No profiles found. Use /profile create <name> <password>")
        return

    message = f"👤 <b>Profiles</b> ({len(profiles)})\n\n"
    for p in profiles:
        level = p.get('security_level', 'self')
        level_emoji = {'self': '🛡️', 'friend': '🤝', 'foe': '⚠️'}.get(level, '🔒')
        has_pw = '🔐' if p.get('password_hash') else '🔓'
        avatar = p.get('avatar_emoji', '👤')
        
        message += f"{avatar} {level_emoji} {has_pw} <b>{p['username']}</b>"
        if p.get('display_name'):
            message += f" ({p['display_name']})"
        message += f"\n   └─ {level}"
        if p.get('zodiac_sign'):
            message += f" • {p['zodiac_sign']}"
        message += "\n"

    send_msg(message)


def _handle_show(args: List[str], pm: Any, send_msg: Callable):
    """Show profile details"""
    username = args[1] if len(args) > 1 else None
    profile = pm.get_profile(username=username) if username else pm.get_profile()

    if profile:
        send_msg(pm.format_profile(profile))
    else:
        send_msg("❌ Profile not found")


def _handle_create(args: List[str], pm: Any, send_msg: Callable):
    """Create new profile"""
    if len(args) < 3:
        send_msg("❌ Usage: /profile create &lt;username&gt; &lt;password&gt;")
        return

    username = args[1]
    password = args[2]

    # Check if exists
    if pm.get_profile(username=username):
        send_msg(f"❌ Profile '{username}' already exists")
        return

    # Create profile
    pm.create_or_update_profile(username=username)

    # Set password
    if pm.set_password(username, password):
        profile = pm.get_profile(username=username)
        send_msg(f"✅ Profile created!\n\n{pm.format_profile(profile)}")
    else:
        send_msg("❌ Failed to set password")


def _handle_switch(args: List[str], pm: Any, send_msg: Callable):
    """Switch to different profile"""
    if len(args) < 3:
        send_msg("❌ Usage: /profile switch &lt;username&gt; &lt;password&gt;")
        return

    username = args[1]
    password = args[2]

    profile = pm.authenticate(username, password)
    if profile:
        send_msg(f"✅ Switched to: {username}\n\n{pm.format_profile(profile)}")
    else:
        send_msg("❌ Authentication failed")


def _handle_password(args: List[str], pm: Any, send_msg: Callable):
    """Change password"""
    if len(args) < 3:
        send_msg("❌ Usage: /profile pw &lt;username&gt; &lt;new_password&gt;")
        return

    username = args[1]
    new_password = args[2]

    if pm.set_password(username, new_password):
        send_msg(f"✅ Password updated for {username}")
    else:
        send_msg("❌ Failed to update password (profile not found?)")


def _handle_security(args: List[str], pm: Any, send_msg: Callable):
    """Set security level"""
    if len(args) < 3:
        send_msg("❌ Usage: /profile sec &lt;username&gt; &lt;level&gt;\n\nLevels: self, friend, foe")
        return

    username = args[1]
    level = args[2].lower()

    if level not in ['self', 'friend', 'foe']:
        send_msg("❌ Invalid level. Use: self, friend, or foe")
        return

    if pm.set_security_level(username, level):
        level_emoji = {'self': '🛡️', 'friend': '🤝', 'foe': '⚠️'}[level]
        send_msg(f"{level_emoji} Security level set to <b>{level.upper()}</b> for {username}")
    else:
        send_msg("❌ Failed to update (profile not found?)")


def _handle_birthday(args: List[str], pm: Any, send_msg: Callable):
    """Set birthday"""
    if len(args) < 3:
        send_msg("❌ Usage: /profile bday &lt;month&gt; &lt;day&gt; [year]\n\nExample: /profile bday 3 15 1990")
        return

    try:
        month = int(args[1])
        day = int(args[2])
        year = int(args[3]) if len(args) > 3 else None

        if not (1 <= month <= 12) or not (1 <= day <= 31):
            raise ValueError("Invalid date")
    except ValueError:
        send_msg("❌ Invalid date. Use: /profile bday <month> <day> [year]")
        return

    # Get current profile
    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No active profile")
        return

    pm.create_or_update_profile(
        username=profile['username'],
        birth_month=month,
        birth_day=day,
        birth_year=year
    )

    zodiac = pm.get_zodiac_sign(month, day)
    zodiac_emoji = {
        'Aries': '♈', 'Taurus': '♉', 'Gemini': '♊', 'Cancer': '♋',
        'Leo': '♌', 'Virgo': '♍', 'Libra': '♎', 'Scorpio': '♏',
        'Sagittarius': '♐', 'Capricorn': '♑', 'Aquarius': '♒', 'Pisces': '♓'
    }
    emoji = zodiac_emoji.get(zodiac, '⭐')

    send_msg(f"🎂 Birthday set: {month}/{day}" + (f"/{year}" if year else "") + f"\n{emoji} Zodiac: {zodiac}")


def _handle_timezone(args: List[str], pm: Any, send_msg: Callable):
    """Set timezone"""
    if len(args) < 2:
        send_msg(
            "❌ Usage: /profile tz &lt;timezone&gt;\n\n"
            "Examples:\n"
            "• America/Chicago\n"
            "• America/New_York\n"
            "• America/Los_Angeles\n"
            "• Europe/London\n"
            "• UTC"
        )
        return

    tz = args[1]
    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No active profile")
        return

    pm.create_or_update_profile(username=profile['username'], timezone=tz)
    send_msg(f"🌍 Timezone set to: {tz}")


def _handle_avatar(args: List[str], pm: Any, send_msg: Callable, get_db: Callable):
    """Set avatar emoji"""
    if len(args) < 2:
        send_msg("❌ Usage: /profile avatar &lt;emoji&gt;\n\nExample: /profile avatar 🦊")
        return

    emoji = args[1]
    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No active profile")
        return

    # Update directly in DB (avatar_emoji field)
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE user_profiles SET avatar_emoji = ? WHERE id = ?", (emoji, profile['id']))
    conn.commit()
    conn.close()

    send_msg(f"{emoji} Avatar updated!")


def _handle_delete(args: List[str], pm: Any, send_msg: Callable):
    """Delete profile"""
    if len(args) < 2:
        send_msg("❌ Usage: /profile delete &lt;username&gt;")
        return

    username = args[1]

    # Check profile exists
    profile = pm.get_profile(username=username)
    if not profile:
        send_msg(f"❌ Profile not found: {username}")
        return

    # Check for confirmation
    if len(args) >= 3 and args[2].lower() == 'confirm':
        if pm.delete_profile(username):
            send_msg(f"✅ Profile deleted: {username}")
        else:
            send_msg(f"❌ Failed to delete profile")
    else:
        send_msg(
            f"⚠️ <b>Delete Profile: {username}</b>\n\n"
            f"This will permanently delete:\n"
            f"• Profile data\n"
            f"• Security settings\n"
            f"• Linked devices & accounts\n\n"
            f"To confirm:\n"
            f"<code>/profile delete {username} confirm</code>"
        )


def _handle_devices(pm: Any, send_msg: Callable, get_db: Callable, show_all: bool = False):
    """List YOUR devices linked to profile (owned/borrowed/managed only by default)"""
    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No active profile")
        return

    profile_id = profile['id']
    conn = get_db()
    conn.row_factory = lambda c, r: dict(zip([col[0] for col in c.description], r))
    cursor = conn.cursor()

    # Get linked devices with classification and custom names
    # Default: only owned/borrowed/managed (YOUR devices)
    # With -a flag: show all including monitored/target
    if show_all:
        cursor.execute("""
            SELECT d.uid, d.mac, d.vendor, d.last_seen, d.protocol, d.ip,
                   dc.device_type, dc.ownership,
                   pd.relationship, pd.is_primary, pd.friendly_name,
                   dd.custom_name, dd.hostname
            FROM profile_devices pd
            JOIN devices d ON pd.device_id = d.id
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            WHERE pd.profile_id = ?
            ORDER BY pd.is_primary DESC, pd.relationship, d.last_seen DESC
        """, (profile_id,))
    else:
        cursor.execute("""
            SELECT d.uid, d.mac, d.vendor, d.last_seen, d.protocol, d.ip,
                   dc.device_type, dc.ownership,
                   pd.relationship, pd.is_primary, pd.friendly_name,
                   dd.custom_name, dd.hostname
            FROM profile_devices pd
            JOIN devices d ON pd.device_id = d.id
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            WHERE pd.profile_id = ?
            AND pd.relationship IN ('owned', 'borrowed', 'managed')
            ORDER BY pd.is_primary DESC, pd.relationship, d.last_seen DESC
        """, (profile_id,))

    devices = cursor.fetchall()

    # Get counts for display
    cursor.execute("""
        SELECT COUNT(*) FROM profile_devices WHERE profile_id = ? AND relationship IN ('owned', 'borrowed', 'managed')
    """, (profile_id,))
    owned_count = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM profile_devices WHERE profile_id = ? AND relationship IN ('monitored', 'target')
    """, (profile_id,))
    monitored_count = cursor.fetchone()[0]

    conn.close()

    TYPE_EMOJIS = {
        'laptop': '💻', 'desktop': '🖥️', 'mobile': '📱', 'tablet': '📱',
        'iot': '🔌', 'network': '🌐', 'gaming': '🎮', 'netpet': '🤖',
        'pentest': '🔓', 'unknown': '❓', 'phone': '📱', 'computer': '💻',
        'router': '📡', 'container': '🐳'
    }

    RELATIONSHIP_EMOJI = {
        'owned': '✓', 'borrowed': '↔', 'managed': '⚙',
        'monitored': '👁', 'target': '🎯'
    }

    avatar = profile.get('avatar_emoji', '👤')
    title = "All Linked" if show_all else "Your"
    message = f"{avatar} <b>{profile['username']}</b> {title} Devices\n"
    message += f"📱 {owned_count} owned  👁 {monitored_count} monitored\n\n"

    if not devices:
        if show_all:
            message += "<i>No devices linked</i>\n\nUse /claim &lt;uid&gt; to link a device"
        else:
            message += "<i>No owned devices</i>\n\nUse /claim &lt;uid&gt; to claim a device\nUse /profile devices -a to see monitored"
        send_msg(message)
        return

    for d in devices:
        dtype = d.get('device_type') or 'unknown'
        emoji = TYPE_EMOJIS.get(dtype, '❓')
        primary = '⭐' if d.get('is_primary') else ''
        rel = d.get('relationship', 'owned')
        rel_emoji = RELATIONSHIP_EMOJI.get(rel, '')

        # Get best name: friendly_name > custom_name > hostname > device_type
        name = d.get('friendly_name') or d.get('custom_name') or d.get('hostname') or dtype
        # Clean up name
        name = str(name).strip('"').strip()

        uid = str(d.get('uid', '????')).upper()

        message += f"{emoji}{primary} <b>[{uid}]</b> {name} {rel_emoji}\n"

        # Show IP if available, vendor otherwise
        if d.get('ip'):
            message += f"   └─ {d['ip']}"
        elif d.get('vendor'):
            message += f"   └─ {d['vendor']}"

        if d.get('protocol'):
            message += f" ({d['protocol']})"
        message += "\n"

    if not show_all and monitored_count > 0:
        message += f"\n<i>Use /profile devices -a to see {monitored_count} monitored</i>"

    send_msg(message)


def _handle_networks(pm: Any, send_msg: Callable, get_db: Callable):
    """List networks linked to profile"""
    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No active profile")
        return

    profile_id = profile['id']
    conn = get_db()
    conn.row_factory = lambda c, r: dict(zip([col[0] for col in c.description], r))
    cursor = conn.cursor()

    cursor.execute("""
        SELECT n.ssid, n.bssid, n.security, n.signal_strength, n.last_seen,
               pn.relationship, pn.trust_level
        FROM profile_networks pn
        JOIN networks n ON pn.network_id = n.id
        WHERE pn.profile_id = ?
        ORDER BY n.last_seen DESC
    """, (profile_id,))
    networks = cursor.fetchall()
    conn.close()

    if not networks:
        send_msg("📶 No networks linked to your profile\n\nNetworks are auto-linked when you connect")
        return

    avatar = profile.get('avatar_emoji', '👤')
    message = f"{avatar} <b>{profile['username']}</b> Networks ({len(networks)})\n\n"

    for n in networks:
        trust = n.get('trust_level', 'unknown')
        trust_emoji = {'trusted': '🟢', 'untrusted': '🔴', 'unknown': '🟡'}.get(trust, '🟡')
        security = n.get('security', '?')
        sec_emoji = '🔒' if security and security != 'Open' else '🔓'

        message += f"{trust_emoji}{sec_emoji} <b>{n['ssid']}</b>\n"
        message += f"   └─ {security or 'Unknown'}"
        if n.get('relationship'):
            message += f" • {n['relationship']}"
        message += "\n"

    send_msg(message)


def _handle_stats(args: List[str], pm: Any, send_msg: Callable, get_db: Callable):
    """Show profile statistics"""
    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No active profile")
        return

    profile_id = profile['id']
    conn = get_db()
    cursor = conn.cursor()

    # Get counts
    cursor.execute("SELECT COUNT(*) FROM profile_devices WHERE profile_id = ?", (profile_id,))
    device_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM accounts WHERE profile_id = ?", (profile_id,))
    account_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM profile_networks WHERE profile_id = ?", (profile_id,))
    network_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM profile_locations WHERE profile_id = ?", (profile_id,))
    location_count = cursor.fetchone()[0]

    # Get game stats
    cursor.execute("SELECT level, xp, opsec_rank FROM game_profiles WHERE profile_id = ?", (profile_id,))
    game = cursor.fetchone()

    conn.close()

    avatar = profile.get('avatar_emoji', '👤')
    message = f"{avatar} <b>{profile['username']}</b> Stats\n\n"

    message += "<b>Linked:</b>\n"
    message += f"📱 Devices: {device_count}\n"
    message += f"🔑 Accounts: {account_count}\n"
    message += f"📶 Networks: {network_count}\n"
    message += f"📍 Locations: {location_count}\n\n"

    if profile.get('opsec_score') is not None:
        score = profile['opsec_score']
        bar_filled = int(score / 10)
        bar = '█' * bar_filled + '░' * (10 - bar_filled)
        message += f"🛡️ OPSEC: [{bar}] {score:.0f}%\n"

    if profile.get('migration_progress') is not None:
        message += f"🦅 Liberation: {profile['migration_progress']:.0f}%\n"

    if game:
        message += f"\n<b>Game:</b>\n"
        message += f"⭐ Level {game[0]} ({game[1]} XP)\n"
        message += f"🎖️ Rank: {game[2]}\n"

    send_msg(message)

