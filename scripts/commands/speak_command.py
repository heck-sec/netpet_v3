#!/usr/bin/env python3
"""
/speak command - Physical microphone input to NetPet RAG

Modes:
  /speak         - Record 5s from physical mic → transcribe → /q
  /speak 10      - Record 10 seconds
  /speak test    - Test mic only
  /speak <text>  - Skip recording, query directly with text
"""

import os
import sys
import requests
import logging
from typing import Callable

sys.path.insert(0, '/opt/netpet')

logger = logging.getLogger('netpet.speak')

# n8n RAG endpoint
N8N_RAG_URL = os.environ.get('N8N_RAG_URL', 'http://localhost:5678/webhook/netpet_rag')

HELP_TEXT = """🎤 Speak Command

<b>Microphone Mode:</b>
/speak         - Record 5s from mic, transcribe, query
/speak 10      - Record 10 seconds
/speak test    - Test microphone only

<b>Text Mode:</b>
/speak <query> - Skip recording, query directly

Examples:
/speak (then talk into Potato's mic)
/speak what is the tree of life?"""


def handle_speak(send_msg: Callable, args: str):
    """Handle /speak command - mic recording or text query"""
    args = args.strip() if args else ''

    if args == 'help':
        send_msg(HELP_TEXT)
        return

    if args == 'status':
        check_status(send_msg)
        return

    # Check if it's a number (duration) or 'test' - mic mode
    if not args or args == 'test' or args.replace('.', '').isdigit():
        record_and_query(send_msg, args)
    else:
        # Text mode - skip recording, go straight to RAG
        query_rag(send_msg, args)


def record_and_query(send_msg: Callable, args: str):
    """Record from physical mic and query RAG"""
    # Parse duration
    duration = 5.0
    test_only = args == 'test'

    if args and args != 'test':
        try:
            duration = float(args)
            duration = max(1.0, min(30.0, duration))
        except ValueError:
            pass

    send_msg(f"🎤 Recording for {duration}s... speak now!")

    try:
        from core.voice.speech_to_text import SpeechRecognizer

        recognizer = SpeechRecognizer()

        if not recognizer.api_key and not test_only:
            send_msg("❌ OPENAI_API_KEY not set")
            return

        audio = recognizer.record_audio(duration=duration)

        if not audio:
            send_msg("❌ Recording failed. Check mic connection.")
            return

        send_msg(f"✅ Recorded {len(audio)/1024:.1f} KB")

        if test_only:
            send_msg("🎤 Mic test complete!")
            return

        send_msg("🔄 Transcribing...")
        transcript, _ = recognizer.transcribe(audio)

        if transcript.startswith("Error:"):
            send_msg(f"❌ {transcript}")
            return

        send_msg(f"📝 <i>Heard:</i> \"{transcript}\"")

        # Query RAG with transcript
        query_rag(send_msg, transcript)

    except ImportError as e:
        send_msg(f"❌ Voice module error: {e}")
    except Exception as e:
        logger.error(f"Speak error: {e}")
        send_msg(f"❌ Error: {e}")


def check_status(send_msg: Callable):
    """Check if RAG system is available"""
    try:
        # Just check if n8n is responding
        response = requests.post(
            N8N_RAG_URL,
            json={'query': 'ping', 'command': 'status'},
            timeout=5
        )
        if response.status_code == 200:
            send_msg("✅ RAG system online")
        else:
            send_msg(f"⚠️ RAG returned status {response.status_code}")
    except requests.exceptions.ConnectionError:
        send_msg("❌ RAG system offline\nCheck n8n workflow is active")
    except Exception as e:
        send_msg(f"❌ Error: {e}")


def query_rag(send_msg: Callable, query: str):
    """Send query to n8n RAG workflow"""
    try:
        send_msg("🔮 Consulting the Oracle...")
        
        # Build context (could add user profile, lunar data, etc.)
        context = ""
        
        # Try to get lunar context
        try:
            from core.lunar_utils import get_lunar_context
            lunar = get_lunar_context()
            if lunar:
                context += f"Current lunar phase: {lunar.get('phase', 'unknown')}\n"
        except:
            pass
        
        # Send to n8n RAG
        response = requests.post(
            N8N_RAG_URL,
            json={
                'query': query,
                'command': 'speak',
                'context': context
            },
            timeout=30
        )
        
        if response.status_code != 200:
            send_msg(f"❌ RAG error: {response.status_code}")
            return
        
        data = response.json()
        
        if data.get('success'):
            answer = data.get('response', 'No response')
            source = data.get('source', 'unknown')
            
            # Format nicely
            lines = ["🔮 Oracle speaks:\n"]
            lines.append(answer)
            lines.append(f"\n\n📚 Source: {source}")
            
            send_msg('\n'.join(lines))
        else:
            send_msg(f"❌ {data.get('error', 'Unknown error')}")
            
    except requests.exceptions.Timeout:
        send_msg("⏳ Oracle is deep in thought... try again")
    except requests.exceptions.ConnectionError:
        send_msg("❌ Cannot reach RAG system\nIs n8n workflow active?")
    except Exception as e:
        send_msg(f"❌ Error: {e}")

