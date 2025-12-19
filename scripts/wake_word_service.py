#!/usr/bin/env python3
"""
NetPet Wake Word Service - "Hello NetPet"
Listens for wake word, then records and sends to /q

Run as service or standalone:
  python3 wake_word_service.py
  
Or as systemd service:
  systemctl start netpet-wake
"""
import os
import sys
import time
import logging

sys.path.insert(0, '/opt/netpet')

from core.voice.wake_word import WakeWordListener
from core.voice.speech_to_text import SpeechRecognizer
from core.voice.text_to_speech import TextToSpeech

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('netpet.wake')

# Cooldown between activations (seconds)
COOLDOWN = 3


class WakeWordService:
    """Background service for wake word detection"""
    
    def __init__(self):
        self.listener = WakeWordListener(backend='openwakeword')
        self.recognizer = SpeechRecognizer()
        self.tts = TextToSpeech(backend='espeak')
        self.last_activation = 0
        
    def on_wake_word(self):
        """Called when wake word detected"""
        # Cooldown check
        now = time.time()
        if now - self.last_activation < COOLDOWN:
            logger.debug("Cooldown active, ignoring")
            return
        self.last_activation = now
        
        logger.info("🔔 Wake word detected!")
        
        # Stop listening temporarily
        self.listener.stop()
        
        try:
            # Acknowledge
            self.tts.speak("Yes?")
            time.sleep(0.3)
            
            # Record user's question
            logger.info("Recording user question...")
            audio = self.recognizer.record_audio(duration=5.0)
            
            if not audio:
                self.tts.speak("I didn't hear anything")
                return
            
            # Transcribe
            logger.info("Transcribing...")
            transcript, _ = self.recognizer.transcribe(audio)
            
            if transcript.startswith("Error:"):
                self.tts.speak("Sorry, I couldn't understand that")
                logger.error(f"Transcription error: {transcript}")
                return
            
            logger.info(f"Heard: {transcript}")
            
            # Send to /q via Telegram (or direct query)
            self.process_query(transcript)
            
        except Exception as e:
            logger.error(f"Wake word handler error: {e}")
            self.tts.speak("Something went wrong")
        
        finally:
            # Resume listening
            logger.info("Resuming wake word detection...")
            self.start()
    
    def process_query(self, query: str):
        """Process the user's query"""
        try:
            # Try sending to n8n RAG
            import requests
            
            n8n_url = os.environ.get(
                'N8N_RAG_URL', 
                'http://localhost:5678/webhook/netpet_ai'
            )
            
            response = requests.post(
                n8n_url,
                json={
                    'command': 'chat',
                    'query': query,
                    'source': 'wake_word'
                },
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                answer = data.get('response', 'I received your question')
                # Speak the response (truncate for TTS)
                short_answer = answer[:200] + "..." if len(answer) > 200 else answer
                self.tts.speak(short_answer)
            else:
                self.tts.speak("I'll look into that")
                
        except Exception as e:
            logger.error(f"Query error: {e}")
            self.tts.speak("I noted your question")
    
    def start(self):
        """Start listening for wake word"""
        logger.info("🎤 Starting wake word service...")
        logger.info("Say 'Hey Jarvis' to activate (custom 'Hello NetPet' model coming)")
        self.listener.start(callback=self.on_wake_word)


if __name__ == '__main__':
    service = WakeWordService()
    try:
        service.start()
    except KeyboardInterrupt:
        logger.info("Wake word service stopped")

