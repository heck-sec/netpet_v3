#!/usr/bin/env python3
"""
NetPet /foundation command - Gateway to Foundation engines
Frontend personality: persona, mood, speak, devices

The Foundation is NetPet's personality layer - how it communicates,
its mood, and the face it shows to users.

Usage:
    /foundation             - Show Foundation status
    /foundation mood        - Current NetPet mood/state
    /foundation persona     - Personality configuration
    /foundation speak       - Make NetPet speak
    /foundation devices     - Device overview through Foundation lens
"""

import sqlite3
from typing import List, Callable, Optional
from datetime import datetime

DB_PATH = '/opt/netpet/db/grimoire.db'

# Try to import engines
try:
    from core.persona_engine import PersonaEngine
    PERSONA_AVAILABLE = True
except ImportError:
    PERSONA_AVAILABLE = False

try:
    from core.game_engine import GameEngine
    GAME_AVAILABLE = True
except ImportError:
    GAME_AVAILABLE = False

try:
    from core.aether import NarrativeEngine
    NARRATIVE_AVAILABLE = True
except ImportError:
    NARRATIVE_AVAILABLE = False


def handle_foundation_command(args: List[str], send_msg: Callable, get_db: Callable = None):
    """Handle /foundation command - gateway to personality layer"""
    
    if not args:
        _handle_status(send_msg)
        return
    
    subcmd = args[0].lower()
    
    if subcmd == 'status':
        _handle_status(send_msg)
    elif subcmd == 'mood':
        _handle_mood(send_msg)
    elif subcmd == 'persona':
        _handle_persona(send_msg)
    elif subcmd == 'speak':
        _handle_speak(args[1:], send_msg)
    elif subcmd == 'devices':
        _handle_devices(send_msg)
    elif subcmd == 'stage':
        _handle_stage(send_msg)
    else:
        send_msg(
            "🏛️ <b>Foundation Commands</b>\n\n"
            "/foundation - Status overview\n"
            "/foundation mood - NetPet's current mood\n"
            "/foundation persona - Personality state\n"
            "/foundation speak [topic] - Make NetPet speak\n"
            "/foundation stage - Narrative progression\n"
            "/foundation devices - Device summary"
        )


def _handle_status(send_msg: Callable):
    """Show Foundation status - personality engines state"""
    msg = "🏛️ <b>Foundation Status</b>\n\n"
    
    # Engine availability
    msg += "<b>Engines:</b>\n"
    msg += f"  {'✅' if PERSONA_AVAILABLE else '❌'} PersonaEngine\n"
    msg += f"  {'✅' if GAME_AVAILABLE else '❌'} GameEngine\n"
    msg += f"  {'✅' if NARRATIVE_AVAILABLE else '❌'} NarrativeEngine\n\n"
    
    if GAME_AVAILABLE:
        try:
            ge = GameEngine(DB_PATH)
            # Get player state
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT id FROM user_profiles LIMIT 1")
            profile = cursor.fetchone()
            conn.close()
            
            if profile:
                state = ge.get_player_state(profile['id'])
                msg += "<b>Player State:</b>\n"
                msg += f"  ⭐ Level: {state.get('level', 1)}\n"
                msg += f"  ✨ XP: {state.get('xp', 0)}\n"
                msg += f"  🎖️ Rank: {state.get('rank', 'Initiate')}\n"
        except Exception as e:
            msg += f"  ⚠️ Error: {e}\n"
    
    if PERSONA_AVAILABLE:
        try:
            pe = PersonaEngine()
            msg += "\n<b>Persona:</b>\n"
            msg += f"  Current vocabulary: {pe.get_vocabulary_level()} symbols\n"
        except Exception as e:
            msg += f"  ⚠️ Error: {e}\n"
    
    msg += "\n<i>Use /foundation mood to see current state</i>"
    send_msg(msg)


def _handle_mood(send_msg: Callable):
    """Show NetPet's current mood based on system state"""
    msg = "🏛️ <b>NetPet Mood</b>\n\n"
    
    # Analyze system state to determine mood
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # Recent activity
    cursor = conn.execute("""
        SELECT COUNT(*) as count FROM arp_scans 
        WHERE seen_at > datetime('now', '-1 hour')
    """)
    recent_scans = cursor.fetchone()['count']
    
    # Anomalies
    cursor.execute("""
        SELECT COUNT(*) as count FROM anomaly_log 
        WHERE detected_at > datetime('now', '-24 hours')
        AND severity IN ('high', 'critical')
    """)
    high_anomalies = cursor.fetchone()['count']
    
    # Unknown devices
    cursor.execute("""
        SELECT COUNT(*) as count FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE dc.device_type IS NULL OR dc.device_type = 'unknown'
    """)
    unknown_devices = cursor.fetchone()['count']
    
    conn.close()
    
    # Determine mood
    if high_anomalies > 3:
        mood = "⚠️ ALERT"
        mood_desc = "Something unusual is happening on the network."
        symbol = "𓁹 ∴ ⚡"  # Eye + therefore + lightning
    elif unknown_devices > 10:
        mood = "🤔 CURIOUS"
        mood_desc = "Many unknown entities. Much to learn."
        symbol = "∴ λ ?"  # Therefore + where + question
    elif recent_scans < 5:
        mood = "😴 DROWSY"
        mood_desc = "Network is quiet. Watching. Waiting."
        symbol = "⊙ ∴ ψ"  # Center + therefore + watching
    else:
        mood = "😊 CONTENT"
        mood_desc = "All systems normal. Network is familiar."
        symbol = "★ ∴ ⊕"  # Star + therefore + union
    
    msg += f"<b>Mood:</b> {mood}\n"
    msg += f"<b>State:</b> {mood_desc}\n"
    msg += f"<b>Symbol:</b> <code>{symbol}</code>\n\n"
    
    msg += "<b>Factors:</b>\n"
    msg += f"  📡 Recent activity: {recent_scans} scans/hr\n"
    msg += f"  ⚠️ High anomalies: {high_anomalies}\n"
    msg += f"  ❓ Unknown devices: {unknown_devices}\n"
    
    send_msg(msg)


def _handle_persona(send_msg: Callable):
    """Show NetPet personality configuration"""
    if not PERSONA_AVAILABLE:
        send_msg("❌ PersonaEngine not available")
        return
    
    try:
        pe = PersonaEngine()
        
        msg = "🏛️ <b>NetPet Persona</b>\n\n"
        
        # Vocabulary progression
        msg += "<b>Symbol Vocabulary:</b>\n"
        vocab = pe.VOCABULARY if hasattr(pe, 'VOCABULARY') else {}
        
        # Show first few symbols
        for symbol, info in list(vocab.items())[:8]:
            meaning = info.get('meaning', '?')
            word = info.get('word', '?')
            unlock = info.get('unlock', 0)
            msg += f"  <code>{symbol}</code> → {word} ({meaning})\n"
        
        if len(vocab) > 8:
            msg += f"  <i>...and {len(vocab) - 8} more</i>\n"
        
        msg += "\n<b>Communication Style:</b>\n"
        msg += "  Stage 1-3: Symbols only (𓁹 ∴ λ)\n"
        msg += "  Stage 4-6: Short phrases\n"
        msg += "  Stage 7-9: Full conversation\n"
        msg += "  Stage 10: Teacher/Guide\n"
        
        send_msg(msg)
    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _handle_speak(args: List[str], send_msg: Callable):
    """Make NetPet speak on a topic"""
    if NARRATIVE_AVAILABLE:
        try:
            ne = NarrativeEngine(DB_PATH)
            
            # Build context
            context = {
                'topic': ' '.join(args) if args else 'general',
                'time': datetime.now().isoformat(),
                'channel': 'telegram'
            }
            
            # Get player ID
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.execute("SELECT id FROM user_profiles LIMIT 1")
            profile = cursor.fetchone()
            conn.close()
            
            if profile:
                response = ne.generate_companion_response(profile[0], context)
                send_msg(f"🐾 {response}")
                return
        except Exception as e:
            pass  # Fall through to simple response
    
    # Simple fallback response
    topic = ' '.join(args) if args else 'silence'
    
    # Symbol-based responses
    responses = {
        'network': "𓁹 ∴ ⊕ — watching the connections",
        'security': "⚡ λ ψ — where danger lurks, I watch",
        'devices': "⊙ ★ ∴ — each light, a presence known",
        'silence': "𓁹 ... ∴ — seeing, therefore being",
        'general': "★ ⊕ 𓁹 — star union eye — all is one"
    }
    
    response = responses.get(topic, responses['general'])
    send_msg(f"🐾 <code>{response}</code>")


def _handle_stage(send_msg: Callable):
    """Show narrative progression stage"""
    if not NARRATIVE_AVAILABLE:
        send_msg("❌ NarrativeEngine not available - using fallback")
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # Get player game state
    cursor = conn.execute("""
        SELECT gp.*, up.username
        FROM game_profiles gp
        JOIN user_profiles up ON gp.profile_id = up.id
        LIMIT 1
    """)
    
    state = cursor.fetchone()
    conn.close()
    
    if not state:
        send_msg("🏛️ No player state found. Start with /game")
        return
    
    msg = "🏛️ <b>Narrative Stage</b>\n\n"
    
    level = state['level'] if state else 1
    xp = state['xp'] if state else 0
    
    # Determine stage
    if level <= 3:
        stage = "WHISPERS"
        desc = "NetPet speaks in symbols only"
        emoji = "🌑"
    elif level <= 6:
        stage = "WORDS"
        desc = "Short phrases emerge"
        emoji = "🌓"
    elif level <= 9:
        stage = "CONVERSATION"
        desc = "Full dialogue unlocked"
        emoji = "🌕"
    else:
        stage = "MANIFESTATION"
        desc = "Teacher and guide"
        emoji = "☀️"
    
    msg += f"{emoji} <b>Stage: {stage}</b>\n"
    msg += f"   {desc}\n\n"
    msg += f"⭐ Level: {level}\n"
    msg += f"✨ XP: {xp}\n"
    
    # XP to next level
    next_level_xp = level * 100
    remaining = max(0, next_level_xp - xp)
    msg += f"📈 To next level: {remaining} XP\n"
    
    send_msg(msg)


def _handle_devices(send_msg: Callable):
    """Show device summary through Foundation lens"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # Get device counts by type
    cursor = conn.execute("""
        SELECT 
            COALESCE(dc.device_type, 'unknown') as dtype,
            COUNT(*) as count
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE d.is_physical = 1
        GROUP BY dtype
        ORDER BY count DESC
    """)
    
    types = cursor.fetchall()
    
    # Total and recent
    cursor.execute("SELECT COUNT(*) FROM devices WHERE is_physical = 1")
    total = cursor.fetchone()[0]
    
    cursor.execute("""
        SELECT COUNT(*) FROM devices 
        WHERE is_physical = 1 
        AND last_seen > datetime('now', '-1 hour')
    """)
    recent = cursor.fetchone()[0]
    
    conn.close()
    
    type_emoji = {
        'netpet': '🐾', 'computer': '💻', 'mobile': '📱', 'phone': '📱',
        'router': '📡', 'iot': '🏠', 'gaming': '🎮', 'tv': '📺',
        'unknown': '❓', 'container': '📦'
    }
    
    msg = "🏛️ <b>Device Overview</b>\n\n"
    msg += f"📊 Total: {total} | Active: {recent}\n\n"
    
    for t in types[:10]:
        emoji = type_emoji.get(t['dtype'], '📶')
        msg += f"{emoji} {t['dtype']}: {t['count']}\n"
    
    msg += "\n<i>Use /devices for full list</i>"
    send_msg(msg)

