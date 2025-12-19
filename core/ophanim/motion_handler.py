#!/usr/bin/env python3
"""
Ophanim Motion Handler
Processes motion triggers from ESP-CAMs and coordinates response
"""
import os
import json
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Optional, Callable
import sqlite3

DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')

# Cooldown between alerts for same camera (seconds)
MOTION_COOLDOWN = int(os.environ.get('MOTION_COOLDOWN', 30))


class MotionHandler:
    """Handle motion detection events from cameras"""
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
        self._last_motion: Dict[str, datetime] = {}  # camera_id -> last motion time
        self._alert_callback: Optional[Callable] = None
    
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def set_alert_callback(self, callback: Callable):
        """Set callback function for sending alerts (e.g., Telegram)"""
        self._alert_callback = callback
    
    def _is_cooldown_active(self, camera_id: str) -> bool:
        """Check if camera is in cooldown period"""
        if camera_id not in self._last_motion:
            return False
        
        elapsed = (datetime.now() - self._last_motion[camera_id]).total_seconds()
        return elapsed < MOTION_COOLDOWN
    
    def _update_cooldown(self, camera_id: str):
        """Update last motion time for camera"""
        self._last_motion[camera_id] = datetime.now()
    
    def handle_motion(self, camera_id: str, image_base64: str = None,
                     image_url: str = None, metadata: Dict = None) -> Dict:
        """
        Handle incoming motion event from ESP-CAM
        
        Args:
            camera_id: Camera that detected motion
            image_base64: Base64-encoded image
            image_url: URL to fetch image from camera
            metadata: Additional data (timestamp, etc)
        
        Returns:
            Processing result
        """
        from .camera_manager import CameraManager
        from .vision_analyzer import VisionAnalyzer
        
        # Check cooldown
        if self._is_cooldown_active(camera_id):
            return {
                'processed': False,
                'reason': 'cooldown_active',
                'cooldown_remaining': MOTION_COOLDOWN - (datetime.now() - self._last_motion[camera_id]).total_seconds()
            }
        
        cam_mgr = CameraManager(self.db_path)
        vision = VisionAnalyzer(self.db_path)
        
        # Get camera info
        cameras = cam_mgr.get_cameras()
        camera = next((c for c in cameras if c['camera_id'] == camera_id), None)
        
        if not camera:
            return {'error': f'Unknown camera: {camera_id}'}
        
        # Update camera status
        cam_mgr.update_camera_status(camera_id, 'online')
        
        # Analyze image
        if image_base64:
            analysis = vision.analyze_image(image_base64=image_base64, camera_id=camera_id)
        elif image_url:
            analysis = vision.analyze_from_url(image_url, camera_id=camera_id)
        else:
            analysis = {'detection': 'motion_only', 'description': 'Motion detected, no image'}
        
        # Log event
        event_id = cam_mgr.log_event(
            camera_id=camera_id,
            event_type=analysis.get('detection', 'motion'),
            ai_analysis=json.dumps(analysis),
            confidence=analysis.get('confidence', 0.0)
        )
        
        # Determine if we should alert
        should_alert = self._should_alert(analysis, camera)
        
        result = {
            'processed': True,
            'event_id': event_id,
            'camera': camera['name'],
            'location': camera['location'],
            'analysis': analysis,
            'alert_sent': False
        }
        
        if should_alert and self._alert_callback:
            alert_msg = self._format_alert(camera, analysis)
            try:
                self._alert_callback(alert_msg, analysis)
                result['alert_sent'] = True
            except Exception as e:
                result['alert_error'] = str(e)
        
        # Update cooldown
        self._update_cooldown(camera_id)
        
        return result
    
    def _should_alert(self, analysis: Dict, camera: Dict) -> bool:
        """Determine if this event should trigger an alert"""
        # Always alert on errors
        if 'error' in analysis:
            return False  # Don't spam on errors
        
        action = analysis.get('recommended_action', 'log')
        threat = analysis.get('threat_level', 'none')
        detection = analysis.get('detection', 'unknown')
        
        # Alert on high threat or explicit alert recommendation
        if threat in ('high', 'medium') or action in ('alert', 'investigate'):
            return True
        
        # Alert on person detection (configurable later)
        if detection == 'person':
            return True
        
        return False
    
    def _format_alert(self, camera: Dict, analysis: Dict) -> str:
        """Format alert message for Telegram"""
        threat_emoji = {
            'none': '🟢',
            'low': '🟡', 
            'medium': '🟠',
            'high': '🔴'
        }
        
        threat = analysis.get('threat_level', 'unknown')
        emoji = threat_emoji.get(threat, '⚠️')
        
        msg = f"{emoji} <b>Ophanim Alert</b>\n\n"
        msg += f"📷 Camera: <b>{camera['name']}</b>\n"
        msg += f"📍 Location: {camera['location']}\n"
        msg += f"🕐 Time: {datetime.now().strftime('%H:%M:%S')}\n\n"
        
        msg += f"<b>Detection:</b> {analysis.get('detection', 'Unknown')}\n"
        msg += f"<b>Threat:</b> {threat}\n"
        msg += f"<b>Description:</b> {analysis.get('description', 'N/A')}\n"
        
        if analysis.get('person_type') and analysis['person_type'] != 'n/a':
            msg += f"<b>Person Type:</b> {analysis['person_type']}\n"
        
        msg += f"\n<b>Action:</b> {analysis.get('recommended_action', 'review')}"
        
        return msg

