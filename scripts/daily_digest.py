#!/usr/bin/env python3
"""
NetPet Daily Digest - End-of-day summary of uncertain anomalies
Collects low/medium severity events throughout the day and sends a single digest.

Run via cron at desired time (e.g., 9 PM):
  0 21 * * * /usr/bin/python3 /opt/netpet/scripts/daily_digest.py

Or manually: python3 daily_digest.py --send
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
import requests

# Configuration
DIGEST_PATH = Path("/opt/netpet/logs/anomaly_digest.json")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "-5085294926")

def load_digest() -> list:
    """Load today's digest entries"""
    if not DIGEST_PATH.exists():
        return []
    try:
        with open(DIGEST_PATH, 'r') as f:
            entries = json.load(f)
        # Filter to last 24 hours
        cutoff = (datetime.now() - timedelta(hours=24)).isoformat()
        return [e for e in entries if e.get('timestamp', '') > cutoff]
    except Exception as e:
        print(f"Error loading digest: {e}")
        return []

def clear_digest():
    """Clear the digest file after sending"""
    try:
        DIGEST_PATH.write_text("[]")
    except Exception as e:
        print(f"Error clearing digest: {e}")

def format_digest(entries: list) -> str:
    """Format digest entries into a readable message"""
    if not entries:
        return None
    
    # Group by type
    by_type = {}
    for e in entries:
        t = e.get('type', 'unknown')
        if t not in by_type:
            by_type[t] = []
        by_type[t].append(e)
    
    # Build message
    lines = ["📋 <b>NetPet Daily Digest</b>", ""]
    lines.append(f"📅 {datetime.now().strftime('%A, %B %d')}")
    lines.append(f"📊 {len(entries)} events collected")
    lines.append("")
    
    # Type icons
    icons = {
        'unusual_time': '⏰',
        'baseline': '📈',
        'mac_spoof': '🎭',
        'new_device': '📱',
        'dns_anomaly': '🌐'
    }
    
    for event_type, events in by_type.items():
        icon = icons.get(event_type, '❓')
        lines.append(f"{icon} <b>{event_type.replace('_', ' ').title()}</b>: {len(events)}")
        
        # Show up to 3 examples
        for e in events[:3]:
            data = e.get('data', {})
            if 'uid' in data:
                name = data.get('custom_name') or data.get('hostname') or data.get('uid')
                lines.append(f"  • {name}")
            elif 'type' in data:
                lines.append(f"  • {data['type']}: {data.get('message', '')[:50]}")
        
        if len(events) > 3:
            lines.append(f"  <i>...and {len(events) - 3} more</i>")
        lines.append("")
    
    lines.append("💡 <i>These are low-confidence events that didn't warrant instant alerts.</i>")
    
    return "\n".join(lines)

def send_telegram(message: str) -> bool:
    """Send digest to Telegram"""
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        data = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "parse_mode": "HTML"
        }
        resp = requests.post(url, data=data, timeout=10)
        return resp.status_code == 200
    except Exception as e:
        print(f"Telegram error: {e}")
        return False

def main():
    import argparse
    parser = argparse.ArgumentParser(description="NetPet Daily Digest")
    parser.add_argument("--send", action="store_true", help="Send digest now")
    parser.add_argument("--preview", action="store_true", help="Preview without sending")
    parser.add_argument("--clear", action="store_true", help="Clear digest without sending")
    args = parser.parse_args()
    
    entries = load_digest()
    
    if args.clear:
        clear_digest()
        print("✅ Digest cleared")
        return
    
    if not entries:
        print("📭 No events in digest")
        return
    
    message = format_digest(entries)
    
    if args.preview:
        print(message.replace('<b>', '').replace('</b>', '').replace('<i>', '').replace('</i>', ''))
        return
    
    if args.send or not (args.preview or args.clear):
        if send_telegram(message):
            print(f"✅ Sent digest with {len(entries)} events")
            clear_digest()
        else:
            print("❌ Failed to send digest")

if __name__ == "__main__":
    main()

