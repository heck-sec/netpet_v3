#!/usr/bin/env python3
"""
Telegram Webhook Receiver for NetPet
Receives commands from Telegram and processes them
"""

import os
import json
import subprocess
from flask import Flask, request, jsonify

app = Flask(__name__)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "-5085294926")

@app.route(f'/webhook/{TELEGRAM_BOT_TOKEN}', methods=['POST'])
def telegram_webhook():
    data = request.get_json()
    
    if 'message' in data:
        message = data['message']
        chat_id = str(message['chat']['id'])
        text = message.get('text', '')
        
        # Only respond to messages from your chat
        if chat_id == TELEGRAM_CHAT_ID:
            # Process the command
            if text.startswith('/'):
                try:
                    result = subprocess.run([
                        'python3', '/opt/netpet/scripts/telegram_bot.py', text
                    ], capture_output=True, text=True, timeout=30)
                    
                    if result.returncode == 0:
                        print(f"Command '{text}' executed successfully")
                    else:
                        print(f"Command '{text}' failed: {result.stderr}")
                        
                except Exception as e:
                    print(f"Error executing command '{text}': {e}")
    
    return jsonify({"ok": True})

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "healthy"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5056, debug=False)
