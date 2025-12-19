#!/usr/bin/env python3
"""
/xp command - View XP, level, and achievements
"""

import logging
from typing import List

logger = logging.getLogger(__name__)


def handle_xp(args: str, send_message) -> None:
    """Main entry point for /xp command"""
    args = args.strip().lower()
    
    if not args or args == 'status':
        _show_status(send_message)
    elif args == 'achievements' or args == 'ach':
        _show_achievements(send_message)
    elif args == 'history':
        _show_history(send_message)
    elif args == 'leaderboard' or args == 'lb':
        _show_leaderboard(send_message)
    elif args.startswith('grant '):
        # Admin: /xp grant <action>
        action = args.replace('grant ', '').strip()
        _grant_xp(action, send_message)
    else:
        _show_help(send_message)


def _show_status(send_message) -> None:
    """Show current XP and level"""
    try:
        from core.xp_system import get_stats, get_next_level_xp
        
        stats = get_stats()
        xp = stats['total_xp']
        level = stats['level']
        level_name = stats['level_name']
        level_icon = stats['level_icon']
        next_xp = stats.get('next_level_xp')
        streak = stats.get('current_streak', 0)
        ach_earned = stats.get('achievements_earned', 0)
        ach_total = stats.get('achievements_total', 0)
        
        # Progress bar
        if next_xp:
            # Find current level threshold
            from core.xp_system import LEVELS
            current_threshold = 0
            for thresh, _, _ in LEVELS:
                if xp >= thresh:
                    current_threshold = thresh
            
            progress = (xp - current_threshold) / (next_xp - current_threshold)
            bar_filled = int(progress * 10)
            bar_empty = 10 - bar_filled
            progress_bar = '█' * bar_filled + '░' * bar_empty
            progress_text = f"\n{progress_bar} {xp}/{next_xp} XP"
        else:
            progress_text = "\n🏆 MAX LEVEL"
        
        msg = f"""🎮 <b>NetPet XP</b>

{level_icon} <b>Level {level}: {level_name}</b>
{progress_text}

⭐ <b>Total XP:</b> {xp:,}
🔥 <b>Streak:</b> {streak} days
🏅 <b>Achievements:</b> {ach_earned}/{ach_total}

<b>Commands:</b>
<code>/xp achievements</code> - View all
<code>/xp history</code> - Recent XP"""
        
        send_message(msg)
        
    except Exception as e:
        logger.error(f"XP status error: {e}")
        send_message(f"❌ Error loading XP: {e}")


def _show_achievements(send_message) -> None:
    """Show all achievements"""
    try:
        from core.xp_system import get_achievements
        
        achievements = get_achievements()
        
        # Group by tier
        tiers = {'privacy': [], 'hunter': [], 'hacker': []}
        for ach in achievements:
            tier = ach.get('tier', 'hunter')
            tiers.setdefault(tier, []).append(ach)
        
        msg = "🏆 <b>Achievements</b>\n\n"
        
        tier_names = {'privacy': '🛡️ Privacy', 'hunter': '🎯 Hunter', 'hacker': '💀 Hacker'}
        
        for tier_key, tier_name in tier_names.items():
            tier_achs = tiers.get(tier_key, [])
            if not tier_achs:
                continue
            
            msg += f"<b>{tier_name}</b>\n"
            for ach in tier_achs:
                status = '✅' if ach['earned'] else '🔒'
                msg += f"{status} {ach['icon']} {ach['name']}\n"
                msg += f"    <i>{ach['description']}</i>\n"
            msg += "\n"
        
        send_message(msg)
        
    except Exception as e:
        logger.error(f"Achievements error: {e}")
        send_message(f"❌ Error: {e}")


def _show_history(send_message) -> None:
    """Show recent XP earnings"""
    try:
        import sqlite3
        conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        
        cur.execute("""
            SELECT action, xp_earned, details, earned_at 
            FROM xp_history 
            ORDER BY earned_at DESC LIMIT 15
        """)
        rows = cur.fetchall()
        conn.close()
        
        if not rows:
            send_message("📜 No XP history yet. Start scanning!")
            return
        
        msg = "📜 <b>Recent XP</b>\n\n"
        for row in rows:
            action = row['action'].replace('_', ' ').title()
            xp = row['xp_earned']
            time = row['earned_at'][:16] if row['earned_at'] else ''
            msg += f"+{xp} ⭐ {action}\n"
        
        send_message(msg)
        
    except Exception as e:
        send_message(f"❌ Error: {e}")


def _show_leaderboard(send_message) -> None:
    """Placeholder for future multiplayer"""
    send_message("🏆 <b>Leaderboard</b>\n\n<i>Coming soon - multiplayer mode!</i>")


def _grant_xp(action: str, send_message) -> None:
    """Admin grant XP for testing"""
    try:
        from core.xp_system import award_xp
        result = award_xp(action)
        
        if result.get('success'):
            msg = f"✅ +{result['xp_earned']} XP ({action})\n"
            msg += f"Total: {result['total_xp']:,} XP | Level {result['level']}"
            
            if result.get('leveled_up'):
                msg += f"\n\n🎉 <b>LEVEL UP!</b> → {result['level_icon']} {result['level_name']}"
            
            for ach in result.get('new_achievements', []):
                msg += f"\n\n🏆 <b>Achievement Unlocked!</b>\n{ach['icon']} {ach['name']} (+{ach['xp_reward']} XP)"
            
            send_message(msg)
        else:
            send_message(f"❌ {result.get('reason', 'Unknown error')}")
            
    except Exception as e:
        send_message(f"❌ Error: {e}")


def _show_help(send_message) -> None:
    send_message("""🎮 <b>/xp - Gamification</b>

<code>/xp</code> - Show level & XP
<code>/xp achievements</code> - All achievements
<code>/xp history</code> - Recent XP earned
<code>/xp leaderboard</code> - Rankings (soon)

<b>Earn XP by:</b>
• Finding trackers/spyware
• Classifying devices
• Daily scans
• Closing accounts
• Improving OPSEC""")

