"""
Stance Command Handler - Security posture management

NetPet uses contextual "stances" that adapt scanning behavior:
- 🟢 Dormant  - Minimal monitoring (night/idle)
- 🔵 Ambient  - Background monitoring (default)
- 🟡 Attentive - Active monitoring
- 🟠 Vigilant - High alert
- 🔴 Guardian - Full defense (threat detected)

Usage:
    /stance             - Show current stance
    /stance set <name> [mins] - Set stance (optional duration)
    /stance auto        - Resume automatic stance
    /stance history     - Show recent changes
    /stance triggers    - Show what triggers each stance
"""

import sqlite3
from typing import List, Callable, Any
from datetime import datetime

DB_PATH = "/opt/netpet/db/grimoire.db"


def handle_stance_command(args: List[str], send_msg: Callable, get_db: Callable) -> None:
    """
    Main /stance command handler
    
    Args:
        args: Command arguments
        send_msg: Function to send Telegram message
        get_db: Function to get DB connection
    """
    try:
        from core.stance_engine import StanceEngine
        engine = StanceEngine(device_hostname="lepotato")
    except ImportError as e:
        send_msg(f"❌ Stance engine not available: {e}")
        return

    if not args:
        args = ['show']

    subcommand = args[0].lower()

    if subcommand == 'show' or subcommand == 'status':
        _handle_show(engine, send_msg)

    elif subcommand == 'set':
        _handle_set(args, engine, send_msg)

    elif subcommand == 'auto':
        _handle_auto(engine, send_msg)

    elif subcommand == 'history':
        _handle_history(send_msg, get_db)

    elif subcommand == 'triggers':
        _handle_triggers(send_msg)

    elif subcommand == 'help':
        _show_help(send_msg)

    else:
        # Try to match stance name directly (e.g., /stance vigilant)
        # PARANOID is hidden - only accessible by name, not listed
        valid_stances = ['dormant', 'ambient', 'attentive', 'vigilant', 'guardian']
        hidden_stances = ['paranoid']  # 💀 Maximum security, potential issues
        all_stances = valid_stances + hidden_stances

        if subcommand in all_stances:
            _set_stance(subcommand, args[1:], engine, send_msg)
        else:
            send_msg(f"❌ Unknown: {subcommand}\n\nUse /stance help")


def _show_help(send_msg: Callable):
    """Show stance help"""
    send_msg(
        "🎯 <b>Stance Commands</b>\n\n"
        "<b>View:</b>\n"
        "/stance - Show current stance\n"
        "/stance history - Recent changes\n"
        "/stance triggers - What triggers each\n\n"
        "<b>Control:</b>\n"
        "/stance set &lt;name&gt; [mins] - Set manually\n"
        "/stance auto - Resume automatic\n"
        "/stance &lt;name&gt; - Quick set\n\n"
        "<b>Stances:</b>\n"
        "🟢 dormant - Minimal (night)\n"
        "🔵 ambient - Background (default)\n"
        "🟡 attentive - Active watch\n"
        "🟠 vigilant - High alert\n"
        "🔴 guardian - Full defense"
    )


def _handle_show(engine: Any, send_msg: Callable):
    """Show current stance"""
    current = engine.get_current_stance()

    message = f"🎯 <b>Current Stance</b>\n\n"
    message += f"{current['emoji']} <b>{current['display_name']}</b>\n"
    message += f"Mode: {'🤖 Auto' if current['auto_mode'] else '🔒 Manual'}\n\n"

    message += f"<b>Config:</b>\n"
    message += f"• Scan: {current['scan_interval']}s interval\n"
    message += f"• Alert: {current['alert_threshold']}\n"
    message += f"• AI: {current['ai_behavior']}\n\n"

    message += f"<b>Activity:</b>\n"
    scans = current.get('scans_in_current_stance', 0)
    message += f"• Scans: {scans}\n"

    if current.get('trigger_reason'):
        message += f"• Trigger: {current['trigger_reason']}\n"

    if not current['auto_mode'] and current.get('manual_override_until'):
        exp = current['manual_override_until'][:16]
        message += f"\n⏰ Expires: {exp}\n"

    send_msg(message)


def _handle_set(args: List[str], engine: Any, send_msg: Callable):
    """Set stance manually"""
    if len(args) < 2:
        send_msg(
            "❌ Usage: /stance set &lt;name&gt; [duration]\n\n"
            "Names: dormant, ambient, attentive, vigilant, guardian\n"
            "Duration: minutes (optional)"
        )
        return

    stance_name = args[1].lower()
    duration = None

    if len(args) >= 3:
        try:
            duration = int(args[2])
        except ValueError:
            send_msg("❌ Duration must be a number (minutes)")
            return

    _set_stance(stance_name, [str(duration)] if duration else [], engine, send_msg)


def _set_stance(stance_name: str, extra_args: List[str], engine: Any, send_msg: Callable):
    """Actually set the stance"""
    valid_stances = ['dormant', 'ambient', 'attentive', 'vigilant', 'guardian']
    hidden_stances = ['paranoid']  # 💀 Hidden maximum security mode
    all_stances = valid_stances + hidden_stances

    if stance_name not in all_stances:
        send_msg(f"❌ Invalid stance: {stance_name}\n\nChoose: {', '.join(valid_stances)}")
        return

    # Special warning for PARANOID mode
    if stance_name == 'paranoid':
        send_msg("💀 <b>PARANOID MODE</b>\n\n⚠️ Warning: Maximum security. May cause network issues.\n• 15s scan interval\n• All alerts enabled\n• Aggressive scanning")
        # Continue to set it...

    duration = None
    if extra_args:
        try:
            duration = int(extra_args[0])
        except (ValueError, IndexError):
            pass

    engine.set_stance(stance_name, reason='manual', duration_minutes=duration)
    current = engine.get_current_stance()

    message = f"✅ {current['emoji']} <b>{current['display_name']}</b>\n"
    message += f"Scan interval: {current['scan_interval']}s\n"

    if duration:
        message += f"⏰ Auto-resume in {duration}m"
    else:
        message += "🔒 Manual (use /stance auto to resume)"

    send_msg(message)


def _handle_auto(engine: Any, send_msg: Callable):
    """Resume automatic stance evaluation"""
    engine.resume_auto()
    current = engine.get_current_stance()

    message = f"✅ Auto mode resumed\n\n"
    message += f"Current: {current['emoji']} <b>{current['display_name']}</b>\n"
    message += f"Scan interval: {current['scan_interval']}s"

    send_msg(message)


def _handle_history(send_msg: Callable, get_db: Callable):
    """Show recent stance changes"""
    conn = get_db()
    try:
        cursor = conn.execute("""
            SELECT from_stance, to_stance, trigger_reason,
                   datetime(timestamp) as time
            FROM stance_history
            WHERE device_hostname = 'lepotato'
            ORDER BY timestamp DESC
            LIMIT 10
        """)

        rows = cursor.fetchall()
    except Exception as e:
        send_msg(f"❌ Error: {e}")
        return
    finally:
        conn.close()

    if not rows:
        send_msg("📊 No stance history yet")
        return

    # Emoji map
    emoji = {
        'dormant': '🟢', 'ambient': '🔵', 'attentive': '🟡',
        'vigilant': '🟠', 'guardian': '🔴', 'init': '⚪'
    }

    message = "📊 <b>Stance History</b>\n\n"

    for row in rows:
        from_s = row[0] or 'init'
        to_s = row[1]
        reason = row[2]
        time_str = row[3][5:16] if row[3] else '?'  # MM-DD HH:MM

        from_e = emoji.get(from_s, '⚪')
        to_e = emoji.get(to_s, '⚪')

        message += f"{from_e}→{to_e} <b>{to_s}</b>\n"
        message += f"   {time_str} • {reason}\n"

    send_msg(message)


def _handle_triggers(send_msg: Callable):
    """Show what triggers each stance"""
    send_msg(
        "🎯 <b>Stance Triggers</b>\n\n"
        "🟢 <b>Dormant</b>\n"
        "• Night hours (10pm-7am)\n"
        "• User away + no activity\n"
        "• Manual /stance dormant\n\n"
        "🔵 <b>Ambient</b>\n"
        "• Default daytime stance\n"
        "• User home, normal activity\n\n"
        "🟡 <b>Attentive</b>\n"
        "• New unknown device\n"
        "• User actively scanning\n"
        "• Unusual network activity\n\n"
        "🟠 <b>Vigilant</b>\n"
        "• Multiple unknowns detected\n"
        "• Suspicious behavior patterns\n"
        "• User away + activity spike\n\n"
        "🔴 <b>Guardian</b>\n"
        "• Active threat detected\n"
        "• Rogue AP / Evil twin\n"
        "• Breach attempt\n"
        "• Manual emergency mode"
    )

