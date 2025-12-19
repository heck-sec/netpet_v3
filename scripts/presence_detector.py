#!/usr/bin/env python3
"""
NetPet Presence Detector - Home/Away Detection
Monitors phone WiFi presence + device patterns to determine if user is home.
Auto-adjusts stance when away (more vigilant).

Signals used:
1. Phone on WiFi (primary indicator)
2. Personal laptop on network
3. Other personal devices
4. Camera motion (future)

Run as: netpet-presence.service
"""

import os
import sys
import time
import sqlite3
import subprocess
import requests
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Tuple

DB_PATH = "/opt/netpet/db/grimoire.db"
CHECK_INTERVAL = 60  # Check every minute
AWAY_THRESHOLD = 300  # 5 min without phone = away
HOME_THRESHOLD = 30  # 30 sec with phone = home

# Telegram for alerts
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "-5085294926")


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")
    sys.stdout.flush()


def send_telegram(message: str) -> bool:
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        resp = requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}, timeout=10)
        return resp.status_code == 200
    except:
        return False


def get_presence_indicators() -> List[Dict]:
    """Get devices marked as presence indicators (your phone, laptop, etc)"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Get devices with trust_level=personal that are presence indicators
    cursor.execute("""
        SELECT d.id, d.mac, d.ip, d.last_seen, dd.custom_name, dd.hostname,
               COALESCE(pi.weight, 1.0) as weight,
               COALESCE(pi.indicator_type, 'device') as indicator_type
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_trust dt ON d.id = dt.device_id
        LEFT JOIN presence_indicators pi ON d.id = pi.device_id
        WHERE dt.trust_level = 'personal'
        ORDER BY pi.weight DESC NULLS LAST
    """)
    
    indicators = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return indicators


def check_device_online(mac: str) -> Tuple[bool, Optional[str]]:
    """Check if device is currently on network via ARP"""
    try:
        result = subprocess.run(['arp-scan', '--localnet', '-q'], capture_output=True, text=True, timeout=30)
        for line in result.stdout.split('\n'):
            if mac.lower() in line.lower():
                parts = line.split()
                if parts:
                    return True, parts[0]  # Return IP
        return False, None
    except:
        return False, None


def get_current_state() -> Dict:
    """Get current presence state"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT state, confidence, changed_at, source FROM presence_state WHERE id = 1")
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return dict(row)
    return {'state': 'unknown', 'confidence': 0.5, 'changed_at': None, 'source': None}


def set_presence_state(state: str, confidence: float, source: str, evidence: str):
    """Update presence state and log history"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get previous state for history
    cursor.execute("SELECT state, changed_at FROM presence_state WHERE id = 1")
    prev = cursor.fetchone()
    
    now = datetime.now()
    
    # Calculate duration if state changed
    if prev and prev[0] != state and prev[1]:
        try:
            prev_time = datetime.fromisoformat(prev[1].replace('Z', '+00:00').replace('+00:00', ''))
            duration = int((now - prev_time).total_seconds())
            
            # Log to history
            cursor.execute("""
                INSERT INTO presence_history (state, timestamp, duration_seconds, day_of_week, hour_of_day, source)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (prev[0], prev[1], duration, now.weekday(), now.hour, source))
            
            # Log event
            cursor.execute("""
                INSERT INTO presence_events (event_type, confidence, evidence_json)
                VALUES (?, ?, ?)
            """, (f"state_change_{prev[0]}_to_{state}", confidence, evidence))
        except:
            pass
    
    # Update current state
    cursor.execute("""
        UPDATE presence_state 
        SET state = ?, confidence = ?, changed_at = ?, source = ?, evidence = ?
        WHERE id = 1
    """, (state, confidence, now.isoformat(), source, evidence))
    
    conn.commit()
    conn.close()


def adjust_stance(state: str):
    """Adjust stance based on presence"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    if state == 'away':
        cursor.execute("""
            INSERT INTO settings (key, value, updated_at)
            VALUES ('stance', 'vigilant', CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET value = 'vigilant', updated_at = CURRENT_TIMESTAMP
        """)
        log("📊 Stance → vigilant (away)")
    elif state == 'home':
        cursor.execute("""
            INSERT INTO settings (key, value, updated_at)
            VALUES ('stance', 'ambient', CURRENT_TIMESTAMP)
            ON CONFLICT(key) DO UPDATE SET value = 'ambient', updated_at = CURRENT_TIMESTAMP
        """)
        log("📊 Stance → ambient (home)")

    conn.commit()
    conn.close()


# Track last seen times
last_phone_seen = None
state_change_pending = None


def main():
    global last_phone_seen, state_change_pending

    log("🏠 Presence Detector starting...")
    log(f"   Check interval: {CHECK_INTERVAL}s")
    log(f"   Away threshold: {AWAY_THRESHOLD}s")

    # Counter for consecutive checks with no devices responding
    away_counter = 0

    # Don't spam on startup
    # send_telegram("🏠 <b>Presence Detection Online</b>")

    while True:
        try:
            indicators = get_presence_indicators()
            current = get_current_state()
            # Use UTC since database stores timestamps in UTC
            now = datetime.utcnow()

            # Check each indicator
            any_home = False
            evidence = []

            for ind in indicators:
                mac = ind['mac']
                ip = ind.get('ip')
                name = ind.get('custom_name') or ind.get('hostname') or mac[-8:]

                # CRITICAL: Don't trust last_seen - multiple services update it from stale ARP cache
                # Instead, PING the device to verify it's actually on the network
                is_alive = False
                if ip:
                    try:
                        import subprocess
                        result = subprocess.run(
                            ['ping', '-c', '1', '-W', '1', ip],
                            capture_output=True,
                            timeout=3
                        )
                        is_alive = (result.returncode == 0)
                    except:
                        pass

                if is_alive:
                    any_home = True
                    evidence.append(f"{name}: responding at {ip}")
                    if 'phone' in name.lower() or 'iphone' in name.lower():
                        last_phone_seen = now
                else:
                    log(f"   {name} ({ip}): not responding")

            # Determine state
            if any_home:
                # Reset away counter when home
                away_counter = 0
                if current['state'] != 'home':
                    log(f"🏠 Home detected: {', '.join(evidence)}")
                    set_presence_state('home', 0.9, 'wifi_presence', str(evidence))
                    adjust_stance('home')
                    send_telegram(f"🏠 <b>Welcome home!</b>\n{chr(10).join(evidence)}")
            else:
                # No devices responding - increment away counter
                away_counter += 1
                consecutive_away_time = away_counter * CHECK_INTERVAL

                if consecutive_away_time >= AWAY_THRESHOLD and current['state'] != 'away':
                    log(f"🚗 Away detected: no devices for {int(consecutive_away_time)}s")
                    set_presence_state('away', 0.8, 'wifi_absence', f"No devices for {int(consecutive_away_time)}s")
                    adjust_stance('away')
                    send_telegram(f"🚗 <b>You've left</b>\nSwitching to vigilant mode")
                elif current['state'] != 'away':
                    log(f"   Away countdown: {int(consecutive_away_time)}s / {AWAY_THRESHOLD}s")

        except Exception as e:
            log(f"Error: {e}")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()

