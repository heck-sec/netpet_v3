"""
NetPet Voice Assistant (Proto-Jarvis)
Wake word detection, speech recognition, and TTS response

Components:
- WakeWordListener: Always-on "Hello NetPet" detection
- SpeechRecognizer: Record and transcribe via Whisper API
- TextToSpeech: Generate spoken responses
- VoiceAssistant: Main orchestrator
"""

from .wake_word import WakeWordListener
from .speech_to_text import SpeechRecognizer
from .text_to_speech import TextToSpeech

__all__ = ['WakeWordListener', 'SpeechRecognizer', 'TextToSpeech']

