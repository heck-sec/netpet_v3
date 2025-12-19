"""
HeckSec Vault Bridge - NetPet ↔ HeckSec Integration

Detects when HeckSec USB is mounted and vault is running.
Provides interface for NetPet to interact with the vault.

Architecture:
- HeckSec runs on USB (localhost:8080 web UI, localhost:5001 API)
- NetPet on Potato can detect vault status via Tailscale
- Future: WebAuthn, TOTP, biometric unlock flows
"""

import os
import json
import logging
import requests
from pathlib import Path
from typing import Optional, Dict, List
from datetime import datetime

logger = logging.getLogger(__name__)

# HeckSec endpoints
HECKSEC_WEB_PORT = 8080
HECKSEC_API_PORT = 5001
HECKSEC_HOSTS = [
    'localhost',           # Local USB
    '127.0.0.1',
    '100.124.53.122',     # Mac via Tailscale (HeckSec USB host)
    '100.72.32.3',        # Potato via Tailscale
]

# Known USB mount points
USB_MOUNT_PATHS = [
    '/Volumes/USB321FD/HeckSec',           # macOS
    '/media/usb/HeckSec',                   # Linux
    '/mnt/usb/HeckSec',                     # Linux alt
    '/run/media/*/HeckSec',                 # systemd
]


class HeckSecBridge:
    """Bridge between NetPet and HeckSec Vault"""
    
    def __init__(self, api_host: str = None, api_port: int = None):
        self.api_host = api_host
        self.api_port = api_port or HECKSEC_API_PORT
        self.web_port = HECKSEC_WEB_PORT
        self._status_cache = None
        self._last_check = None
    
    def detect_usb(self) -> Optional[str]:
        """Detect if HeckSec USB is mounted. Returns mount path or None."""
        import glob
        
        for pattern in USB_MOUNT_PATHS:
            if '*' in pattern:
                matches = glob.glob(pattern)
                if matches:
                    return matches[0]
            elif os.path.exists(pattern):
                return pattern
        return None
    
    def detect_api(self, timeout: float = 2.0) -> Optional[Dict]:
        """
        Detect if HeckSec API is running.
        Returns health check response or None.
        """
        hosts = [self.api_host] if self.api_host else HECKSEC_HOSTS
        
        for host in hosts:
            try:
                url = f"http://{host}:{self.api_port}/health"
                resp = requests.get(url, timeout=timeout)
                if resp.status_code == 200:
                    data = resp.json()
                    data['host'] = host
                    self.api_host = host
                    return data
            except Exception:
                continue
        return None
    
    def detect_web_ui(self, timeout: float = 2.0) -> bool:
        """Check if web UI is responding"""
        hosts = [self.api_host] if self.api_host else HECKSEC_HOSTS
        
        for host in hosts:
            try:
                url = f"http://{host}:{self.web_port}/"
                resp = requests.get(url, timeout=timeout)
                if resp.status_code == 200 and 'HeckSec' in resp.text:
                    return True
            except Exception:
                continue
        return False
    
    def get_status(self, force_refresh: bool = False) -> Dict:
        """Get full HeckSec status"""
        status = {
            'timestamp': datetime.now().isoformat(),
            'usb_mounted': False,
            'usb_path': None,
            'api_online': False,
            'api_host': None,
            'web_ui_online': False,
            'vault_unlocked': False,  # Future: detect unlock state
            'entry_count': 0,
        }

        # Check USB (local only)
        usb_path = self.detect_usb()
        if usb_path:
            status['usb_mounted'] = True
            status['usb_path'] = usb_path

        # Check API
        api_status = self.detect_api()
        if api_status:
            status['api_online'] = True
            status['api_host'] = api_status.get('host')

            # Get entry count from API (works remotely)
            stats = self.get_stats()
            if stats:
                status['entry_count'] = stats.get('vault_entries', 0)

        # If API not available but USB is, read locally
        if status['entry_count'] == 0 and usb_path:
            vault_file = Path(usb_path) / 'data' / 'vault.json'
            if vault_file.exists():
                try:
                    with open(vault_file) as f:
                        vault_data = json.load(f)
                        status['entry_count'] = len(vault_data.get('entries', []))
                except Exception as e:
                    logger.warning(f"Could not read vault.json: {e}")

        # Check Web UI
        status['web_ui_online'] = self.detect_web_ui()

        self._status_cache = status
        self._last_check = datetime.now()

        return status
    
    def get_stats(self) -> Optional[Dict]:
        """Get vault statistics from API"""
        if not self.api_host:
            self.detect_api()
        if not self.api_host:
            return None
            
        try:
            url = f"http://{self.api_host}:{self.api_port}/api/stats"
            resp = requests.get(url, timeout=5)
            if resp.status_code == 200:
                return resp.json().get('stats')
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
        return None


# Singleton instance
_bridge = None

def get_bridge() -> HeckSecBridge:
    """Get or create the HeckSec bridge singleton"""
    global _bridge
    if _bridge is None:
        _bridge = HeckSecBridge()
    return _bridge

