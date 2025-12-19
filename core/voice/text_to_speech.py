#!/usr/bin/env python3
"""
Text to Speech for NetPet voice responses
Supports multiple backends: espeak (local), Google TTS, ElevenLabs
"""
import os
import subprocess
import tempfile
import logging
from typing import Optional
import requests

logger = logging.getLogger('netpet.voice.tts')

# TTS Configuration
TTS_BACKEND = os.environ.get('TTS_BACKEND', 'espeak')  # espeak, google, elevenlabs
ELEVENLABS_API_KEY = os.environ.get('ELEVENLABS_API_KEY', '')
ELEVENLABS_VOICE_ID = os.environ.get('ELEVENLABS_VOICE_ID', '21m00Tcm4TlvDq8ikWAM')  # Rachel


class TextToSpeech:
    """
    Convert text to speech and play through speaker
    
    Backends:
    - espeak: Free, local, robotic voice (default)
    - google: Free, requires internet, natural voice  
    - elevenlabs: Paid, best quality, custom voices
    """
    
    def __init__(self, backend: str = None):
        self.backend = backend or TTS_BACKEND
        logger.info(f"TTS initialized with backend: {self.backend}")
    
    def speak(self, text: str, save_path: str = None) -> bool:
        """
        Convert text to speech and play
        
        Args:
            text: Text to speak
            save_path: Optional path to save audio file
        
        Returns:
            True if successful
        """
        if self.backend == 'espeak':
            return self._speak_espeak(text)
        elif self.backend == 'google':
            return self._speak_google(text, save_path)
        elif self.backend == 'elevenlabs':
            return self._speak_elevenlabs(text, save_path)
        else:
            logger.error(f"Unknown TTS backend: {self.backend}")
            return False
    
    def _speak_espeak(self, text: str) -> bool:
        """Use espeak for local TTS (robotic but free)"""
        try:
            # espeak options: -v voice, -s speed, -p pitch
            subprocess.run(
                ['espeak', '-v', 'en', '-s', '150', text],
                check=True,
                capture_output=True
            )
            return True
        except subprocess.CalledProcessError as e:
            logger.error(f"espeak failed: {e}")
            return False
        except FileNotFoundError:
            logger.error("espeak not installed. Run: apt install espeak")
            return False
    
    def _speak_google(self, text: str, save_path: str = None) -> bool:
        """Use Google TTS (free, natural voice)"""
        try:
            from gtts import gTTS
            
            tts = gTTS(text=text, lang='en', slow=False)
            
            if save_path:
                tts.save(save_path)
                audio_path = save_path
            else:
                with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as f:
                    tts.save(f.name)
                    audio_path = f.name
            
            # Play audio
            self._play_audio(audio_path)
            
            # Clean up temp file
            if not save_path:
                os.unlink(audio_path)
            
            return True
            
        except ImportError:
            logger.error("gtts not installed. Run: pip install gtts")
            return False
        except Exception as e:
            logger.error(f"Google TTS failed: {e}")
            return False
    
    def _speak_elevenlabs(self, text: str, save_path: str = None) -> bool:
        """Use ElevenLabs API (best quality, paid)"""
        if not ELEVENLABS_API_KEY:
            logger.error("No ElevenLabs API key set")
            return False
        
        try:
            url = f"https://api.elevenlabs.io/v1/text-to-speech/{ELEVENLABS_VOICE_ID}"
            
            headers = {
                'xi-api-key': ELEVENLABS_API_KEY,
                'Content-Type': 'application/json'
            }
            
            data = {
                'text': text,
                'model_id': 'eleven_monolingual_v1',
                'voice_settings': {
                    'stability': 0.5,
                    'similarity_boost': 0.75
                }
            }
            
            response = requests.post(url, headers=headers, json=data, timeout=30)
            
            if response.status_code == 200:
                if save_path:
                    with open(save_path, 'wb') as f:
                        f.write(response.content)
                    audio_path = save_path
                else:
                    with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as f:
                        f.write(response.content)
                        audio_path = f.name
                
                self._play_audio(audio_path)
                
                if not save_path:
                    os.unlink(audio_path)
                
                return True
            else:
                logger.error(f"ElevenLabs error: {response.status_code}")
                return False
                
        except Exception as e:
            logger.error(f"ElevenLabs TTS failed: {e}")
            return False
    
    def _play_audio(self, audio_path: str):
        """Play audio file through default speaker"""
        try:
            # Try multiple players
            for player in ['aplay', 'mpv', 'ffplay', 'paplay']:
                try:
                    if player == 'aplay' and audio_path.endswith('.mp3'):
                        continue  # aplay doesn't handle mp3
                    
                    cmd = [player]
                    if player == 'ffplay':
                        cmd.extend(['-nodisp', '-autoexit'])
                    elif player == 'mpv':
                        cmd.append('--no-video')
                    
                    cmd.append(audio_path)
                    
                    subprocess.run(cmd, check=True, capture_output=True)
                    return
                except (FileNotFoundError, subprocess.CalledProcessError):
                    continue
            
            logger.error("No audio player found. Install: apt install mpv")
            
        except Exception as e:
            logger.error(f"Audio playback failed: {e}")
    
    def play_beep(self, beep_type: str = 'ready'):
        """Play a notification beep"""
        beeps = {
            'ready': '-f 800 -l 200',      # High short beep
            'listening': '-f 600 -l 100',   # Lower quick beep
            'error': '-f 300 -l 500',       # Low long beep
            'success': '-f 1000 -l 150'     # High quick beep
        }
        
        try:
            args = beeps.get(beep_type, beeps['ready'])
            subprocess.run(f'beep {args}', shell=True, capture_output=True)
        except:
            # Fallback: use espeak for beep
            self._speak_espeak("beep")


# CLI for testing
if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    
    tts = TextToSpeech()
    
    text = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "Hello, I am NetPet, your home security assistant."
    
    print(f"Speaking: {text}")
    tts.speak(text)

