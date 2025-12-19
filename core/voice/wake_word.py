#!/usr/bin/env python3
"""
Wake Word Detection - Multiple Backend Support
Listens for "Hello NetPet" wake phrase

Backends:
- openwakeword: Fully open source, no API key needed (recommended)
- porcupine: Picovoice, requires API key (7 day free trial)
- snowboy: Discontinued but works offline
"""
import os
import struct
import logging
from typing import Callable, Optional

# Configuration
WAKE_WORD_BACKEND = os.environ.get('WAKE_WORD_BACKEND', 'openwakeword')
PORCUPINE_ACCESS_KEY = os.environ.get('PORCUPINE_ACCESS_KEY', '')

logger = logging.getLogger('netpet.voice.wake_word')


class WakeWordListener:
    """
    Always-on wake word detection with multiple backends

    Backends:
    - openwakeword: Fully open source, no API key (recommended for privacy)
    - porcupine: Picovoice, needs API key but more accurate
    """

    def __init__(self, backend: str = None, access_key: str = None, sensitivity: float = 0.5):
        """
        Initialize wake word listener

        Args:
            backend: 'openwakeword' or 'porcupine' (default: env or openwakeword)
            access_key: Picovoice access key (only for porcupine backend)
            sensitivity: Detection sensitivity 0.0-1.0
        """
        self.backend = backend or WAKE_WORD_BACKEND
        self.access_key = access_key or PORCUPINE_ACCESS_KEY
        self.sensitivity = sensitivity
        self.engine = None
        self.audio_stream = None
        self._callback: Optional[Callable] = None
        self._running = False

        logger.info(f"Wake word backend: {self.backend}")
    
    def _init_engine(self):
        """Initialize wake word engine based on backend"""
        if self.backend == 'openwakeword':
            return self._init_openwakeword()
        elif self.backend == 'porcupine':
            return self._init_porcupine()
        else:
            logger.error(f"Unknown backend: {self.backend}")
            return False

    def _init_openwakeword(self):
        """Initialize OpenWakeWord (fully open source, no API key)"""
        try:
            from openwakeword.model import Model

            # OpenWakeWord comes with pre-trained models
            # "hey_jarvis" is closest to "hello netpet" pattern
            self.engine = Model(
                wakeword_models=["hey_jarvis"],  # Can add custom trained models
                inference_framework="onnx"
            )
            self.sample_rate = 16000
            self.frame_length = 1280  # 80ms at 16kHz

            logger.info("OpenWakeWord initialized (hey_jarvis model)")
            return True

        except ImportError:
            logger.error("openwakeword not installed. Run: pip install openwakeword")
            return False
        except Exception as e:
            logger.error(f"OpenWakeWord init failed: {e}")
            return False

    def _init_porcupine(self):
        """Initialize Porcupine (requires API key)"""
        if not self.access_key:
            logger.error("Porcupine requires API key. Set PORCUPINE_ACCESS_KEY or use openwakeword")
            return False

        try:
            import pvporcupine

            self.engine = pvporcupine.create(
                access_key=self.access_key,
                keywords=['hey google'],  # Placeholder
                sensitivities=[self.sensitivity]
            )
            self.sample_rate = self.engine.sample_rate
            self.frame_length = self.engine.frame_length

            logger.info(f"Porcupine initialized. Sample rate: {self.sample_rate}")
            return True

        except ImportError:
            logger.error("pvporcupine not installed. Run: pip install pvporcupine")
            return False
        except Exception as e:
            logger.error(f"Porcupine init failed: {e}")
            return False
    
    def _init_audio(self):
        """Initialize audio input stream with USB mic support"""
        try:
            import pyaudio

            pa = pyaudio.PyAudio()

            # Find USB mic device
            device_index = None
            for i in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(i)
                if 'USB' in info['name'] and info['maxInputChannels'] > 0:
                    device_index = i
                    logger.info(f"Found USB mic: {info['name']} (device {i})")
                    break

            # USB mics often only support 44100/48000 Hz
            # We'll record at 44100 and resample to 16000 for wake word
            self.mic_sample_rate = 44100
            self.needs_resample = self.mic_sample_rate != self.sample_rate

            # Calculate frame length for mic sample rate
            self.mic_frame_length = int(self.frame_length * self.mic_sample_rate / self.sample_rate)

            self.audio_stream = pa.open(
                rate=self.mic_sample_rate,
                channels=1,
                format=pyaudio.paInt16,
                input=True,
                input_device_index=device_index,
                frames_per_buffer=self.mic_frame_length
            )

            logger.info(f"Audio stream initialized (mic: {self.mic_sample_rate}Hz, wake: {self.sample_rate}Hz)")
            return True

        except Exception as e:
            logger.error(f"Audio init failed: {e}")
            return False
    
    def set_callback(self, callback: Callable):
        """Set callback function to run when wake word detected"""
        self._callback = callback
    
    def start(self, callback: Callable = None):
        """
        Start listening for wake word

        Args:
            callback: Function to call when wake word detected
        """
        if callback:
            self._callback = callback

        if not self._init_engine():
            return False

        if not self._init_audio():
            return False

        self._running = True
        logger.info(f"🎤 Listening for wake word ({self.backend})...")

        try:
            import numpy as np
            from scipy import signal as scipy_signal

            while self._running:
                # Read audio frame at mic's native rate
                pcm = self.audio_stream.read(
                    self.mic_frame_length,
                    exception_on_overflow=False
                )

                audio = np.frombuffer(pcm, dtype=np.int16)

                # Resample from 44100 to 16000 if needed
                if self.needs_resample:
                    # Simple decimation (44100 -> 16000 is roughly 2.76x)
                    audio = scipy_signal.resample(audio, self.frame_length).astype(np.int16)

                # Process based on backend
                detected = False

                if self.backend == 'openwakeword':
                    prediction = self.engine.predict(audio)
                    # Check if any model detected wake word
                    for model_name, scores in prediction.items():
                        if max(scores) > 0.5:  # Threshold
                            detected = True
                            break
                else:  # porcupine
                    pcm_unpacked = struct.unpack_from("h" * self.frame_length, audio.tobytes())
                    keyword_index = self.engine.process(pcm_unpacked)
                    detected = keyword_index >= 0

                if detected:
                    logger.info("🔔 Wake word detected!")
                    if self._callback:
                        self._callback()

        except KeyboardInterrupt:
            logger.info("Wake word listener stopped by user")
        finally:
            self.stop()
    
    def stop(self):
        """Stop listening"""
        self._running = False

        if self.audio_stream:
            self.audio_stream.close()
            self.audio_stream = None

        if self.engine:
            if self.backend == 'porcupine':
                self.engine.delete()
            self.engine = None

        logger.info("Wake word listener stopped")
    
    def test_microphone(self) -> bool:
        """Test if microphone is working"""
        try:
            import pyaudio
            import numpy as np
            
            pa = pyaudio.PyAudio()
            stream = pa.open(
                rate=16000,
                channels=1,
                format=pyaudio.paInt16,
                input=True,
                frames_per_buffer=1024
            )
            
            # Read a short sample
            data = stream.read(1024)
            stream.close()
            pa.terminate()
            
            # Check if we got audio
            audio_array = np.frombuffer(data, dtype=np.int16)
            max_amplitude = np.max(np.abs(audio_array))
            
            logger.info(f"Mic test: max amplitude = {max_amplitude}")
            return max_amplitude > 100  # Some noise means mic is working
            
        except Exception as e:
            logger.error(f"Mic test failed: {e}")
            return False


# CLI for testing
if __name__ == "__main__":
    import sys
    
    logging.basicConfig(level=logging.INFO)
    
    listener = WakeWordListener()
    
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        print("Testing microphone...")
        if listener.test_microphone():
            print("✅ Microphone working!")
        else:
            print("❌ Microphone not detected or silent")
    else:
        def on_wake():
            print("🔔 WAKE WORD DETECTED!")
        
        listener.start(callback=on_wake)

