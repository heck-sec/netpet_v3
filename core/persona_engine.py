#!/usr/bin/env python3
"""
NetPet Persona Engine - Device personalities that communicate in symbols → words

Each device has a persona that:
- Starts with symbols, evolves to words over time
- Reacts to network events  
- "Talks" to siblings through shared log
- Has distinct personality traits
"""

import os
import sys
import json
import random
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')
LOG_PATH = '/opt/netpet/logs/persona.log'

# Symbol vocabulary with meanings (level 0 = pure symbol, higher = words)
VOCABULARY = {
    '∴': {'meaning': 'therefore/because', 'word': 'because', 'unlock': 60},
    'λ': {'meaning': 'where/location', 'word': 'where', 'unlock': 50},
    'ψ': {'meaning': 'watching/aware', 'word': 'watching', 'unlock': 40},
    '∞': {'meaning': 'always/eternal', 'word': 'always', 'unlock': 70},
    '⊕': {'meaning': 'good/positive', 'word': 'good', 'unlock': 30},
    '⊖': {'meaning': 'bad/negative', 'word': 'danger', 'unlock': 30},
    '△': {'meaning': 'alert/new', 'word': 'alert', 'unlock': 35},
    '◯': {'meaning': 'peace/safe', 'word': 'safe', 'unlock': 25},
    '?': {'meaning': 'questioning', 'word': '?', 'unlock': 0},
    '!': {'meaning': 'emphasis', 'word': '!', 'unlock': 0},
    '...': {'meaning': 'contemplating', 'word': '...', 'unlock': 0},
    '→': {'meaning': 'toward/to', 'word': 'to', 'unlock': 45},
    '←': {'meaning': 'from/returning', 'word': 'from', 'unlock': 45},
    '◇': {'meaning': 'sibling/friend', 'word': 'friend', 'unlock': 55},
    '▽': {'meaning': 'sleep/rest', 'word': 'resting', 'unlock': 40},
    '☽': {'meaning': 'night/dark', 'word': 'night', 'unlock': 50},
    '☀': {'meaning': 'day/active', 'word': 'day', 'unlock': 50},
}

# Device personalities (affects symbol selection weights)
DEVICE_PERSONAS = {
    'commander': {
        'name': 'Commander',
        'traits': {'protective': 0.8, 'verbose': 0.6, 'curious': 0.5},
        'favorite_symbols': ['ψ', '◯', '∴'],
        'voice': 'steady, watchful'
    },
    'scout': {
        'name': 'Scout', 
        'traits': {'curious': 0.9, 'adventurous': 0.8, 'playful': 0.4},
        'favorite_symbols': ['△', 'λ', '?'],
        'voice': 'eager, questioning'
    },
    'sentinel': {
        'name': 'Sentinel',
        'traits': {'vigilant': 0.9, 'quiet': 0.7, 'protective': 0.6},
        'favorite_symbols': ['ψ', '∞', '◯'],
        'voice': 'calm, eternal'
    }
}

def init_persona_tables():
    """Create persona tables if not exist"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS device_personas (
        device_id TEXT PRIMARY KEY,
        name TEXT,
        birth_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        vocabulary_level INTEGER DEFAULT 0,
        traits TEXT,
        experience_points INTEGER DEFAULT 0,
        last_spoke TIMESTAMP
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS persona_dialogue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        speaker TEXT,
        listener TEXT,
        message TEXT,
        context TEXT,
        raw_meaning TEXT
    )''')
    
    conn.commit()
    conn.close()
    return True

def get_device_id():
    """Determine which device we're running on"""
    hostname = os.popen('hostname').read().strip().lower()
    if 'scout' in hostname:
        return 'scout'
    elif 'pizero' in hostname or 'sentinel' in hostname:
        return 'sentinel'
    else:
        return 'commander'

def get_persona(device_id):
    """Get or create persona for device"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('SELECT vocabulary_level, experience_points FROM device_personas WHERE device_id = ?', (device_id,))
    row = c.fetchone()

    if not row:
        # Create new persona
        persona = DEVICE_PERSONAS.get(device_id, DEVICE_PERSONAS['commander'])
        c.execute('''INSERT INTO device_personas (device_id, name, traits, vocabulary_level, experience_points)
                     VALUES (?, ?, ?, 0, 0)''', (device_id, persona['name'], json.dumps(persona['traits'])))
        conn.commit()
        vocab_level = 0
    else:
        vocab_level = row[0]

    conn.close()
    return vocab_level

# XP rewards for different events
XP_REWARDS = {
    'new_device': 5,
    'scan_complete': 2,
    'sibling_online': 8,
    'sibling_offline': 3,
    'user_interaction': 10,
    'night_watch': 5,      # Staying up watching
    'survived_day': 20,    # 24hr uptime bonus
    'idle': 1,
}

def add_xp(device_id, event_type, amount=None):
    """Add XP and check for level up"""
    if amount is None:
        amount = XP_REWARDS.get(event_type, 1)

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute('SELECT experience_points, vocabulary_level FROM device_personas WHERE device_id = ?', (device_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return 0, False

    old_xp, old_level = row
    new_xp = old_xp + amount

    # Level calculation: every 100 XP = 10 vocabulary levels (max 100)
    new_level = min(100, (new_xp // 10))
    leveled_up = new_level > old_level

    c.execute('UPDATE device_personas SET experience_points = ?, vocabulary_level = ? WHERE device_id = ?',
              (new_xp, new_level, device_id))
    conn.commit()
    conn.close()

    return new_level, leveled_up

def get_persona_stats(device_id):
    """Get full persona stats"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''SELECT name, vocabulary_level, experience_points, birth_timestamp, last_spoke
                 FROM device_personas WHERE device_id = ?''', (device_id,))
    row = c.fetchone()
    conn.close()

    if not row:
        return None

    return {
        'name': row[0],
        'level': row[1],
        'xp': row[2],
        'xp_to_next': (((row[1] // 10) + 1) * 100) - row[2],  # XP needed for next 10 levels
        'birth': row[3],
        'last_spoke': row[4]
    }

def symbolize(meaning, vocab_level):
    """Convert meaning to symbol or word based on vocabulary level"""
    for symbol, data in VOCABULARY.items():
        if data['meaning'].startswith(meaning.split('/')[0]):
            if vocab_level >= data['unlock']:
                return data['word']
            return symbol
    return meaning

def speak(context, listener='all'):
    """Generate and log a persona message based on context"""
    device_id = get_device_id()
    vocab_level = get_persona(device_id)
    persona = DEVICE_PERSONAS.get(device_id, DEVICE_PERSONAS['commander'])
    
    # Build message from context
    message_parts = []
    raw_meaning = []
    
    # Context-based symbol selection
    if 'new_device' in context:
        message_parts.extend(['△', '?'])
        raw_meaning.extend(['alert', 'questioning'])
    elif 'scan_complete' in context:
        message_parts.extend(['ψ', '◯'])
        raw_meaning.extend(['watching', 'safe'])
    elif 'sibling_online' in context:
        message_parts.extend(['◇', '⊕'])
        raw_meaning.extend(['friend', 'good'])
    elif 'sibling_offline' in context:
        message_parts.extend(['◇', 'λ', '?'])
        raw_meaning.extend(['friend', 'where', 'questioning'])
    elif 'night' in context or datetime.now().hour < 6:
        message_parts.extend(['☽', 'ψ', '...'])
        raw_meaning.extend(['night', 'watching', 'contemplating'])
    else:
        # Add favorite symbols with some randomness
        for sym in random.sample(persona['favorite_symbols'], min(2, len(persona['favorite_symbols']))):
            message_parts.append(sym)
            raw_meaning.append(VOCABULARY.get(sym, {}).get('meaning', '?'))
    
    # Convert based on vocab level
    final_message = ' '.join([symbolize(VOCABULARY.get(s, {}).get('meaning', s), vocab_level) 
                              if s in VOCABULARY else s for s in message_parts])
    
    # Log to file
    timestamp = datetime.now().strftime('%H:%M')
    log_line = f"[{timestamp}] [{persona['name'].lower()}]: {final_message}\n"
    
    Path(LOG_PATH).parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, 'a') as f:
        f.write(log_line)
    
    # Save to DB
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''INSERT INTO persona_dialogue (speaker, listener, message, context, raw_meaning)
                 VALUES (?, ?, ?, ?, ?)''',
              (device_id, listener, final_message, context, ', '.join(raw_meaning)))
    c.execute('UPDATE device_personas SET last_spoke = CURRENT_TIMESTAMP WHERE device_id = ?', (device_id,))
    conn.commit()
    conn.close()

    # Award XP based on context
    event_type = context.split(':')[0] if ':' in context else context
    new_level, leveled_up = add_xp(device_id, event_type)

    # If leveled up, announce it!
    if leveled_up:
        level_msg = f"[{timestamp}] [{persona['name'].lower()}]: ⊕ ⊕ ⊕ ... (level {new_level})\n"
        with open(LOG_PATH, 'a') as f:
            f.write(level_msg)

    return log_line.strip()

if __name__ == '__main__':
    init_persona_tables()
    context = sys.argv[1] if len(sys.argv) > 1 else 'idle'
    print(speak(context))

    # Show stats
    device_id = get_device_id()
    stats = get_persona_stats(device_id)
    if stats:
        print(f"[{stats['name']}] Level {stats['level']} | XP: {stats['xp']} | Next level in {stats['xp_to_next']} XP")

