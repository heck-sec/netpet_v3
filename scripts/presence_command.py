#!/usr/bin/env python3
"""
Presence Command Handler - Home/Away status and management

Usage:
    /presence           - Show current presence state
    /presence history   - Show recent presence changes
    /presence add <uid> - Add device as presence indicator
    /presence remove <uid> - Remove device from indicators
    /away               - Manually mark as away
    /home               - Manually mark as home
"""

import sqlite3
from datetime import datetime
from typing import List, Callable

DB_PATH = "/opt/netpet/db/grimoire.db"


def handle_presence_command(args: List[str], send_msg: Callable, get_db: Callable) -> None:
    """Handle /presence command"""
    conn = get_db() if get_db else sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    if not args:
        # Show current status
        cursor.execute("SELECT state, confidence, changed_at, source, evidence FROM presence_state WHERE id = 1")
        state = cursor.fetchone()
        
        if not state:
            send_msg("❓ Presence state not initialized")
            conn.close()
            return
        
        emoji = {'home': '🏠', 'away': '🚗', 'unknown': '❓'}.get(state['state'], '❓')
        conf_bar = '█' * int(state['confidence'] * 10) + '░' * (10 - int(state['confidence'] * 10))
        
        msg = f"{emoji} <b>Presence: {state['state'].upper()}</b>\n\n"
        msg += f"Confidence: {conf_bar} {int(state['confidence']*100)}%\n"
        msg += f"Since: {state['changed_at'][:16] if state['changed_at'] else 'Unknown'}\n"
        msg += f"Source: {state['source'] or 'Unknown'}\n"
        
        # Get indicators
        cursor.execute("""
            SELECT d.id, d.mac, dd.custom_name, pi.indicator_type, pi.weight, d.last_seen
            FROM presence_indicators pi
            JOIN devices d ON pi.device_id = d.id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            ORDER BY pi.weight DESC
        """)
        indicators = cursor.fetchall()
        
        if indicators:
            msg += "\n<b>📱 Presence Indicators</b>\n"
            for ind in indicators:
                name = ind['custom_name'] or ind['mac'][-8:]
                last = ind['last_seen'][:16] if ind['last_seen'] else 'Never'
                msg += f"  {ind['indicator_type']}: {name} (w:{ind['weight']}) - {last}\n"
        
        msg += "\n💡 /presence add <uid> to add indicator"
        send_msg(msg)
        
    elif args[0].lower() == 'history':
        cursor.execute("""
            SELECT state, timestamp, duration_seconds, source 
            FROM presence_history 
            ORDER BY timestamp DESC LIMIT 10
        """)
        history = cursor.fetchall()
        
        if not history:
            send_msg("📊 No presence history yet")
        else:
            msg = "📊 <b>Presence History</b>\n\n"
            for h in history:
                emoji = {'home': '🏠', 'away': '🚗'}.get(h['state'], '❓')
                dur = h['duration_seconds'] or 0
                if dur > 3600:
                    dur_str = f"{dur//3600}h {(dur%3600)//60}m"
                else:
                    dur_str = f"{dur//60}m"
                msg += f"{emoji} {h['state']} for {dur_str}\n"
            send_msg(msg)
            
    elif args[0].lower() == 'add' and len(args) > 1:
        uid = args[1].upper()
        cursor.execute("""
            SELECT d.id, d.mac, dd.custom_name FROM devices d
            LEFT JOIN device_details dd ON d.id = dd.device_id
            WHERE d.uid = ? OR d.mac LIKE ?
        """, (uid, f'%{uid}'))
        device = cursor.fetchone()
        
        if not device:
            send_msg(f"❌ Device {uid} not found")
        else:
            cursor.execute("""
                INSERT OR REPLACE INTO presence_indicators (device_id, indicator_type, weight)
                VALUES (?, 'device', 1.0)
            """, (device['id'],))
            conn.commit()
            name = device['custom_name'] or device['mac']
            send_msg(f"✅ Added {name} as presence indicator")
            
    elif args[0].lower() == 'remove' and len(args) > 1:
        uid = args[1].upper()
        cursor.execute("DELETE FROM presence_indicators WHERE device_id IN (SELECT id FROM devices WHERE uid = ? OR mac LIKE ?)", (uid, f'%{uid}'))
        conn.commit()
        send_msg(f"✅ Removed {uid} from presence indicators")
    
    conn.close()


def handle_away_command(args: List[str], send_msg: Callable, get_db: Callable) -> None:
    """Manually mark as away"""
    conn = get_db() if get_db else sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        UPDATE presence_state SET state = 'away', confidence = 1.0, 
        changed_at = CURRENT_TIMESTAMP, source = 'manual', evidence = 'User command'
        WHERE id = 1
    """)
    cursor.execute("""
        INSERT INTO settings (key, value, updated_at)
        VALUES ('stance', 'vigilant', CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = 'vigilant', updated_at = CURRENT_TIMESTAMP
    """)
    conn.commit()
    conn.close()
    send_msg("🚗 <b>Marked as AWAY</b>\nStance: vigilant")


def handle_home_command(args: List[str], send_msg: Callable, get_db: Callable) -> None:
    """Manually mark as home"""
    conn = get_db() if get_db else sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        UPDATE presence_state SET state = 'home', confidence = 1.0,
        changed_at = CURRENT_TIMESTAMP, source = 'manual', evidence = 'User command'
        WHERE id = 1
    """)
    cursor.execute("""
        INSERT INTO settings (key, value, updated_at)
        VALUES ('stance', 'ambient', CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET value = 'ambient', updated_at = CURRENT_TIMESTAMP
    """)
    conn.commit()
    conn.close()
    send_msg("🏠 <b>Marked as HOME</b>\nStance: ambient")

