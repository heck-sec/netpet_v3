#!/usr/bin/env python3
"""
NetPet Scheduler Service
Runs scheduled tasks based on user_schedule table (user-configurable times)
"""

import os
import sys
import time
import sqlite3
import subprocess
from datetime import datetime

DB_PATH = "/opt/netpet/db/grimoire.db"
CHECK_INTERVAL = 60  # Check every minute

# Map schedule types to scripts/functions
SCHEDULE_HANDLERS = {
    'morning_report': '/opt/netpet/scripts/send_morning_report.sh',
    'evening_reminder': '/opt/netpet/scripts/send_evening_reminder.sh',
}

def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)

def get_schedules():
    """Get all enabled schedules"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, schedule_type, hour, minute, last_run 
            FROM user_schedule 
            WHERE enabled = 1
        """)
        schedules = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return schedules
    except Exception as e:
        log(f"Error getting schedules: {e}")
        return []

def update_last_run(schedule_id):
    """Update last_run timestamp"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.execute("""
            UPDATE user_schedule 
            SET last_run = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (schedule_id,))
        conn.commit()
        conn.close()
    except Exception as e:
        log(f"Error updating last_run: {e}")

def should_run(schedule):
    """Check if schedule should run now"""
    now = datetime.now()
    
    # Check if current time matches schedule
    if now.hour != schedule['hour'] or now.minute != schedule['minute']:
        return False
    
    # Check if already ran this minute
    if schedule['last_run']:
        try:
            last_run = datetime.fromisoformat(schedule['last_run'].replace('Z', ''))
            if last_run.date() == now.date() and last_run.hour == now.hour and last_run.minute == now.minute:
                return False
        except:
            pass
    
    return True

def run_schedule(schedule):
    """Execute a scheduled task"""
    schedule_type = schedule['schedule_type']
    handler = SCHEDULE_HANDLERS.get(schedule_type)
    
    if not handler:
        log(f"⚠️ No handler for: {schedule_type}")
        return False
    
    log(f"🕐 Running: {schedule_type}")
    
    try:
        if handler.endswith('.sh'):
            result = subprocess.run(['bash', handler], capture_output=True, timeout=120)
        else:
            result = subprocess.run(['python3', handler], capture_output=True, timeout=120)
        
        if result.returncode == 0:
            log(f"✅ Completed: {schedule_type}")
            return True
        else:
            log(f"❌ Failed: {schedule_type} - {result.stderr.decode()[:100]}")
            return False
    except Exception as e:
        log(f"❌ Error running {schedule_type}: {e}")
        return False

def main():
    log("📅 NetPet Scheduler Service starting...")
    log(f"   Check interval: {CHECK_INTERVAL}s")
    
    while True:
        try:
            schedules = get_schedules()
            
            for schedule in schedules:
                if should_run(schedule):
                    if run_schedule(schedule):
                        update_last_run(schedule['id'])
        
        except Exception as e:
            log(f"Error: {e}")
        
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()

