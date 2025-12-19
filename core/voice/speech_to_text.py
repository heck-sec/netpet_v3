#!/usr/bin/env python3
"""
Speech to Text using OpenAI Whisper API
Records audio after wake word and transcribes
"""
import os
import io
import wave
import tempfile
import logging
from typing import Optional, Tuple
import requests

# Use Whisper API (not OpenAI for other things, just transcription)
WHISPER_API_URL = "https://api.openai.com/v1/audio/transcriptions"
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY', '')

logger = logging.getLogger('netpet.voice.stt')


class SpeechRecognizer:
    """
    Record and transcribe speech using Whisper API
    
    Flow:
    1. Wake word detected
    2. Play acknowledgment beep
    3. Record for N seconds (or until silence)
    4. Send to Whisper API
    5. Return transcript
    """
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key or OPENAI_API_KEY
        self.sample_rate = 44100  # USB mic only supports 44100/48000
        self.channels = 1
        self.device_index = None  # Will auto-detect USB mic

        if not self.api_key:
            logger.warning("No OpenAI API key set. Speech recognition disabled.")
    
    def record_audio(self, duration: float = 5.0, 
                    silence_threshold: int = 500,
                    silence_duration: float = 1.5) -> Optional[bytes]:
        """
        Record audio from microphone
        
        Args:
            duration: Max recording duration in seconds
            silence_threshold: Amplitude below which is considered silence
            silence_duration: Seconds of silence to stop recording
        
        Returns:
            WAV audio data as bytes, or None on failure
        """
        try:
            import pyaudio
            import numpy as np

            pa = pyaudio.PyAudio()

            # Find USB mic device
            device_index = self.device_index
            if device_index is None:
                for i in range(pa.get_device_count()):
                    info = pa.get_device_info_by_index(i)
                    if 'USB' in info['name'] and info['maxInputChannels'] > 0:
                        device_index = i
                        logger.info(f"Found USB mic: {info['name']} (device {i})")
                        break

            stream = pa.open(
                rate=self.sample_rate,
                channels=self.channels,
                format=pyaudio.paInt16,
                input=True,
                input_device_index=device_index,
                frames_per_buffer=1024
            )
            
            logger.info(f"🎤 Recording for up to {duration}s...")
            
            frames = []
            silent_chunks = 0
            chunks_per_second = self.sample_rate // 1024
            max_silent_chunks = int(silence_duration * chunks_per_second)
            max_chunks = int(duration * chunks_per_second)
            
            for i in range(max_chunks):
                data = stream.read(1024, exception_on_overflow=False)
                frames.append(data)
                
                # Check for silence (auto-stop)
                audio_array = np.frombuffer(data, dtype=np.int16)
                amplitude = np.max(np.abs(audio_array))
                
                if amplitude < silence_threshold:
                    silent_chunks += 1
                    if silent_chunks >= max_silent_chunks and i > chunks_per_second:
                        # At least 1 second recorded, and silence detected
                        logger.info("Silence detected, stopping recording")
                        break
                else:
                    silent_chunks = 0
            
            stream.close()
            pa.terminate()
            
            # Convert to WAV bytes
            wav_buffer = io.BytesIO()
            with wave.open(wav_buffer, 'wb') as wf:
                wf.setnchannels(self.channels)
                wf.setsampwidth(2)  # 16-bit
                wf.setframerate(self.sample_rate)
                wf.writeframes(b''.join(frames))
            
            logger.info(f"Recorded {len(frames) / chunks_per_second:.1f}s of audio")
            return wav_buffer.getvalue()
            
        except Exception as e:
            logger.error(f"Recording failed: {e}")
            return None
    
    def transcribe(self, audio_data: bytes) -> Tuple[str, float]:
        """
        Transcribe audio using Whisper API
        
        Args:
            audio_data: WAV audio bytes
        
        Returns:
            Tuple of (transcript, confidence)
        """
        if not self.api_key:
            return ("Error: No API key configured", 0.0)
        
        try:
            # Save to temp file (Whisper API needs file)
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as f:
                f.write(audio_data)
                temp_path = f.name
            
            # Call Whisper API
            headers = {
                'Authorization': f'Bearer {self.api_key}'
            }
            
            with open(temp_path, 'rb') as audio_file:
                response = requests.post(
                    WHISPER_API_URL,
                    headers=headers,
                    files={'file': ('audio.wav', audio_file, 'audio/wav')},
                    data={'model': 'whisper-1'},
                    timeout=30
                )
            
            # Clean up temp file
            os.unlink(temp_path)
            
            if response.status_code == 200:
                result = response.json()
                transcript = result.get('text', '').strip()
                logger.info(f"Transcript: {transcript}")
                return (transcript, 0.95)  # Whisper doesn't return confidence
            else:
                logger.error(f"Whisper API error: {response.status_code} - {response.text}")
                return (f"Error: {response.status_code}", 0.0)
                
        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            return (f"Error: {str(e)}", 0.0)
    
    def listen_and_transcribe(self, duration: float = 5.0) -> str:
        """Convenience method: record and transcribe in one call"""
        audio = self.record_audio(duration=duration)
        if audio:
            transcript, _ = self.transcribe(audio)
            return transcript
        return "Error: Recording failed"


# CLI for testing
if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO)
    
    recognizer = SpeechRecognizer()
    
    print("🎤 Recording in 2 seconds... speak after the beep!")
    import time
    time.sleep(2)
    print("🔴 RECORDING...")
    
    text = recognizer.listen_and_transcribe(duration=5.0)
    print(f"\n📝 Transcript: {text}")

