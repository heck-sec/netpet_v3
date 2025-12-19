#!/usr/bin/env python3
"""
NetPet Pattern Engine
Extracts patterns from user classifications and applies them to similar devices
"""

import sqlite3
import json
import re
from typing import Dict, List, Tuple, Optional
from datetime import datetime

class PatternEngine:
    """
    Self-improving pattern recognition engine
    Learns from user classifications and applies patterns to similar devices
    """
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
    
    def extract_pattern(self, device: Dict, user_classification: Dict) -> Dict:
        """
        Extract pattern from a classified device
        
        Args:
            device: Device data (vendor, hostname, ip, ports, etc.)
            user_classification: User's classification (device_type, ownership, purpose)
        
        Returns:
            Pattern dict with indicators and weights
        """
        pattern = {
            'indicators': {},
            'weights': {},
            'classification': user_classification
        }
        
        # Vendor (high weight - 40%)
        if device.get('vendor') and device['vendor'] != 'unknown':
            pattern['indicators']['vendor'] = device['vendor']
            pattern['weights']['vendor'] = 0.4
        
        # Hostname (medium weight - 30%)
        if device.get('hostname') and device['hostname'] != 'unknown':
            keywords = self._extract_hostname_keywords(device['hostname'])
            if keywords:
                pattern['indicators']['hostname_keywords'] = keywords
                pattern['weights']['hostname'] = 0.3
        
        # IP pattern (low weight - 10%)
        if device.get('ip') and device['ip'] != 'unknown':
            ip_pattern = self._extract_ip_pattern(device['ip'])
            if ip_pattern:
                pattern['indicators']['ip_pattern'] = ip_pattern
                pattern['weights']['ip'] = 0.1
        
        # Port profile (medium weight - 20%)
        ports = self._get_device_ports(device)
        if ports:
            pattern['indicators']['port_profile'] = ports
            pattern['weights']['ports'] = 0.2
        
        return pattern
    
    def _extract_hostname_keywords(self, hostname: str) -> List[str]:
        """Extract meaningful keywords from hostname"""
        # Remove common suffixes
        hostname = re.sub(r'\.(local|lan|home)$', '', hostname.lower())
        
        # Split on common separators
        parts = re.split(r'[-_\.]', hostname)
        
        # Filter out numbers and short parts
        keywords = [p for p in parts if len(p) > 2 and not p.isdigit()]
        
        return keywords[:3]  # Max 3 keywords
    
    def _extract_ip_pattern(self, ip: str) -> Optional[str]:
        """Extract pattern from IP (e.g., ends with .254 = gateway)"""
        if ip.endswith('.254'):
            return '.*\\.254$'
        elif ip.endswith('.1'):
            return '.*\\.1$'
        return None
    
    def _get_device_ports(self, device: Dict) -> List[int]:
        """Get open ports from device (from investigations findings column)"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            # Get most recent investigation with ports from findings column
            cursor.execute("""
                SELECT findings FROM investigations
                WHERE mac = ?
                AND findings IS NOT NULL
                AND status = 'complete'
                ORDER BY completed_at DESC LIMIT 1
            """, (device.get('mac'),))

            row = cursor.fetchone()
            if row and row['findings']:
                try:
                    findings = json.loads(row['findings'])

                    # Try different possible structures for port data
                    # Option 1: findings.ports.open
                    if 'ports' in findings and 'open' in findings['ports']:
                        return findings['ports']['open']

                    # Option 2: findings.open_ports
                    if 'open_ports' in findings:
                        return findings['open_ports']

                    # Option 3: findings.port_scan.open_ports
                    if 'port_scan' in findings and 'open_ports' in findings['port_scan']:
                        return findings['port_scan']['open_ports']

                except Exception as e:
                    # Silently fail - no ports available
                    pass
        finally:
            conn.close()

        return []
    
    def find_similar_devices(self, pattern: Dict, min_score: float = 0.5) -> List[Tuple[Dict, float]]:
        """
        Find devices matching pattern
        
        Args:
            pattern: Pattern to match against
            min_score: Minimum similarity score (0.0-1.0)
        
        Returns:
            List of (device, score) tuples sorted by score
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        candidates = []
        
        try:
            # Get all devices (NORMALIZED SCHEMA - use v_devices_full view)
            cursor.execute("SELECT * FROM v_devices_full WHERE mac IS NOT NULL")
            devices = cursor.fetchall()

            for device_row in devices:
                device = dict(device_row)
                score = self.calculate_similarity(device, pattern)

                if score >= min_score:
                    candidates.append((device, score))
        
        finally:
            conn.close()
        
        # Sort by score descending
        return sorted(candidates, key=lambda x: x[1], reverse=True)
    
    def calculate_similarity(self, device: Dict, pattern: Dict) -> float:
        """
        Calculate similarity score between device and pattern
        
        Args:
            device: Device to check
            pattern: Pattern to match against
        
        Returns:
            Similarity score (0.0-1.0)
        """
        score = 0.0
        indicators = pattern.get('indicators', {})
        weights = pattern.get('weights', {})
        
        # Vendor match (40% weight)
        if 'vendor' in indicators:
            if device.get('vendor') == indicators['vendor']:
                score += weights.get('vendor', 0.4)
        
        # Hostname keywords match (30% weight)
        if 'hostname_keywords' in indicators:
            device_hostname = (device.get('hostname') or '').lower()
            pattern_keywords = indicators['hostname_keywords']
            
            matching = sum(1 for kw in pattern_keywords if kw in device_hostname)
            if pattern_keywords:
                keyword_score = matching / len(pattern_keywords)
                score += weights.get('hostname', 0.3) * keyword_score
        
        # IP pattern match (10% weight)
        if 'ip_pattern' in indicators:
            device_ip = device.get('ip', '')
            if re.match(indicators['ip_pattern'], device_ip):
                score += weights.get('ip', 0.1)
        
        # Port profile match (20% weight)
        if 'port_profile' in indicators:
            device_ports = set(self._get_device_ports(device))
            pattern_ports = set(indicators['port_profile'])
            
            if device_ports and pattern_ports:
                overlap = len(device_ports & pattern_ports) / len(pattern_ports)
                score += weights.get('ports', 0.2) * overlap
        
        return min(score, 1.0)  # Cap at 1.0

