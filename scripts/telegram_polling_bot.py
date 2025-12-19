#!/usr/bin/env python3
"""
NetPet Telegram Polling Bot
Continuously polls Telegram for new messages and processes commands
"""

import os
import time
import json
import subprocess
import requests
from datetime import datetime

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "-5085294926")
TELEGRAM_API_URL = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

def get_updates(offset=None):
    """Get updates from Telegram"""
    url = f"{TELEGRAM_API_URL}/getUpdates"
    params = {"timeout": 30}
    if offset:
        params["offset"] = offset
    
    try:
        response = requests.get(url, params=params, timeout=35)
        return response.json()
    except Exception as e:
        print(f"Error getting updates: {e}")
        return None

def process_command(command_text):
    """Process a command using the existing telegram_bot.py"""
    try:
        result = subprocess.run([
            'python3', '/opt/netpet/scripts/telegram_bot.py', command_text
        ], capture_output=True, text=True, timeout=30)
        
        if result.returncode == 0:
            print(f"✅ Command '{command_text}' executed successfully")
            return True
        else:
            print(f"❌ Command '{command_text}' failed: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"❌ Error executing command '{command_text}': {e}")
        return False

def main():
    print("🤖 NetPet Telegram Polling Bot starting...")
    print(f"📱 Monitoring chat ID: {TELEGRAM_CHAT_ID}")
    
    offset = None
    
    while True:
        try:
            updates = get_updates(offset)
            
            if updates and updates.get("ok"):
                for update in updates.get("result", []):
                    offset = update["update_id"] + 1
                    
		if "message" in update:
		    message = update["message"]
		    chat_id = str(message["chat"]["id"])
		    text = message.get("text", "")
		    username = message.get("from", {}).get("username", "unknown")
    
		    # Skip messages from bots (including our own responses)
		    if message.get("from", {}).get("is_bot", False):
		        continue
		        
		    # Skip old messages (older than 60 seconds)
		    message_time = message.get("date", 0)
		    current_time = int(time.time())
		    if current_time - message_time > 60:
		        continue
                        
                        print(f"📨 Message from {username} (chat {chat_id}): {text}")
                        
                        # Only respond to messages from your chat
                        if chat_id == TELEGRAM_CHAT_ID:
                            if text.startswith('/'):
                                print(f"🔄 Processing command: {text}")
                                process_command(text)
                            else:
                                print(f"ℹ️  Ignoring non-command message: {text}")
                        else:
                            print(f"⚠️  Ignoring message from unauthorized chat: {chat_id}")
            
            time.sleep(1)  # Small delay between polls
            
        except KeyboardInterrupt:
            print("\n🛑 Bot stopped by user")
            break
        except Exception as e:
            print(f"❌ Error in main loop: {e}")
            time.sleep(5)  # Wait before retrying

if __name__ == "__main__":
    main()
