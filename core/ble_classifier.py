#!/usr/bin/env python3
"""
BLE Device Classifier
Uses company IDs, service UUIDs, and name patterns to classify BLE devices.
"""

import json
import re
from pathlib import Path
from typing import Dict, Optional, Tuple, List

# Data paths
DATA_DIR = Path("/opt/netpet/data")
BLE_DIR = DATA_DIR / "ble"
SERVICES_DIR = DATA_DIR / "services"


class BLEClassifier:
    """Classifies BLE devices from advertisement data."""
    
    def __init__(self):
        self._companies: Dict[int, dict] = {}
        self._services: Dict[str, dict] = {}
        self._name_patterns: List[Tuple[str, str, str]] = []  # (pattern, type, emoji)
        self._loaded = False
    
    def _load_data(self):
        """Lazy-load classification data."""
        if self._loaded:
            return
        
        # Load company IDs
        company_file = BLE_DIR / "company_ids.json"
        if company_file.exists():
            with open(company_file) as f:
                data = json.load(f)
                for cid, info in data.get('companies', {}).items():
                    self._companies[int(cid)] = info
        
        # Load service UUIDs
        services_file = SERVICES_DIR / "ble_services.json"
        if services_file.exists():
            with open(services_file) as f:
                data = json.load(f)
                self._services = {
                    **data.get('standard_services', {}),
                    **data.get('vendor_services', {})
                }
        
        # Name patterns for classification
        self._name_patterns = [
            (r'\[TV\]', 'tv', '📺'),
            (r'iPhone', 'phone', '📱'),
            (r'iPad', 'tablet', '📱'),
            (r'MacBook|iMac|Mac\s', 'laptop', '💻'),
            (r'AirPods|Buds|Headphones', 'audio', '🎧'),
            (r'Watch|Band|Fit', 'watch', '⌚'),
            (r'Galaxy\s*S|Galaxy\s*Note|Galaxy\s*Z', 'phone', '📱'),
            (r'Pixel\s*\d', 'phone', '📱'),
            (r'Tile|AirTag|SmartTag', 'tracker', '📍'),
            (r'Speaker|Sonos|Echo', 'speaker', '🔊'),
            (r'Controller|Joy-?Con|DualSense', 'controller', '🎮'),
            (r'Mouse|Keyboard|Trackpad', 'peripheral', '🖱️'),
            (r'Lamp|Light|Bulb|LED', 'lighting', '💡'),
            (r'Lock|Door', 'lock', '🔒'),
            (r'Thermostat|Nest', 'thermostat', '🌡️'),
            (r'Camera|Cam\b', 'camera', '📷'),
            (r'Scale|Weight', 'scale', '⚖️'),
            (r'Printer', 'printer', '🖨️'),
        ]
        
        self._loaded = True
    
    def classify(self, name: Optional[str], company_id: Optional[int], 
                 service_uuids: Optional[List[str]] = None,
                 rssi: Optional[int] = None) -> dict:
        """
        Classify a BLE device from advertisement data.
        
        Returns:
            dict with: type, emoji, manufacturer, signal, confidence
        """
        self._load_data()
        
        result = {
            'type': 'unknown',
            'emoji': '📶',
            'manufacturer': None,
            'signal': self._signal_emoji(rssi),
            'confidence': 0.0,
            'display_name': None
        }
        
        # Check company ID first (most reliable)
        if company_id and company_id in self._companies:
            info = self._companies[company_id]
            result['manufacturer'] = info.get('short_name', info['name'])
            if 'emoji' in info:
                result['emoji'] = info['emoji']
            if 'device_types' in info:
                result['type'] = info['device_types'][0]  # Default to first
            result['confidence'] = 0.4
        
        # Check name patterns (override type if found)
        if name:
            for pattern, dtype, emoji in self._name_patterns:
                if re.search(pattern, name, re.IGNORECASE):
                    result['type'] = dtype
                    result['emoji'] = emoji
                    result['confidence'] = max(result['confidence'], 0.7)
                    break
        
        # Check service UUIDs
        if service_uuids:
            for uuid in service_uuids:
                short_uuid = uuid[4:8].upper() if len(uuid) > 8 else uuid.upper()
                if short_uuid in self._services:
                    svc = self._services[short_uuid]
                    if 'Heart Rate' in svc.get('name', ''):
                        result['type'] = 'fitness'
                        result['emoji'] = '❤️'
                    elif 'HID' in svc.get('name', '') or 'Human Interface' in svc.get('name', ''):
                        result['type'] = 'controller'
                        result['emoji'] = '🎮'
                    result['confidence'] = max(result['confidence'], 0.5)
        
        # Generate display name
        if name and not self._is_mac_name(name):
            result['display_name'] = name
        elif result['manufacturer']:
            result['display_name'] = f"{result['manufacturer']} Device"
        
        return result
    
    def _signal_emoji(self, rssi: Optional[int]) -> str:
        """Convert RSSI to signal strength emoji."""
        if rssi is None:
            return '❓'
        if rssi >= -50:
            return '🟢'
        elif rssi >= -70:
            return '🟡'
        elif rssi >= -80:
            return '🟠'
        elif rssi >= -90:
            return '🔴'
        return '⚫'
    
    def _is_mac_name(self, name: str) -> bool:
        """Check if name is just a formatted MAC address."""
        return bool(re.match(r'^[0-9A-Fa-f]{2}[-:][0-9A-Fa-f]{2}[-:][0-9A-Fa-f]{2}', name))
    
    def get_manufacturer(self, company_id: int) -> Optional[str]:
        """Get manufacturer name from company ID."""
        self._load_data()
        if company_id in self._companies:
            return self._companies[company_id]['name']
        return None


# Singleton instance
_classifier = None

def get_classifier() -> BLEClassifier:
    """Get singleton BLE classifier instance."""
    global _classifier
    if _classifier is None:
        _classifier = BLEClassifier()
    return _classifier

