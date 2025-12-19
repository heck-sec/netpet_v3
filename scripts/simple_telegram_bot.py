#!/usr/bin/env python3
"""
Simple Telegram Bot - No Polling Loops!
Just processes one command and exits
"""

import os
import sys
import subprocess
import requests
import time

TELEGRAM_BOT_TOKEN = "8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg"
TELEGRAM_CHAT_ID = "-5085294926"
TELEGRAM_API_URL = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

def get_latest_message():
    """Get the latest message from Telegram"""
    try:
        response = requests.get(f"{TELEGRAM_API_URL}/getUpdates?limit=1&offset=-1", timeout=10)
        data = response.json()
        
        if data.get("ok") and data.get("result"):
            message = data["result"][0]["message"]
            return {
                "text": message.get("text", ""),
                "chat_id": str(message["chat"]["id"]),
                "date": message.get("date", 0),
                "message_id": message.get("message_id", 0)
            }
    except:
        pass
    return None

def process_command(command):
    """Process a single command"""
    try:
        result = subprocess.run([
            'python3', '/opt/netpet/scripts/telegram_bot.py', command
        ], capture_output=True, text=True, timeout=30)
        return result.returncode == 0
    except:
        return False

def main():
    if len(sys.argv) < 2:
        print("Usage: simple_telegram_bot.py check")
        sys.exit(1)
    
    message = get_latest_message()
    if not message:
        sys.exit(0)
    
    # Only process messages from our chat
    if message["chat_id"] != TELEGRAM_CHAT_ID:
        sys.exit(0)
    
    # Only process recent messages (last 5 minutes)
    if time.time() - message["date"] > 300:
        sys.exit(0)
    
    # Only process commands
    text = message["text"]
    if not text.startswith('/'):
        sys.exit(0)
    
    print(f"Processing: {text}")
    process_command(text)

if __name__ == "__main__":
    main()
