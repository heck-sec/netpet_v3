#!/usr/bin/env python3
"""
Voice Message Handler for NetPet Telegram Bot
Downloads voice messages, transcribes with Whisper, sends to /q command
"""
import os
import sys
import tempfile
import requests
import logging

logger = logging.getLogger('netpet.voice')

# Config from environment
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY', '')
WHISPER_API_URL = "https://api.openai.com/v1/audio/transcriptions"


def download_voice_file(file_id: str) -> str:
    """
    Download voice file from Telegram
    
    Args:
        file_id: Telegram file_id from voice message
        
    Returns:
        Path to downloaded file, or empty string on failure
    """
    try:
        # Get file path from Telegram
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getFile"
        response = requests.get(url, params={"file_id": file_id}, timeout=10)
        response.raise_for_status()
        
        result = response.json()
        if not result.get("ok"):
            logger.error(f"Failed to get file info: {result}")
            return ""
        
        file_path = result["result"]["file_path"]
        
        # Download the file
        download_url = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_path}"
        audio_response = requests.get(download_url, timeout=30)
        audio_response.raise_for_status()
        
        # Save to temp file
        suffix = ".ogg" if file_path.endswith(".oga") or file_path.endswith(".ogg") else ".ogg"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(audio_response.content)
            return f.name
            
    except Exception as e:
        logger.error(f"Failed to download voice file: {e}")
        return ""


def transcribe_audio(audio_path: str) -> str:
    """
    Transcribe audio file using OpenAI Whisper API
    
    Args:
        audio_path: Path to audio file
        
    Returns:
        Transcribed text, or error message
    """
    if not OPENAI_API_KEY:
        return "Error: OPENAI_API_KEY not configured"
    
    try:
        headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
        
        with open(audio_path, "rb") as audio_file:
            response = requests.post(
                WHISPER_API_URL,
                headers=headers,
                files={"file": ("audio.ogg", audio_file, "audio/ogg")},
                data={"model": "whisper-1"},
                timeout=60
            )
        
        if response.status_code == 200:
            result = response.json()
            return result.get("text", "").strip()
        else:
            logger.error(f"Whisper API error: {response.status_code} - {response.text}")
            return f"Error: Transcription failed ({response.status_code})"
            
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        return f"Error: {str(e)}"
    finally:
        # Clean up temp file
        try:
            os.unlink(audio_path)
        except:
            pass


def handle_voice_message(voice_data: dict, send_msg_func) -> str:
    """
    Handle incoming voice message from Telegram
    
    Args:
        voice_data: Voice object from Telegram message
        send_msg_func: Function to send messages back to Telegram
        
    Returns:
        Transcribed text
    """
    file_id = voice_data.get("file_id")
    duration = voice_data.get("duration", 0)
    
    if not file_id:
        send_msg_func("❌ Invalid voice message")
        return ""
    
    # Notify user we're processing
    send_msg_func(f"🎤 Processing voice message ({duration}s)...")
    
    # Download the voice file
    audio_path = download_voice_file(file_id)
    if not audio_path:
        send_msg_func("❌ Failed to download voice message")
        return ""
    
    # Transcribe
    transcript = transcribe_audio(audio_path)
    
    if transcript.startswith("Error:"):
        send_msg_func(f"❌ {transcript}")
        return ""
    
    # Show what we heard
    send_msg_func(f"📝 <i>Heard:</i> \"{transcript}\"")
    
    return transcript


def process_voice_as_query(voice_data: dict, send_msg_func):
    """
    Process voice message as a /q query
    
    Args:
        voice_data: Voice object from Telegram message
        send_msg_func: Function to send messages back to Telegram
    """
    transcript = handle_voice_message(voice_data, send_msg_func)
    
    if not transcript:
        return
    
    # Import and call /q handler
    try:
        sys.path.insert(0, '/opt/netpet/scripts')
        from ai_command import handle_q
        
        send_msg_func("🔮 <i>Querying the Oracle...</i>")
        handle_q(send_msg_func, transcript)
        
    except ImportError as e:
        send_msg_func(f"❌ AI module not available: {e}")
    except Exception as e:
        logger.error(f"Query error: {e}")
        send_msg_func(f"❌ Query failed: {e}")

