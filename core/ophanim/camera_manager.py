#!/usr/bin/env python3
"""
Ophanim Camera Manager
Handles registration and management of ESP-CAM devices
"""
import os
import sqlite3
import json
import hashlib
import secrets
from datetime import datetime
from typing import Dict, List, Optional

DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')


class CameraManager:
    """Manage Ophanim camera network"""
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
        self._ensure_tables()
    
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _ensure_tables(self):
        """Create ophanim tables if they don't exist"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.executescript("""
            -- Camera registry
            CREATE TABLE IF NOT EXISTS ophanim_cameras (
                id INTEGER PRIMARY KEY,
                camera_id TEXT UNIQUE NOT NULL,      -- Short ID like 'CAM1'
                name TEXT NOT NULL,                   -- Human name like 'Front Door'
                mac TEXT,                             -- ESP-CAM MAC
                ip TEXT,                              -- Current IP
                location TEXT,                        -- Room/area
                auth_token TEXT NOT NULL,             -- Secret token for webhook auth
                capabilities TEXT DEFAULT '{}',       -- JSON: motion, night_vision, etc
                status TEXT DEFAULT 'offline',        -- online/offline/error
                last_seen TIMESTAMP,
                last_motion TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            
            -- Motion events
            CREATE TABLE IF NOT EXISTS ophanim_events (
                id INTEGER PRIMARY KEY,
                camera_id TEXT NOT NULL,
                event_type TEXT NOT NULL,             -- motion/person/vehicle/unknown
                image_path TEXT,                      -- Local path to captured image
                ai_analysis TEXT,                     -- Claude Vision response
                confidence REAL,                      -- AI confidence score
                alert_sent BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (camera_id) REFERENCES ophanim_cameras(camera_id)
            );
            
            -- AI analysis cache (avoid re-analyzing same images)
            CREATE TABLE IF NOT EXISTS ophanim_analysis_cache (
                id INTEGER PRIMARY KEY,
                image_hash TEXT UNIQUE NOT NULL,
                analysis TEXT NOT NULL,
                model TEXT,                           -- claude-3-sonnet, etc
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        conn.close()
    
    def register_camera(self, name: str, location: str, 
                       camera_id: str = None, mac: str = None) -> Dict:
        """Register a new camera in the Ophanim network"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        # Generate camera ID if not provided
        if not camera_id:
            cursor.execute("SELECT COUNT(*) FROM ophanim_cameras")
            count = cursor.fetchone()[0]
            camera_id = f"CAM{count + 1}"
        
        # Generate auth token (camera must include this in webhook calls)
        auth_token = secrets.token_urlsafe(32)
        
        try:
            cursor.execute("""
                INSERT INTO ophanim_cameras (camera_id, name, location, mac, auth_token)
                VALUES (?, ?, ?, ?, ?)
            """, (camera_id, name, location, mac, auth_token))
            conn.commit()
            
            return {
                'success': True,
                'camera_id': camera_id,
                'auth_token': auth_token,
                'webhook_url': f"http://100.72.32.3:5678/webhook/ophanim/{camera_id}",
                'message': f"Camera '{name}' registered as {camera_id}"
            }
        except sqlite3.IntegrityError:
            return {'success': False, 'error': f"Camera {camera_id} already exists"}
        finally:
            conn.close()
    
    def get_cameras(self, status: str = None) -> List[Dict]:
        """Get all cameras, optionally filtered by status"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        if status:
            cursor.execute("SELECT * FROM ophanim_cameras WHERE status = ?", (status,))
        else:
            cursor.execute("SELECT * FROM ophanim_cameras ORDER BY camera_id")
        
        cameras = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return cameras
    
    def update_camera_status(self, camera_id: str, status: str, ip: str = None):
        """Update camera status (called by heartbeat/webhook)"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        if ip:
            cursor.execute("""
                UPDATE ophanim_cameras 
                SET status = ?, ip = ?, last_seen = CURRENT_TIMESTAMP
                WHERE camera_id = ?
            """, (status, ip, camera_id))
        else:
            cursor.execute("""
                UPDATE ophanim_cameras 
                SET status = ?, last_seen = CURRENT_TIMESTAMP
                WHERE camera_id = ?
            """, (status, camera_id))
        
        conn.commit()
        conn.close()
    
    def verify_auth_token(self, camera_id: str, token: str) -> bool:
        """Verify camera auth token (for webhook security)"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT auth_token FROM ophanim_cameras WHERE camera_id = ?
        """, (camera_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return False
        
        # Constant-time comparison to prevent timing attacks
        return secrets.compare_digest(row['auth_token'], token)
    
    def log_event(self, camera_id: str, event_type: str, 
                  image_path: str = None, ai_analysis: str = None,
                  confidence: float = None) -> int:
        """Log a motion/detection event"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO ophanim_events 
            (camera_id, event_type, image_path, ai_analysis, confidence)
            VALUES (?, ?, ?, ?, ?)
        """, (camera_id, event_type, image_path, ai_analysis, confidence))
        
        event_id = cursor.lastrowid
        
        # Update camera last_motion
        cursor.execute("""
            UPDATE ophanim_cameras SET last_motion = CURRENT_TIMESTAMP
            WHERE camera_id = ?
        """, (camera_id,))
        
        conn.commit()
        conn.close()
        return event_id

