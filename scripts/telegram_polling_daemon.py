#!/usr/bin/env python3
"""
NetPet Telegram Polling Daemon
Continuously polls Telegram for new messages and processes commands
No webhooks or HTTPS required!
"""

import os
import sys
import time
import json
import requests
from datetime import datetime
from typing import Optional, Dict, Any

# Import the existing telegram_bot module
sys.path.insert(0, '/opt/netpet/scripts')
from telegram_bot import process_command, send_telegram_message, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

# Voice handler (lazy loaded)
voice_handler = None

# =====================================================
#  CONFIGURATION
# =====================================================
POLL_INTERVAL = 2  # seconds between polls
LOG_FILE = "/opt/netpet/logs/telegram_polling.log"
STATE_FILE = "/opt/netpet/data/telegram_offset.txt"

# =====================================================
#  LOGGING
# =====================================================
def log(message: str):
    """Log message with timestamp"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_msg = f"[{timestamp}] {message}"
    print(log_msg)
    
    # Also write to log file
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, 'a') as f:
            f.write(log_msg + "\n")
    except Exception as e:
        print(f"Warning: Could not write to log file: {e}")

# =====================================================
#  STATE MANAGEMENT
# =====================================================
def load_offset() -> int:
    """Load the last processed update offset"""
    try:
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, 'r') as f:
                return int(f.read().strip())
    except Exception as e:
        log(f"Warning: Could not load offset: {e}")
    return 0

def save_offset(offset: int):
    """Save the last processed update offset"""
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, 'w') as f:
            f.write(str(offset))
    except Exception as e:
        log(f"Warning: Could not save offset: {e}")

# =====================================================
#  TELEGRAM API
# =====================================================
def get_updates(offset: int = 0, timeout: int = 30) -> Optional[Dict[Any, Any]]:
    """
    Get updates from Telegram using long polling
    
    Args:
        offset: Update ID to start from (for acknowledging processed updates)
        timeout: Long polling timeout in seconds
    
    Returns:
        Dict with updates or None on error
    """
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates"
    
    params = {
        "offset": offset,
        "timeout": timeout,
        "allowed_updates": ["message"]
    }
    
    try:
        response = requests.get(url, params=params, timeout=timeout + 5)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        # Timeout is expected with long polling
        return {"ok": True, "result": []}
    except Exception as e:
        log(f"❌ Error getting updates: {e}")
        return None

# =====================================================
#  MESSAGE PROCESSING
# =====================================================
def process_voice_message(voice_data: dict, username: str):
    """Process a voice message - transcribe and send to /q"""
    global voice_handler

    try:
        # Lazy load voice handler
        if voice_handler is None:
            from voice_handler import process_voice_as_query
            voice_handler = process_voice_as_query

        log(f"🎤 Processing voice message from @{username}")
        voice_handler(voice_data, send_telegram_message)
        log(f"✅ Voice message processed")

    except ImportError as e:
        log(f"❌ Voice handler not available: {e}")
        send_telegram_message("❌ Voice input not available. Send text commands instead.")
    except Exception as e:
        log(f"❌ Voice processing error: {e}")
        send_telegram_message(f"❌ Voice processing failed: {e}")


def process_update(update: Dict[Any, Any]):
    """Process a single update from Telegram"""
    try:
        # Extract message
        if "message" not in update:
            return

        message = update["message"]
        chat_id = message["chat"]["id"]
        user = message.get("from", {})
        username = user.get("username", "unknown")

        # Only process messages from our configured chat
        if str(chat_id) != str(TELEGRAM_CHAT_ID).strip('"'):
            log(f"⚠️  Ignoring message from unauthorized chat: {chat_id}")
            return

        # Handle voice messages (send to /q)
        if "voice" in message:
            process_voice_message(message["voice"], username)
            return

        # Handle audio messages (same as voice)
        if "audio" in message:
            process_voice_message(message["audio"], username)
            return

        # Only process text messages for commands
        if "text" not in message:
            return

        text = message["text"]
        log(f"📨 Received command from @{username}: {text}")

        # Process the command using existing telegram_bot logic
        process_command(text)

        log(f"✅ Processed command: {text}")

    except Exception as e:
        log(f"❌ Error processing update: {e}")

# =====================================================
#  MAIN POLLING LOOP
# =====================================================
def main():
    """Main polling loop"""
    log("🤖 NetPet Telegram Polling Daemon starting...")
    log(f"   Bot Token: {TELEGRAM_BOT_TOKEN[:10]}...")
    log(f"   Chat ID: {TELEGRAM_CHAT_ID}")
    log(f"   Poll Interval: {POLL_INTERVAL}s")
    
    # Load last offset
    offset = load_offset()
    log(f"   Starting from offset: {offset}")
    
    # Test connection
    log("🔍 Testing Telegram connection...")
    test_response = get_updates(offset=0, timeout=1)
    if not test_response or not test_response.get("ok"):
        log("❌ Failed to connect to Telegram API")
        log("   Check your TELEGRAM_BOT_TOKEN")
        sys.exit(1)
    
    log("✅ Connected to Telegram API")
    log("🚀 Polling started. Press Ctrl+C to stop.")
    
    consecutive_errors = 0
    max_consecutive_errors = 5
    
    try:
        while True:
            try:
                # Get updates with long polling
                response = get_updates(offset=offset, timeout=30)
                
                if not response:
                    consecutive_errors += 1
                    if consecutive_errors >= max_consecutive_errors:
                        log(f"❌ Too many consecutive errors ({consecutive_errors}), exiting")
                        break
                    time.sleep(5)
                    continue
                
                # Reset error counter on success
                consecutive_errors = 0
                
                if not response.get("ok"):
                    log(f"❌ Telegram API error: {response.get('description', 'Unknown error')}")
                    time.sleep(5)
                    continue
                
                updates = response.get("result", [])
                
                if updates:
                    log(f"📬 Received {len(updates)} update(s)")
                
                # Process each update
                for update in updates:
                    process_update(update)
                    
                    # Update offset to acknowledge this update
                    update_id = update.get("update_id", 0)
                    if update_id >= offset:
                        offset = update_id + 1
                        save_offset(offset)
                
                # Small delay between polls (only if not using long polling timeout)
                if not updates:
                    time.sleep(POLL_INTERVAL)
                
            except KeyboardInterrupt:
                raise
            except Exception as e:
                log(f"❌ Error in polling loop: {e}")
                consecutive_errors += 1
                if consecutive_errors >= max_consecutive_errors:
                    log(f"❌ Too many consecutive errors ({consecutive_errors}), exiting")
                    break
                time.sleep(5)
    
    except KeyboardInterrupt:
        log("🛑 Received interrupt signal, shutting down...")
    
    log("👋 Telegram polling daemon stopped")

# =====================================================
#  ENTRY POINT
# =====================================================
if __name__ == "__main__":
    # Ensure required environment variables are set
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("❌ TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")
        sys.exit(1)
    
    main()
