#!/usr/bin/env python3
"""
Ophanim Vision Analyzer
Sends images to Claude Vision API via n8n webhook for analysis
"""
import os
import base64
import hashlib
import json
import requests
from datetime import datetime
from typing import Dict, Optional
import sqlite3

DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')

# n8n webhook for vision analysis
N8N_VISION_WEBHOOK = os.environ.get(
    'N8N_VISION_WEBHOOK', 
    'http://100.72.32.3:5678/webhook/ophanim_vision'
)

# Security analysis prompt for Claude
SECURITY_ANALYSIS_PROMPT = """You are a home security AI assistant for NetPet/Ophanim system.
Analyze this security camera image and provide:

1. DETECTION: What/who do you see? (person, vehicle, animal, nothing, unknown)
2. THREAT_LEVEL: none, low, medium, high
3. DESCRIPTION: Brief description of the scene (1-2 sentences)
4. FAMILIAR: Does this look like a delivery person, neighbor, intruder, family member?
5. ACTION: Recommended action (ignore, log, alert_owner, investigate)

Respond in JSON format:
{
    "detection": "person|vehicle|animal|nothing|unknown",
    "threat_level": "none|low|medium|high",
    "description": "Brief description",
    "person_type": "delivery|neighbor|family|stranger|unknown|n/a",
    "recommended_action": "ignore|log|alert|investigate",
    "confidence": 0.0-1.0,
    "details": "Any additional observations"
}

Be concise. Prioritize security-relevant information."""


class VisionAnalyzer:
    """Analyze camera images using Claude Vision via n8n"""
    
    def __init__(self, db_path: str = None, webhook_url: str = None):
        self.db_path = db_path or DB_PATH
        self.webhook_url = webhook_url or N8N_VISION_WEBHOOK
    
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _image_to_base64(self, image_path: str) -> str:
        """Convert image file to base64"""
        with open(image_path, 'rb') as f:
            return base64.b64encode(f.read()).decode('utf-8')
    
    def _get_image_hash(self, image_data: bytes) -> str:
        """Get SHA256 hash of image for caching"""
        return hashlib.sha256(image_data).hexdigest()[:16]
    
    def _check_cache(self, image_hash: str) -> Optional[Dict]:
        """Check if we've already analyzed this image"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT analysis FROM ophanim_analysis_cache 
            WHERE image_hash = ?
        """, (image_hash,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return json.loads(row['analysis'])
        return None
    
    def _save_cache(self, image_hash: str, analysis: Dict, model: str = 'claude-3-sonnet'):
        """Cache analysis result"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO ophanim_analysis_cache 
                (image_hash, analysis, model) VALUES (?, ?, ?)
            """, (image_hash, json.dumps(analysis), model))
            conn.commit()
        except Exception as e:
            print(f"Cache save error: {e}")
        finally:
            conn.close()
    
    def analyze_image(self, image_path: str = None, image_base64: str = None,
                     camera_id: str = None, use_cache: bool = True) -> Dict:
        """
        Analyze an image using Claude Vision via n8n
        
        Args:
            image_path: Path to image file
            image_base64: Base64-encoded image data
            camera_id: Camera that captured this image
            use_cache: Check cache before calling API
        
        Returns:
            Analysis result dict
        """
        # Get image data
        if image_path:
            with open(image_path, 'rb') as f:
                image_data = f.read()
            image_b64 = base64.b64encode(image_data).decode('utf-8')
        elif image_base64:
            image_data = base64.b64decode(image_base64)
            image_b64 = image_base64
        else:
            return {'error': 'No image provided'}
        
        # Check cache
        image_hash = self._get_image_hash(image_data)
        if use_cache:
            cached = self._check_cache(image_hash)
            if cached:
                cached['from_cache'] = True
                return cached
        
        # Send to n8n webhook for Claude Vision analysis
        try:
            payload = {
                'image': image_b64,
                'camera_id': camera_id,
                'prompt': SECURITY_ANALYSIS_PROMPT,
                'timestamp': datetime.now().isoformat()
            }
            
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                
                # Cache successful analysis
                if 'error' not in result:
                    self._save_cache(image_hash, result)
                
                result['from_cache'] = False
                return result
            else:
                return {
                    'error': f'n8n webhook error: {response.status_code}',
                    'response': response.text[:200]
                }
                
        except requests.exceptions.Timeout:
            return {'error': 'Vision API timeout (30s)'}
        except requests.exceptions.RequestException as e:
            return {'error': f'Request failed: {str(e)}'}
        except json.JSONDecodeError:
            return {'error': 'Invalid JSON response from n8n'}
    
    def analyze_from_url(self, image_url: str, camera_id: str = None) -> Dict:
        """Analyze image from URL (for ESP-CAM direct capture)"""
        try:
            response = requests.get(image_url, timeout=10)
            if response.status_code == 200:
                image_b64 = base64.b64encode(response.content).decode('utf-8')
                return self.analyze_image(image_base64=image_b64, camera_id=camera_id)
            else:
                return {'error': f'Failed to fetch image: {response.status_code}'}
        except Exception as e:
            return {'error': f'URL fetch failed: {str(e)}'}

