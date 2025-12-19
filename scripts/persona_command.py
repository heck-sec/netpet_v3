#!/usr/bin/env python3
"""
/persona command - Interact with device personas

View stats, see conversation logs, chat with your devices.
"""

import os
import sys
import sqlite3
from datetime import datetime, timedelta

sys.path.insert(0, '/opt/netpet')

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')
LOG_PATH = '/opt/netpet/logs/persona.log'

HELP_TEXT = """🐾 Persona Commands

/persona - Show all device personas
/persona log - Recent conversations
/persona log 20 - Last 20 messages
/persona <device> - Stats for specific device
/persona vocab - Vocabulary unlock chart

Devices: commander, scout, sentinel"""

VOCAB_CHART = """📖 Vocabulary Evolution

Level 0-24:  ∴ λ ψ ∞ ⊕ ⊖ △ ◯ ◇
Level 25:   ◯→safe
Level 30:   ⊕→good, ⊖→danger
Level 35:   △→alert
Level 40:   ψ→watching, ▽→resting
Level 45:   →→to, ←→from
Level 50:   λ→where, ☽→night, ☀→day
Level 55:   ◇→friend
Level 60:   ∴→because
Level 70:   ∞→always

At level 80+, personas speak in full sentences."""

def get_all_personas():
    """Get all device personas"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''SELECT device_id, name, vocabulary_level, experience_points, 
                 birth_timestamp, last_spoke FROM device_personas''')
    rows = c.fetchall()
    conn.close()
    return rows

def get_persona_stats(device_id):
    """Get detailed stats for one persona"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''SELECT name, vocabulary_level, experience_points, birth_timestamp, last_spoke 
                 FROM device_personas WHERE device_id = ?''', (device_id,))
    row = c.fetchone()
    
    if not row:
        conn.close()
        return None
    
    # Get message count
    c.execute('SELECT COUNT(*) FROM persona_dialogue WHERE speaker = ?', (device_id,))
    msg_count = c.fetchone()[0]
    
    # Get recent messages
    c.execute('''SELECT message, context, timestamp FROM persona_dialogue 
                 WHERE speaker = ? ORDER BY id DESC LIMIT 5''', (device_id,))
    recent = c.fetchall()
    
    conn.close()
    
    return {
        'name': row[0],
        'level': row[1],
        'xp': row[2],
        'birth': row[3],
        'last_spoke': row[4],
        'messages': msg_count,
        'recent': recent
    }

def get_conversation_log(limit=10):
    """Get recent persona dialogue"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''SELECT speaker, message, context, timestamp 
                 FROM persona_dialogue ORDER BY id DESC LIMIT ?''', (limit,))
    rows = c.fetchall()
    conn.close()
    return list(reversed(rows))  # Chronological order

def get_level_title(level):
    """Get title based on level"""
    if level >= 80:
        return "Awakened"
    elif level >= 60:
        return "Speaking"
    elif level >= 40:
        return "Learning"
    elif level >= 20:
        return "Emerging"
    else:
        return "Nascent"

def handle_persona(args: str) -> str:
    """Handle /persona command"""
    args = args.strip().lower() if args else ''
    parts = args.split()
    
    if not args or args == 'help':
        return format_all_personas()
    
    if args == 'vocab' or args == 'vocabulary':
        return VOCAB_CHART
    
    if parts[0] == 'log':
        limit = 10
        if len(parts) > 1 and parts[1].isdigit():
            limit = min(int(parts[1]), 50)
        return format_log(limit)
    
    # Specific device
    if args in ['commander', 'scout', 'sentinel']:
        return format_persona_detail(args)
    
    return HELP_TEXT

def format_all_personas() -> str:
    """Format overview of all personas"""
    personas = get_all_personas()
    
    if not personas:
        return "🐾 No personas yet. Devices need to speak first!"
    
    lines = ["🐾 Device Personas\n"]
    
    for device_id, name, level, xp, birth, last_spoke in personas:
        title = get_level_title(level)
        emoji = "🟢" if last_spoke and "today" in str(last_spoke).lower() else "🔵"
        
        # Progress bar
        bar_filled = min(10, level // 10)
        bar = "█" * bar_filled + "░" * (10 - bar_filled)
        
        lines.append(f"{emoji} **{name}** [{title}]")
        lines.append(f"   Level {level} [{bar}] {xp} XP")
    
    lines.append(f"\n📜 /persona log - see conversations")
    lines.append(f"📖 /persona vocab - vocabulary chart")
    
    return '\n'.join(lines)

def format_persona_detail(device_id: str) -> str:
    """Format detailed persona stats"""
    stats = get_persona_stats(device_id)
    
    if not stats:
        return f"❌ No persona for {device_id}"
    
    title = get_level_title(stats['level'])
    bar_filled = min(10, stats['level'] // 10)
    bar = "█" * bar_filled + "░" * (10 - bar_filled)
    
    lines = [f"🐾 **{stats['name']}** - {title}\n"]
    lines.append(f"📊 Level {stats['level']} [{bar}]")
    lines.append(f"⭐ {stats['xp']} XP")
    lines.append(f"💬 {stats['messages']} messages")
    
    if stats['birth']:
        lines.append(f"🎂 Born: {stats['birth'][:10]}")
    
    if stats['recent']:
        lines.append(f"\n📜 Recent:")
        for msg, ctx, ts in stats['recent'][:5]:
            time_str = ts[11:16] if ts else ""
            lines.append(f"  [{time_str}] {msg}")
    
    return '\n'.join(lines)

def format_log(limit: int) -> str:
    """Format conversation log"""
    log = get_conversation_log(limit)
    
    if not log:
        return "📜 No conversations yet"
    
    lines = [f"📜 Last {len(log)} messages\n"]
    
    for speaker, message, context, timestamp in log:
        time_str = timestamp[11:16] if timestamp else ""
        lines.append(f"[{time_str}] [{speaker}]: {message}")
    
    return '\n'.join(lines)

if __name__ == '__main__':
    args = ' '.join(sys.argv[1:]) if len(sys.argv) > 1 else ''
    print(handle_persona(args))

