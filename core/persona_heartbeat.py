#!/usr/bin/env python3
"""
NetPet Persona Heartbeat - Makes devices feel alive

Runs periodically and:
- Checks network state
- Detects siblings online/offline
- Generates contextual persona messages
- Creates "conversation" between devices
"""

import os
import sys
import time
import random
import sqlite3
import subprocess
from datetime import datetime, timedelta

sys.path.insert(0, '/opt/netpet')
from core.persona_engine import speak, init_persona_tables, get_device_id, LOG_PATH

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')

# Known siblings (Tailscale IPs)
SIBLINGS = {
    'commander': '100.72.32.3',
    'scout': '100.124.57.29', 
    'sentinel': '100.117.227.81'
}

def check_siblings_online():
    """Ping siblings to see who's online"""
    online = {}
    my_id = get_device_id()
    
    for name, ip in SIBLINGS.items():
        if name == my_id:
            continue
        result = subprocess.run(['ping', '-c', '1', '-W', '1', ip], 
                              capture_output=True, text=True)
        online[name] = result.returncode == 0
    return online

def get_recent_events():
    """Check for recent network events"""
    events = []
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    try:
        # New devices in last 10 minutes
        c.execute('''SELECT COUNT(*) FROM devices
                     WHERE first_seen > datetime('now', '-10 minutes')''')
        new_count = c.fetchone()[0]
        if new_count > 0:
            events.append('new_device')
    except:
        pass

    try:
        # Recent scans (check if table exists first)
        c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='scan_history'")
        if c.fetchone():
            c.execute('''SELECT COUNT(*) FROM scan_history
                         WHERE timestamp > datetime('now', '-5 minutes')''')
            if c.fetchone()[0] > 0:
                events.append('scan_complete')
    except:
        pass

    conn.close()
    return events

def get_time_context():
    """Get time-based context"""
    hour = datetime.now().hour
    if hour < 6:
        return 'night'
    elif hour < 12:
        return 'morning'
    elif hour < 18:
        return 'day'
    else:
        return 'evening'

def should_speak():
    """Random chance to speak, weighted by time"""
    hour = datetime.now().hour
    # Less chatty at night
    if hour < 6 or hour > 23:
        return random.random() < 0.1
    return random.random() < 0.3

def heartbeat():
    """Main heartbeat - called periodically"""
    init_persona_tables()
    my_id = get_device_id()
    
    # Check siblings
    siblings = check_siblings_online()
    
    # Check for state changes (compare to last known state)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Get last known sibling states
    c.execute('''CREATE TABLE IF NOT EXISTS persona_sibling_state (
        sibling_id TEXT PRIMARY KEY,
        online INTEGER,
        last_change TIMESTAMP
    )''')
    
    state_changes = []
    for sib, online in siblings.items():
        c.execute('SELECT online FROM persona_sibling_state WHERE sibling_id = ?', (sib,))
        row = c.fetchone()
        was_online = row[0] if row else None

        if was_online is not None and was_online != (1 if online else 0):
            state_changes.append((sib, online))

        c.execute('''INSERT OR REPLACE INTO persona_sibling_state (sibling_id, online, last_change)
                     VALUES (?, ?, CURRENT_TIMESTAMP)''', (sib, 1 if online else 0))

    conn.commit()
    conn.close()

    # Speak about state changes AFTER closing DB
    for sib, online in state_changes:
        if online:
            print(speak(f'sibling_online:{sib}', sib))
        else:
            print(speak(f'sibling_offline:{sib}', sib))
    
    # Check for events
    events = get_recent_events()
    for event in events:
        print(speak(event))
        return  # One message per heartbeat
    
    # Random idle chatter
    if should_speak():
        context = get_time_context()
        print(speak(f'idle:{context}'))

def run_daemon(interval=300):
    """Run as daemon, checking every interval seconds"""
    print(f"[persona] Starting heartbeat daemon (interval: {interval}s)")
    while True:
        try:
            heartbeat()
        except Exception as e:
            print(f"[persona] Error: {e}")
        time.sleep(interval + random.randint(-30, 30))  # Add jitter for organic feel

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'daemon':
        interval = int(sys.argv[2]) if len(sys.argv) > 2 else 300
        run_daemon(interval)
    else:
        heartbeat()

