"""
Ophanim - NetPet Multi-Camera Home Security System
Named after the many-eyed angels (wheels within wheels)

Components:
- CameraManager: Register and manage ESP-CAMs
- VisionAnalyzer: Send images to Claude Vision via n8n
- MotionHandler: Process motion triggers
- AlertIntegration: Connect to NetPet alert system
"""

from .camera_manager import CameraManager
from .vision_analyzer import VisionAnalyzer
from .motion_handler import MotionHandler

__all__ = ['CameraManager', 'VisionAnalyzer', 'MotionHandler']

