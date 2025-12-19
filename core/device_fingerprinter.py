#!/usr/bin/env python3
"""
NetPet Device Fingerprinting System
Automatically identifies device types using multiple signals
"""

import subprocess
import re
import socket
import json
from typing import Dict, Optional, List

class DeviceFingerprinter:
    """
    Multi-signal device fingerprinting
    Uses: MAC vendor, hostname patterns, mDNS, port scanning, behavior
    """
    
    def __init__(self):
        self.hostname_patterns = {
            'mobile': [
                r'iphone', r'ipad', r'android', r'galaxy', r'pixel',
                r'oneplus', r'xiaomi', r'huawei', r'oppo'
            ],
            'laptop': [
                r'macbook', r'laptop', r'notebook', r'thinkpad',
                r'latitude', r'precision', r'xps'
            ],
            'desktop': [
                r'desktop', r'pc-', r'workstation', r'imac',
                r'tower', r'gaming'
            ],
            'iot': [
                r'esp', r'arduino', r'raspberry', r'heltec',
                r'sensor', r'mqtt', r'zigbee', r'zwave'
            ],
            'camera': [
                r'camera', r'cam-', r'ipcam', r'nvr', r'dvr',
                r'ring', r'nest', r'wyze', r'arlo'
            ],
            'network': [
                r'router', r'switch', r'ap-', r'access-point',
                r'gateway', r'modem', r'bridge'
            ],
            'gaming': [
                r'playstation', r'ps[345]', r'xbox', r'nintendo',
                r'switch', r'steam'
            ],
            'tv': [
                r'tv', r'roku', r'firetv', r'chromecast',
                r'appletv', r'smarttv'
            ]
        }
        
        self.vendor_patterns = {
            'mobile': [
                'Apple', 'Samsung', 'Google', 'OnePlus', 'Xiaomi',
                'Huawei', 'Oppo', 'Vivo', 'Motorola', 'LG'
            ],
            'iot': [
                'Espressif', 'Raspberry Pi', 'Arduino', 'Texas Instruments',
                'Nordic Semiconductor', 'Silicon Labs'
            ],
            'camera': [
                'Hikvision', 'Dahua', 'Ring', 'Nest', 'Wyze',
                'Arlo', 'Axis', 'Ubiquiti'
            ],
            'network': [
                'Cisco', 'Netgear', 'TP-Link', 'Asus', 'Linksys',
                'Ubiquiti', 'MikroTik', 'D-Link'
            ],
            'gaming': [
                'Sony', 'Microsoft', 'Nintendo', 'Valve'
            ]
        }
    
    def fingerprint(self, mac: str, ip: str, vendor: str = None, hostname: str = None) -> Dict:
        """
        Comprehensive device fingerprinting
        
        Returns:
            {
                'device_type': 'mobile|laptop|desktop|iot|camera|network|gaming|tv|unknown',
                'confidence': 0.0-1.0,
                'hostname': 'resolved hostname',
                'signals': ['vendor_match', 'hostname_pattern', 'mdns', 'port_scan']
            }
        """
        signals = []
        confidence = 0.0
        device_type = 'unknown'
        
        # SIGNAL 1: Vendor matching
        if vendor:
            for dtype, vendors in self.vendor_patterns.items():
                if any(v.lower() in vendor.lower() for v in vendors):
                    device_type = dtype
                    confidence += 0.4
                    signals.append('vendor_match')
                    break
        
        # SIGNAL 2: Hostname pattern matching
        if not hostname or hostname == 'unknown':
            hostname = self._resolve_hostname(ip)
        
        if hostname and hostname != 'unknown':
            for dtype, patterns in self.hostname_patterns.items():
                if any(re.search(p, hostname.lower()) for p in patterns):
                    if device_type == 'unknown':
                        device_type = dtype
                        confidence += 0.5
                    elif device_type == dtype:
                        confidence += 0.3  # Reinforces existing match
                    signals.append('hostname_pattern')
                    break
        
        # SIGNAL 3: mDNS discovery
        mdns_info = self._mdns_lookup(ip)
        if mdns_info:
            signals.append('mdns')
            confidence += 0.2
        
        # Cap confidence at 1.0
        confidence = min(confidence, 1.0)
        
        return {
            'device_type': device_type,
            'confidence': confidence,
            'hostname': hostname if hostname else 'unknown',
            'signals': signals,
            'mdns_info': mdns_info
        }
    
    def _resolve_hostname(self, ip: str) -> Optional[str]:
        """Try to resolve hostname via DNS"""
        try:
            hostname = socket.gethostbyaddr(ip)[0]
            return hostname
        except:
            return None
    
    def _mdns_lookup(self, ip: str) -> Optional[Dict]:
        """Try mDNS/Bonjour discovery"""
        # TODO: Implement avahi-browse or dns-sd lookup
        return None


