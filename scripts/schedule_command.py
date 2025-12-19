#!/usr/bin/env python3
"""
/schedule command - Manage scheduled tasks
Usage:
  /schedule              - Show all schedules
  /schedule morning 7    - Set morning report to 7am
  /schedule evening 9pm  - Set evening reminder to 9pm
  /schedule morning off  - Disable morning report
  /schedule morning on   - Enable morning report
"""

import sqlite3
import re
from datetime import datetime

DB_PATH = "/opt/netpet/db/grimoire.db"

def parse_time(time_str: str) -> tuple:
    """Parse time string like '7', '7am', '19', '7pm', '7:30pm' to (hour, minute)"""
    time_str = time_str.lower().strip()
    
    # Handle on/off
    if time_str in ('on', 'off', 'enable', 'disable'):
        return time_str, None
    
    # Handle 24-hour format with optional minutes
    match = re.match(r'^(\d{1,2})(?::(\d{2}))?$', time_str)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2)) if match.group(2) else 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute
    
    # Handle 12-hour format
    match = re.match(r'^(\d{1,2})(?::(\d{2}))?\s*(am|pm)$', time_str)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2)) if match.group(2) else 0
        ampm = match.group(3)
        
        if hour == 12:
            hour = 0 if ampm == 'am' else 12
        elif ampm == 'pm':
            hour += 12
        
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute
    
    return None, None

def format_time(hour: int, minute: int = 0) -> str:
    """Format hour/minute as readable time"""
    ampm = 'am' if hour < 12 else 'pm'
    display_hour = hour if hour <= 12 else hour - 12
    if display_hour == 0:
        display_hour = 12
    if minute:
        return f"{display_hour}:{minute:02d}{ampm}"
    return f"{display_hour}{ampm}"

def get_schedules():
    """Get all schedules"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM user_schedule ORDER BY hour")
    schedules = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return schedules

def update_schedule(schedule_type: str, hour: int = None, minute: int = None, enabled: int = None):
    """Update a schedule"""
    conn = sqlite3.connect(DB_PATH)
    
    if hour is not None:
        conn.execute("""
            UPDATE user_schedule 
            SET hour = ?, minute = ?, updated_at = CURRENT_TIMESTAMP
            WHERE schedule_type = ?
        """, (hour, minute or 0, schedule_type))
    
    if enabled is not None:
        conn.execute("""
            UPDATE user_schedule 
            SET enabled = ?, updated_at = CURRENT_TIMESTAMP
            WHERE schedule_type = ?
        """, (enabled, schedule_type))
    
    conn.commit()
    conn.close()

def handle_schedule_command(args: str) -> str:
    """Handle /schedule command"""
    parts = args.strip().split() if args else []
    
    # Show all schedules
    if not parts:
        schedules = get_schedules()
        if not schedules:
            return "📅 No schedules configured"
        
        lines = ["📅 <b>Scheduled Tasks</b>\n"]
        for s in schedules:
            status = "✅" if s['enabled'] else "⏸️"
            time_str = format_time(s['hour'], s['minute'])
            name = s['schedule_type'].replace('_', ' ').title()
            lines.append(f"{status} <b>{name}</b>: {time_str}")
        
        lines.append("\n<i>Usage: /schedule morning 7am</i>")
        return "\n".join(lines)
    
    # Update a schedule
    if len(parts) >= 2:
        schedule_type = parts[0].lower()
        time_arg = parts[1].lower()
        
        # Map short names
        type_map = {
            'morning': 'morning_report',
            'evening': 'evening_reminder',
        }
        schedule_type = type_map.get(schedule_type, schedule_type)
        
        # Check if valid schedule
        schedules = {s['schedule_type']: s for s in get_schedules()}
        if schedule_type not in schedules:
            return f"❌ Unknown schedule: {parts[0]}\nValid: morning, evening"
        
        # Handle on/off
        if time_arg in ('on', 'enable'):
            update_schedule(schedule_type, enabled=1)
            return f"✅ {parts[0].title()} enabled"
        elif time_arg in ('off', 'disable'):
            update_schedule(schedule_type, enabled=0)
            return f"⏸️ {parts[0].title()} disabled"
        
        # Parse time
        hour, minute = parse_time(time_arg)
        if hour is None:
            return f"❌ Invalid time: {time_arg}\nExamples: 7, 7am, 19, 7:30pm"
        
        update_schedule(schedule_type, hour=hour, minute=minute)
        return f"✅ {parts[0].title()} set to {format_time(hour, minute)}"
    
    return "Usage: /schedule [morning|evening] [time|on|off]"


def handle_schedule(args: list, send_msg, get_db) -> None:
    """Wrapper for standard command signature"""
    args_str = ' '.join(args) if args else ''
    result = handle_schedule_command(args_str)
    send_msg(result)


if __name__ == "__main__":
    import sys
    args = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else ""
    print(handle_schedule_command(args))
