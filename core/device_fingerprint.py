"""
Device Fingerprinting Module
Identifies device types based on signatures
"""
import json
import os
from typing import Optional, Dict, List

class DeviceFingerprint:
    def __init__(self):
        self.signatures_path = "/opt/netpet/data/signatures/device_signatures.json"
        self.security_path = "/opt/netpet/data/signatures/security_patterns.json"
        self.signatures = self._load_signatures()
        self.security_patterns = self._load_security_patterns()
    
    def _load_signatures(self) -> List[Dict]:
        """Load device signatures from JSON"""
        try:
            with open(self.signatures_path, 'r') as f:
                data = json.load(f)
                return data.get('signatures', [])
        except Exception as e:
            print(f"Error loading device signatures: {e}")
            return []
    
    def _load_security_patterns(self) -> Dict:
        """Load security patterns from JSON"""
        try:
            with open(self.security_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading security patterns: {e}")
            return {}
    
    def identify(self, device_info: Dict) -> Dict:
        """
        Identify device type based on available information
        
        Args:
            device_info: Dict with keys: vendor, hostname, ports, services, mac
        
        Returns:
            Dict with: type, os, category, confidence, matches
        """
        vendor = device_info.get('vendor', '').lower()
        hostname = (device_info.get('hostname') or '').lower()
        ports = device_info.get('ports', [])
        services = device_info.get('services', [])
        
        best_match = None
        best_score = 0
        matches = []
        
        for sig in self.signatures:
            score = 0
            matched_indicators = []
            
            indicators = sig.get('indicators', {})
            
            # Check vendor
            if vendor and 'vendor' in indicators:
                for v in indicators['vendor']:
                    if v.lower() in vendor:
                        score += 3
                        matched_indicators.append(f"vendor:{v}")
                        break
            
            # Check hostname patterns
            if hostname and 'hostname_patterns' in indicators:
                for pattern in indicators['hostname_patterns']:
                    if pattern.lower() in hostname:
                        score += 2
                        matched_indicators.append(f"hostname:{pattern}")
                        break
            
            # Check ports
            if ports and 'ports' in indicators:
                matching_ports = set(ports) & set(indicators['ports'])
                if matching_ports:
                    score += len(matching_ports)
                    matched_indicators.append(f"ports:{matching_ports}")
            
            # Check services
            if services and 'services' in indicators:
                for service in indicators['services']:
                    if service.lower() in [s.lower() for s in services]:
                        score += 2
                        matched_indicators.append(f"service:{service}")
            
            if score > 0:
                match = {
                    'type': sig.get('type'),
                    'os': sig.get('os'),
                    'category': sig.get('category'),
                    'score': score,
                    'indicators': matched_indicators
                }
                matches.append(match)
                
                if score > best_score:
                    best_score = score
                    best_match = match
        
        if best_match:
            # Calculate confidence (0-100)
            confidence = min(100, (best_score / 10) * 100)
            
            return {
                'type': best_match['type'],
                'os': best_match.get('os'),
                'category': best_match.get('category'),
                'confidence': round(confidence, 1),
                'score': best_score,
                'indicators': best_match['indicators'],
                'all_matches': matches
            }
        
        return {
            'type': 'unknown',
            'confidence': 0,
            'all_matches': []
        }
    
    def check_security_risks(self, device_info: Dict) -> Dict:
        """
        Check for security risks based on patterns
        
        Args:
            device_info: Dict with keys: vendor, hostname, ports
        
        Returns:
            Dict with: risks, suspicious, high_risk_ports
        """
        risks = []
        suspicious = False
        high_risk_ports = []
        
        vendor = device_info.get('vendor', '').lower()
        hostname = device_info.get('hostname', '').lower()
        ports = device_info.get('ports', [])
        
        # Check suspicious hostnames
        for pattern in self.security_patterns.get('suspicious_hostnames', []):
            if pattern.lower() in hostname:
                suspicious = True
                risks.append(f"Suspicious hostname pattern: {pattern}")
        
        # Check suspicious vendors
        for pattern in self.security_patterns.get('suspicious_vendors', []):
            if pattern.lower() in vendor:
                suspicious = True
                risks.append(f"Suspicious vendor: {pattern}")
        
        # Check high-risk ports
        port_risks = self.security_patterns.get('high_risk_ports', {})
        for port in ports:
            port_str = str(port)
            if port_str in port_risks:
                risk_info = port_risks[port_str]
                high_risk_ports.append({
                    'port': port,
                    'service': risk_info['service'],
                    'risk': risk_info['risk'],
                    'reason': risk_info['reason']
                })
                risks.append(f"Port {port} ({risk_info['service']}): {risk_info['reason']}")
        
        return {
            'suspicious': suspicious,
            'risks': risks,
            'high_risk_ports': high_risk_ports,
            'risk_count': len(risks)
        }


# Singleton instance
_fingerprint = None

def get_fingerprint() -> DeviceFingerprint:
    """Get singleton fingerprint instance"""
    global _fingerprint
    if _fingerprint is None:
        _fingerprint = DeviceFingerprint()
    return _fingerprint
