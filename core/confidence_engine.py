#!/usr/bin/env python3
"""
NetPet Confidence Engine - Multi-Signal Correlation
Combines ALL signals (DHCP, p0f, nmap, ports, vendor, hostname) into unified confidence score
"""

import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class ConfidenceEngine:
    """
    Multi-signal correlation engine for device classification
    
    Signal Reliability Hierarchy (most → least reliable):
    1. DHCP fingerprint (0.6/0.35) - Direct OS signature, hard to spoof
    2. nmap OS detection (0.7) - Active scan, very reliable when available
    3. p0f passive (0.4) - TCP/IP stack patterns
    4. Open ports (0.3) - Service footprint (contextual)
    5. Services (0.4) - Banner grabs + version detection
    6. Hostname (0.2/0.1) - Pattern matching (easily spoofed)
    7. MAC vendor (0.15) - Manufacturer hint only
    """
    
    # Base weights for passive signals
    WEIGHTS = {
        'dhcp_exact': 0.6,       # Exact DHCP fingerprint match
        'dhcp_partial': 0.35,    # Partial/family match
        'p0f': 0.4,              # Passive OS fingerprinting
        'mac_vendor': 0.15,      # MAC vendor match
        'hostname_strong': 0.2,  # Clear device name pattern
        'hostname_weak': 0.1,    # Generic pattern
    }
    
    # Active scan weights (when available)
    ACTIVE_WEIGHTS = {
        'nmap_os': 0.7,          # Active OS detection
        'services': 0.4,         # Service detection with versions
        'open_ports': 0.3,       # Port signature matching
    }
    
    # Confidence decay (drops over time without confirmation)
    DECAY_RATE = 0.05  # 5% per week
    
    def __init__(self):
        self.signal_history = {}
    
    def calculate_confidence(self, signals: Dict, device_type: str = None) -> Tuple[float, List[str], Dict]:
        """
        Calculate unified confidence score from all available signals

        Args:
            signals: Dictionary of signal data
            device_type: Target device type for type-specific matching

        Returns:
            (confidence_score, evidence_list, signal_breakdown)
        """
        confidence = 0.0
        evidence = []
        breakdown = {}

        # PRIORITY 1: USER CLASSIFICATION (ALWAYS 100%)
        if signals.get('user_classified'):
            return 1.0, ['user_override'], {'user_classified': True}

        # PRIORITY 2: LEARNED PATTERNS (from user corrections)
        if signals.get('learned_pattern_match'):
            confidence = signals.get('learned_confidence', 0.95)
            evidence.append('learned_pattern')
            breakdown['learned_pattern'] = {
                'confidence': confidence,
                'pattern': signals.get('pattern_name')
            }
            # Still check other signals but learned pattern is strong base

        # PRIORITY 3: RELATIONSHIP BONUS
        relationship_bonus = 0.0
        relationship = signals.get('relationship', 'unknown')

        if relationship == 'personal':
            relationship_bonus = 0.2
            evidence.append('relationship_personal')
        elif relationship == 'friend':
            relationship_bonus = 0.1
            evidence.append('relationship_friend')
        elif relationship == 'allowlist':
            relationship_bonus = 0.05
            evidence.append('relationship_allowlist')
        elif relationship == 'enemy':
            # Enemies get NO bonus (we're watching them closely)
            relationship_bonus = 0.0

        if relationship_bonus > 0:
            breakdown['relationship_bonus'] = {
                'bonus': relationship_bonus,
                'relationship': relationship
            }
        
        # 1. DHCP Fingerprint (PRIMARY PASSIVE SIGNAL)
        if signals.get('dhcp_exact'):
            weight = self.WEIGHTS['dhcp_exact']
            confidence += weight
            evidence.append('dhcp_exact')
            breakdown['dhcp'] = {'weight': weight, 'type': 'exact'}
        
        elif signals.get('dhcp_partial'):
            weight = self.WEIGHTS['dhcp_partial']
            confidence += weight
            evidence.append('dhcp_partial')
            breakdown['dhcp'] = {'weight': weight, 'type': 'partial'}
        
        # 2. Active OS Detection (STRONGEST WHEN AVAILABLE)
        if signals.get('nmap_os'):
            weight = self.ACTIVE_WEIGHTS['nmap_os']
            confidence += weight
            evidence.append('nmap_os')
            breakdown['nmap'] = {'weight': weight, 'os': signals['nmap_os']}
        
        # 3. Passive TCP/IP Fingerprinting
        if signals.get('p0f'):
            weight = self.WEIGHTS['p0f']
            confidence += weight
            evidence.append('p0f')
            breakdown['p0f'] = {'weight': weight, 'os': signals['p0f']}
        
        # 4. Service Detection (with versions)
        if signals.get('services') and len(signals['services']) > 0:
            weight = self.ACTIVE_WEIGHTS['services']
            confidence += weight
            evidence.append('services')
            breakdown['services'] = {'weight': weight, 'count': len(signals['services'])}
        
        # 5. Port Signature Matching
        if signals.get('port_signature_match'):
            weight = self.ACTIVE_WEIGHTS['open_ports']
            confidence += weight
            evidence.append('port_signature')
            breakdown['ports'] = {'weight': weight, 'matched': True}
        
        # 6. Hostname Pattern (SUPPORTING SIGNAL)
        # Use safe lower() calls in case hostname is explicitly None
        hostname = (signals.get('hostname') or '').lower()
        if hostname and hostname != 'unknown':
            # Strong patterns: clear device names
            strong_patterns = ['iphone', 'ipad', 'macbook', 'android', 'galaxy', 'pixel']
            if any(pattern in hostname for pattern in strong_patterns):
                weight = self.WEIGHTS['hostname_strong']
                confidence += weight
                evidence.append('hostname_strong')
                breakdown['hostname'] = {'weight': weight, 'type': 'strong'}
            else:
                weight = self.WEIGHTS['hostname_weak']
                confidence += weight
                evidence.append('hostname_weak')
                breakdown['hostname'] = {'weight': weight, 'type': 'weak'}
        
        # 7. MAC Vendor (LOWEST WEIGHT - only confirms manufacturer)
        if signals.get('mac_vendor_match'):
            weight = self.WEIGHTS['mac_vendor']
            confidence += weight
            evidence.append('mac_vendor')
            breakdown['vendor'] = {'weight': weight, 'vendor': signals.get('vendor')}
        
        # BONUS: Temporal Stability (device seen many times = more confident)
        if signals.get('sightings') and signals.get('days_known'):
            sightings = signals['sightings']
            days = signals['days_known']
            if days > 0:
                sightings_per_day = sightings / days
                if sightings_per_day > 1000:  # Always-on device
                    stability_bonus = 0.15
                    confidence += stability_bonus
                    evidence.append('temporal_stability')
                    breakdown['temporal_stability'] = {
                        'bonus': stability_bonus,
                        'sightings_per_day': sightings_per_day
                    }
                elif sightings_per_day > 100:  # Frequently seen
                    stability_bonus = 0.1
                    confidence += stability_bonus
                    evidence.append('temporal_stability')
                    breakdown['temporal_stability'] = {
                        'bonus': stability_bonus,
                        'sightings_per_day': sightings_per_day
                    }

        # BONUS: Signal Agreement (multiple confirmations)
        if len(evidence) >= 3:
            bonus = 0.1
            confidence *= (1.0 + bonus)
            breakdown['agreement_bonus'] = bonus

        # Apply relationship bonus at the end
        if relationship_bonus > 0:
            confidence += relationship_bonus
        
        # PENALTY: Conflicting Signals
        conflicts = self._detect_conflicts(signals)
        if conflicts:
            penalty = 0.15 * len(conflicts)
            confidence *= (1.0 - penalty)
            breakdown['conflict_penalty'] = {'penalty': penalty, 'conflicts': conflicts}
        
        # Apply confidence decay if last_confirmed is old
        if signals.get('last_confirmed'):
            confidence = self._apply_decay(confidence, signals['last_confirmed'])
            breakdown['decay_applied'] = True
        
        # Cap at 1.0
        confidence = min(confidence, 1.0)

        return confidence, evidence, breakdown

    def _detect_conflicts(self, signals: Dict) -> List[str]:
        """
        Detect conflicting signals (e.g., DHCP says Windows, nmap says Linux)
        Returns list of conflict descriptions
        """
        conflicts = []

        # Extract OS from different signals (guard against None values)
        dhcp_os = (signals.get('dhcp_os') or '').lower()
        nmap_os = (signals.get('nmap_os') or '').lower()
        p0f_os = (signals.get('p0f') or '').lower()

        # Check DHCP vs nmap
        if dhcp_os and nmap_os:
            if not self._os_compatible(dhcp_os, nmap_os):
                conflicts.append(f"DHCP:{dhcp_os} vs nmap:{nmap_os}")

        # Check DHCP vs p0f
        if dhcp_os and p0f_os:
            if not self._os_compatible(dhcp_os, p0f_os):
                conflicts.append(f"DHCP:{dhcp_os} vs p0f:{p0f_os}")

        # Check vendor vs OS (e.g., Apple vendor but Windows OS)
        vendor = (signals.get('vendor') or '').lower()
        if 'apple' in vendor:
            if dhcp_os and 'windows' in dhcp_os:
                conflicts.append(f"Apple vendor but Windows OS")

        return conflicts

    def _os_compatible(self, os1: str, os2: str) -> bool:
        """Check if two OS strings are compatible (same family)"""
        os_families = [
            ['windows', 'win'],
            ['mac', 'macos', 'darwin', 'osx'],
            ['linux', 'ubuntu', 'debian', 'fedora'],
            ['ios', 'iphone', 'ipad'],
            ['android'],
        ]

        for family in os_families:
            if any(f in os1 for f in family) and any(f in os2 for f in family):
                return True

        return False

    def _apply_decay(self, confidence: float, last_confirmed: str) -> float:
        """
        Apply confidence decay based on time since last confirmation
        Confidence drops 5% per week without re-validation
        """
        try:
            last_time = datetime.fromisoformat(last_confirmed)
            now = datetime.now()
            weeks_old = (now - last_time).days / 7

            if weeks_old > 0:
                decay = self.DECAY_RATE * weeks_old
                confidence *= (1.0 - min(decay, 0.5))  # Max 50% decay

        except Exception as e:
            logger.error(f"Failed to apply decay: {e}")

        return confidence

    def get_classification_recommendation(self, signals: Dict) -> Dict:
        """
        Get device type recommendation based on all signals
        Returns: {'type': 'mobile', 'confidence': 0.85, 'reasoning': '...'}
        """
        # Map OS to device types
        os_hints = []

        # DHCP OS (guard against None)
        dhcp_os = (signals.get('dhcp_os') or '').lower()
        if dhcp_os:
            if any(k in dhcp_os for k in ['ios', 'iphone', 'ipad', 'android']):
                os_hints.append('mobile')
            elif any(k in dhcp_os for k in ['windows', 'mac os', 'linux', 'ubuntu']):
                os_hints.append('computer')
            elif any(k in dhcp_os for k in ['embedded', 'iot', 'esp']):
                os_hints.append('iot')

        # Vendor hints (guard against None)
        vendor = (signals.get('vendor') or '').lower()
        if 'espressif' in vendor or 'esp' in vendor:
            os_hints.append('iot')
        elif 'apple' in vendor:
            os_hints.append('mobile')  # Could be Mac, but mobile more common

        # Port signatures
        ports = signals.get('open_ports', [])
        if 5353 in ports or 62078 in ports:  # mDNS, Airplay
            os_hints.append('mobile')
        elif 22 in ports and 80 in ports and 443 in ports:
            os_hints.append('computer')

        # Vote on device type
        if not os_hints:
            return {'type': 'unknown', 'confidence': 0.0, 'reasoning': 'No classification signals'}

        # Most common hint wins
        device_type = max(set(os_hints), key=os_hints.count)

        # Calculate confidence
        confidence, evidence, breakdown = self.calculate_confidence(signals, device_type)

        reasoning = f"Matched signals: {', '.join(evidence)}"
        if breakdown.get('conflict_penalty'):
            reasoning += f" (conflicts detected: {len(breakdown['conflict_penalty']['conflicts'])})"

        return {
            'type': device_type,
            'confidence': confidence,
            'reasoning': reasoning,
            'breakdown': breakdown
        }


