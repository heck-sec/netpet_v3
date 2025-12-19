#!/usr/bin/env python3
"""
NetPet Stance Coordinator
Handles stance synchronization between devices (Potato ↔ Pi Zero)
"""

import sqlite3
import subprocess
import json
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime


class StanceCoordinator:
    """Coordinate stances between NetPet devices"""
    
    def __init__(self, device_hostname: str = "lepotato"):
        self.device_hostname = device_hostname
        self.db_path = Path("/opt/netpet/db/grimoire.db")
        self.potato_ip = "100.72.32.3"
        self.pizero_ip = "100.117.227.81"
    
    def detect_location(self) -> str:
        """
        Detect current location context
        Returns: 'home', 'mobile', or 'offline'
        """
        # If we ARE the Potato, we're always home
        if self.device_hostname == "lepotato":
            return "home"
        
        # Pi Zero: Check if we can reach Potato
        if self._can_ping(self.potato_ip):
            return "home"
        
        # Check if on home network (can reach router)
        if self._can_ping("192.168.1.1"):
            return "home"
        
        # Check if we have any network at all
        if self._has_network():
            return "mobile"
        
        return "offline"
    
    def _can_ping(self, ip: str, timeout: int = 2) -> bool:
        """Check if IP is reachable"""
        try:
            result = subprocess.run(
                ['ping', '-c', '1', '-W', str(timeout), ip],
                capture_output=True,
                timeout=timeout + 1
            )
            return result.returncode == 0
        except:
            return False
    
    def _has_network(self) -> bool:
        """Check if device has any network connectivity"""
        try:
            result = subprocess.run(
                ['ip', 'route', 'get', '8.8.8.8'],
                capture_output=True,
                timeout=2
            )
            return result.returncode == 0
        except:
            return False
    
    def get_potato_stance(self) -> Optional[Dict]:
        """
        Get current stance from Potato (for Pi Zero when home)
        Returns None if can't reach Potato
        """
        if self.device_hostname == "lepotato":
            return None  # We ARE the Potato
        
        try:
            # Try to read Potato's stance via SSH
            result = subprocess.run(
                [
                    'ssh', '-o', 'ConnectTimeout=2', '-o', 'StrictHostKeyChecking=no',
                    f'root@{self.potato_ip}',
                    'sqlite3 /opt/netpet/db/grimoire.db "SELECT current_stance, scan_interval, auto_mode FROM stance_state WHERE device_hostname=\'lepotato\' LIMIT 1"'
                ],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0 and result.stdout.strip():
                parts = result.stdout.strip().split('|')
                if len(parts) >= 3:
                    return {
                        'current_stance': parts[0],
                        'scan_interval': int(parts[1]),
                        'auto_mode': bool(int(parts[2])),
                        'source': 'potato'
                    }
        except:
            pass
        
        return None
    
    def should_sync_from_potato(self) -> bool:
        """
        Determine if Pi Zero should sync stance from Potato
        """
        if self.device_hostname == "lepotato":
            return False  # Potato doesn't sync from itself
        
        location = self.detect_location()
        
        # Only sync when home
        if location != "home":
            return False
        
        # Check if sync is enabled in config
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.execute("""
                SELECT value FROM settings 
                WHERE key = 'pizero_sync_stance'
            """)
            row = cursor.fetchone()
            
            if row:
                return row[0].lower() in ('1', 'true', 'yes', 'enabled')
            
            # Default: sync when home
            return True
        finally:
            conn.close()
    
    def get_effective_stance(self) -> Dict:
        """
        Get the stance this device should use
        - Potato: always uses its own stance
        - Pi Zero at home: syncs from Potato (if enabled)
        - Pi Zero mobile/offline: uses its own stance
        """
        location = self.detect_location()
        
        # Pi Zero at home: try to sync from Potato
        if self.device_hostname == "pizero" and location == "home":
            if self.should_sync_from_potato():
                potato_stance = self.get_potato_stance()
                if potato_stance:
                    return {
                        **potato_stance,
                        'location': location,
                        'sync_mode': 'following_potato'
                    }
        
        # Otherwise use local stance
        from core.stance_engine import StanceEngine
        engine = StanceEngine(device_hostname=self.device_hostname)
        local_stance = engine.get_current_stance()
        
        return {
            **local_stance,
            'location': location,
            'sync_mode': 'local'
        }

