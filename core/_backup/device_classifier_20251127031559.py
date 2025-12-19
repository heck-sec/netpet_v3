#!/usr/bin/env python3
"""
NetPet Multi-Candidate Device Classifier
Returns ALL possible device types with confidence scores
Learns from user corrections over time

USES ALL AVAILABLE RESOURCES:
- 55k+ OUI database for vendor identification
- device_signatures.json for comprehensive device patterns
- port_services.json for port-based identification
- ble_services.json for Bluetooth device identification
- user_agents.json for HTTP user agent fingerprinting
- Seed classification rules from database
"""

import sqlite3
import json
import re
from typing import Dict, Optional, Tuple, List
from datetime import datetime
import os
import logging

# Import external fingerprinter
try:
    from core.external_fingerprinter import ExternalFingerprinter
    EXTERNAL_FINGERPRINTING = True
except ImportError:
    EXTERNAL_FINGERPRINTING = False
    logging.warning("External fingerprinting not available")

# Import confidence engine
try:
    from core.confidence_engine import ConfidenceEngine
    CONFIDENCE_ENGINE = True
except ImportError:
    CONFIDENCE_ENGINE = False
    logging.warning("Confidence engine not available")

logger = logging.getLogger(__name__)

class DeviceClassifier:
    """
    Multi-candidate device classification with learning
    Returns ranked list of ALL possibilities, not just best guess

    Resource-driven classification using:
    - OUI database (55k+ MAC vendors)
    - Device signatures (19 device types with ports/services/vendors)
    - Port services (52 common + 14 IoT + 14 dangerous ports)
    - BLE services (43 standard + 17 vendor services)
    - User agents (mobile, desktop, IoT device fingerprinting)
    - Seed rules (15 high-confidence patterns)
    """

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.oui_db_path = "/opt/netpet/db/oui.db"
        self.data_dir = "/opt/netpet/data"

        # Load all resources on init
        self.device_signatures = self._load_device_signatures()
        self.port_services = self._load_port_services()
        self.ble_services = self._load_ble_services()
        self.security_patterns = self._load_security_patterns()
        self.user_agents = self._load_user_agents()

        # Initialize external fingerprinter (Phase II)
        if EXTERNAL_FINGERPRINTING:
            self.external_fp = ExternalFingerprinter()
            logger.info(f"External fingerprinting enabled: {', '.join(self.external_fp.available_tools)}")
        else:
            self.external_fp = None

    def _load_device_signatures(self) -> Dict:
        """Load device signatures from JSON"""
        try:
            path = os.path.join(self.data_dir, 'signatures', 'device_signatures.json')
            with open(path, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️  Failed to load device signatures: {e}")
            return {'signatures': []}

    def _load_port_services(self) -> Dict:
        """Load port services from JSON"""
        try:
            path = os.path.join(self.data_dir, 'services', 'port_services.json')
            with open(path, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️  Failed to load port services: {e}")
            return {}

    def _load_ble_services(self) -> Dict:
        """Load BLE services from JSON"""
        try:
            path = os.path.join(self.data_dir, 'services', 'ble_services.json')
            with open(path, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️  Failed to load BLE services: {e}")
            return {}

    def _load_security_patterns(self) -> Dict:
        """Load security patterns from JSON"""
        try:
            path = os.path.join(self.data_dir, 'signatures', 'security_patterns.json')
            with open(path, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️  Failed to load security patterns: {e}")
            return {}

    def _load_user_agents(self) -> Dict:
        """Load user agent patterns for device fingerprinting"""
        try:
            path = os.path.join(self.data_dir, 'user_agents', 'user_agents.json')
            with open(path, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️  Failed to load user agents: {e}")
            return {}

    def _lookup_vendor_from_oui(self, mac: str) -> Optional[str]:
        """Look up vendor from OUI database"""
        if not mac:
            return None

        try:
            # Normalize MAC
            clean_mac = mac.replace(':', '').replace('-', '').replace('.', '').upper()

            conn = sqlite3.connect(self.oui_db_path)
            # Try 24-bit OUI (first 6 chars)
            prefix = clean_mac[:6]
            result = conn.execute(
                'SELECT vendor FROM oui WHERE prefix LIKE ? LIMIT 1',
                (prefix + '%',)
            ).fetchone()
            conn.close()

            if result:
                return result[0].strip()
        except Exception as e:
            print(f"⚠️  OUI lookup error: {e}")

        return None

    def classify_multi(self, mac: str, vendor: str = None, hostname: str = None,
                      ip: str = None, open_ports: List[int] = None) -> List[Dict]:
        """
        Classify device and return ALL possibilities with confidence scores

        Returns:
            [
                {'type': 'mobile', 'confidence': 0.85, 'signals': ['vendor', 'hostname']},
                {'type': 'iot', 'confidence': 0.45, 'signals': ['vendor']},
                ...
            ]
        """
        candidates = self._get_all_candidates(mac, vendor, hostname, ip, open_ports)

        # Sort by confidence (highest first)
        candidates.sort(key=lambda x: x['confidence'], reverse=True)

        return candidates

    def auto_classify_device(self, device: Dict, use_external: bool = False,
                             advanced: bool = False) -> Tuple[Optional[Dict], float, str]:
        """
        Automatically classify a device (legacy single-result method)

        Args:
            device: Device data
            use_external: Use external fingerprinting tools (Phase II)
            advanced: Use advanced/aggressive scanning methods

        Returns:
            (classification, confidence, reasoning)
        """
        # Try DNS-based classification first (for randomized MACs)
        dns_classification = self._classify_by_dns(device.get('mac'))
        if dns_classification:
            return dns_classification

        # Phase II: Try external fingerprinting if enabled and IP available
        if use_external and self.external_fp and device.get('ip'):
            external_result = self._classify_with_external(device, advanced)
            if external_result:
                return external_result

        # Get multi-candidate results
        candidates = self.classify_multi(
            mac=device.get('mac'),
            vendor=device.get('vendor'),
            hostname=device.get('hostname'),
            ip=device.get('ip')
        )

        if candidates:
            best = candidates[0]
            return (
                {'type': best['type']},
                best['confidence'],
                f"Matched signals: {', '.join(best['signals'])}"
            )

        return None, 0.0, "No classification patterns matched"

    def _classify_with_external(self, device: Dict, advanced: bool = False) -> Optional[Tuple[Dict, float, str]]:
        """
        Use external fingerprinting tools for classification (Phase II)
        Returns (classification, confidence, reasoning) or None
        """
        if not self.external_fp:
            return None

        ip = device.get('ip')
        mac = device.get('mac')

        if not ip:
            return None

        logger.info(f"Running external fingerprinting on {ip} (advanced={advanced})")

        try:
            fp_result = self.external_fp.fingerprint_device(ip, mac, advanced)

            if fp_result.get('classification'):
                classification = {'type': fp_result['classification']}
                confidence = fp_result.get('confidence', 0.0)

                # Build reasoning
                reasoning_parts = []
                if fp_result.get('os_detection'):
                    reasoning_parts.append(f"OS: {fp_result['os_detection']}")
                if fp_result.get('services'):
                    service_count = len(fp_result['services'])
                    reasoning_parts.append(f"{service_count} services detected")

                reasoning = f"External fingerprinting: {', '.join(reasoning_parts)}"

                logger.info(f"External classification: {classification['type']} ({confidence:.0%})")
                return (classification, confidence, reasoning)

        except Exception as e:
            logger.error(f"External fingerprinting failed for {ip}: {e}")

        return None

    def _get_dhcp_fingerprint(self, mac: str) -> Optional[Dict]:
        """
        Get DHCP fingerprint data for a device by MAC address
        Returns: {'os_match': 'Windows 10', 'os_description': '...', 'confidence': 0.85}
        """
        if not mac:
            return None

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Get most recent DHCP fingerprint for this MAC
            cursor.execute("""
                SELECT os_match, os_description, confidence, fingerprint, vendor_id
                FROM dhcp_fingerprints
                WHERE mac = ?
                ORDER BY captured_at DESC
                LIMIT 1
            """, (mac.upper(),))

            row = cursor.fetchone()
            conn.close()

            if row and row[0]:  # os_match exists
                return {
                    'os_match': row[0],
                    'os_description': row[1],
                    'confidence': row[2],
                    'fingerprint': row[3],
                    'vendor_id': row[4]
                }

        except Exception as e:
            logger.error(f"Failed to query DHCP fingerprint for {mac}: {e}")

        return None

    def _classify_by_dns(self, mac: str) -> Optional[Tuple[Dict, float, str]]:
        """
        Classify device by DNS query patterns
        Useful for devices with randomized MACs (iOS/Android privacy)
        """
        if not mac:
            return None

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Get device ID
            cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
            device = cursor.fetchone()
            if not device:
                conn.close()
                return None

            device_id = device[0]

            # Get top DNS domains
            cursor.execute("""
                SELECT domain, COUNT(*) as count
                FROM dns_queries
                WHERE device_id = ?
                GROUP BY domain
                ORDER BY count DESC
                LIMIT 20
            """, (device_id,))

            domains = [row[0] for row in cursor.fetchall()]
            conn.close()

            if not domains:
                return None

            # DNS pattern matching
            domains_str = ' '.join(domains).lower()

            # Apple device patterns
            apple_patterns = ['apple.com', 'icloud.com', 'apple-dns.net', 'mzstatic.com', 'itunes.com']
            if any(p in domains_str for p in apple_patterns):
                return ({'type': 'mobile'}, 0.85, "DNS pattern: Apple device")

            # Android patterns
            android_patterns = ['google.com', 'android.com', 'gstatic.com', 'googleapis.com']
            if any(p in domains_str for p in android_patterns):
                return ({'type': 'mobile'}, 0.80, "DNS pattern: Android device")

            # IoT patterns
            iot_patterns = ['mqtt', 'iot.', 'smartthings', 'nest.com']
            if any(p in domains_str for p in iot_patterns):
                return ({'type': 'iot'}, 0.75, "DNS pattern: IoT device")

        except Exception as e:
            print(f"DNS classification error: {e}")

        return None
    
    def _apply_rules(self, device: Dict) -> Optional[Tuple[Dict, float, str]]:
        """Apply classification rules from database"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                SELECT * FROM classification_rules
                WHERE enabled = 1
                ORDER BY confidence DESC
            """)
            
            rules = cursor.fetchall()
            
            for rule in rules:
                pattern = json.loads(rule['pattern'])
                
                # Check if device matches pattern
                if self._matches_pattern(device, pattern):
                    classification = json.loads(rule['classification'])
                    confidence = rule['confidence']
                    reasoning = f"Matched rule: {rule['rule_name']}"
                    
                    return classification, confidence, reasoning
        
        finally:
            conn.close()
        
        return None
    
    def _matches_pattern(self, device: Dict, pattern: Dict) -> bool:
        """Check if device matches a pattern"""
        # Vendor match
        if 'vendor_contains' in pattern:
            vendor = (device.get('vendor') or '').lower()
            if pattern['vendor_contains'].lower() not in vendor:
                return False
        
        # Hostname pattern
        if 'hostname_pattern' in pattern:
            hostname = device.get('hostname', '')
            if not re.search(pattern['hostname_pattern'], hostname, re.IGNORECASE):
                return False
        
        # IP pattern
        if 'ip_pattern' in pattern:
            ip = device.get('ip', '')
            if not re.match(pattern['ip_pattern'], ip):
                return False
        
        return True
    
    def _heuristic_classify(self, device: Dict) -> Optional[Tuple[Dict, float, str]]:
        """
        Classify using heuristics - FALLBACK when signatures don't match
        Uses device_signatures.json vendors as source of truth
        """
        vendor = (device.get('vendor') or '').lower()
        hostname = (device.get('hostname') or '').lower()
        ip = device.get('ip', '')

        # Docker container detection (by IP)
        if ip and self._is_docker_ip(ip):
            return {'type': 'virtual', 'purpose': 'container'}, 0.95, "Docker IP range detected"

        # Virtual/Container detection (by vendor/hostname)
        if self._is_virtual(vendor, hostname):
            return {'type': 'virtual'}, 0.8, "Virtual machine detected"

        # Network device detection (home routers, switches, APs)
        if self._is_network(vendor, hostname, ip):
            return {'type': 'network', 'ownership': 'personal'}, 0.7, "Network device detected"

        # Public infrastructure detection (Flock cameras, traffic lights, etc.)
        if self._is_infrastructure(vendor, hostname):
            return {'type': 'infrastructure', 'ownership': 'public'}, 0.7, "Public infrastructure detected"

        # Mobile detection
        if self._is_mobile(vendor, hostname):
            return {'type': 'mobile'}, 0.7, "Mobile device detected"

        # Computer detection
        if self._is_computer(vendor, hostname):
            return {'type': 'computer'}, 0.7, "Computer detected"

        # IoT detection - USE device_signatures.json vendors
        if self._is_iot(vendor, hostname):
            return {'type': 'iot'}, 0.7, "IoT device detected"

        # Gaming detection
        if self._is_gaming(vendor, hostname):
            return {'type': 'gaming'}, 0.7, "Gaming device detected"

        return None
    
    def _is_virtual(self, vendor: str, hostname: str) -> bool:
        """Detect virtual machines and containers"""
        virtual_keywords = ['docker', 'vm', 'virtual', 'qemu', 'vmware', 'virtualbox', 'kvm']
        return any(kw in vendor or kw in hostname for kw in virtual_keywords)
    
    def _is_network(self, vendor: str, hostname: str, ip: str) -> bool:
        """Detect network devices (YOUR home routers, switches, APs) - NOT public infrastructure"""
        network_vendors = ['cisco', 'netgear', 'tp-link', 'ubiquiti', 'mikrotik', 'humax', 'arris', 'linksys', 'asus']
        network_keywords = ['router', 'gateway', 'switch', 'ap', 'access-point']
        gateway_ips = ['.1', '.254']

        if any(v in vendor for v in network_vendors):
            return True
        if any(kw in hostname for kw in network_keywords):
            return True
        if any(ip.endswith(gw) for gw in gateway_ips):
            return True

        return False

    def _is_infrastructure(self, vendor: str, hostname: str) -> bool:
        """Detect PUBLIC infrastructure (Flock cameras, traffic lights, public WiFi) - NOT home routers!"""
        infrastructure_vendors = ['flock', 'axis', 'hikvision', 'dahua', 'pelco', 'bosch']
        infrastructure_keywords = ['flock', 'traffic', 'public-wifi', 'city-cam', 'street-light']

        if any(v in vendor for v in infrastructure_vendors):
            return True
        if any(kw in hostname for kw in infrastructure_keywords):
            return True

        return False
    
    def _is_mobile(self, vendor: str, hostname: str) -> bool:
        """Detect phones and tablets"""
        mobile_vendors = ['apple', 'samsung', 'google', 'oneplus', 'xiaomi', 'huawei']
        mobile_keywords = ['iphone', 'ipad', 'android', 'phone', 'tablet', 'mobile']
        
        if any(v in vendor for v in mobile_vendors) and any(kw in hostname for kw in mobile_keywords):
            return True
        
        return False
    
    def _is_computer(self, vendor: str, hostname: str) -> bool:
        """Detect laptops and desktops"""
        computer_keywords = ['macbook', 'imac', 'mac-mini', 'laptop', 'desktop', 'pc', 'workstation']

    def _get_all_candidates(self, mac: str, vendor: str = None, hostname: str = None,
                           ip: str = None, open_ports: List[int] = None) -> List[Dict]:
        """
        Get ALL possible device type candidates with confidence scores
        USES ALL RESOURCES: device_signatures.json, OUI database, port services, DHCP fingerprints
        """
        candidates = []

        # If no vendor provided, look it up from OUI database
        if not vendor and mac:
            vendor = self._lookup_vendor_from_oui(mac)

        vendor_lower = vendor.lower() if vendor else ''
        hostname_lower = hostname.lower() if hostname else ''

        # Get DHCP fingerprint data (if available)
        dhcp_data = self._get_dhcp_fingerprint(mac) if mac else None

        # 1. Check Docker containers by IP (172.17-19.x.x)
        if ip and self._is_docker_ip(ip):
            candidates.append({
                'type': 'virtual',
                'confidence': 0.95,
                'signals': ['docker_ip_range']
            })
            return candidates  # Docker is definitive

        # 2. Match against device_signatures.json (15 device types)
        for signature in self.device_signatures.get('signatures', []):
            confidence = 0.0
            signals = []
            device_type = signature['type']
            indicators = signature.get('indicators', {})

            # Vendor match (weight: 0.4)
            if vendor:
                sig_vendors = indicators.get('vendor', [])
                for sig_vendor in sig_vendors:
                    if sig_vendor.lower() in vendor_lower:
                        confidence += 0.4
                        signals.append('vendor')
                        break

            # Hostname pattern match (weight: 0.3)
            if hostname and hostname != 'unknown':
                hostname_patterns = indicators.get('hostname_patterns', [])
                for pattern in hostname_patterns:
                    if re.search(pattern.lower(), hostname_lower):
                        confidence += 0.3
                        signals.append('hostname')
                        break

            # Port match (weight: 0.2)
            if open_ports:
                sig_ports = indicators.get('ports', [])
                matching_ports = set(open_ports) & set(sig_ports)
                if matching_ports:
                    confidence += 0.2
                    signals.append('ports')

            # DHCP fingerprint match (weight: 0.5 - HIGH CONFIDENCE!)
            if dhcp_data:
                dhcp_os = dhcp_data.get('os_description', '').lower()
                dhcp_confidence = dhcp_data.get('confidence', 0.0)

                # Map DHCP OS to device types
                dhcp_type_match = False

                if device_type == 'mobile':
                    if any(keyword in dhcp_os for keyword in ['ios', 'iphone', 'ipad', 'android']):
                        confidence += 0.5 * dhcp_confidence
                        signals.append('dhcp_os')
                        dhcp_type_match = True

                elif device_type == 'computer':
                    if any(keyword in dhcp_os for keyword in ['windows', 'mac os', 'linux', 'ubuntu']):
                        confidence += 0.5 * dhcp_confidence
                        signals.append('dhcp_os')
                        dhcp_type_match = True

                elif device_type == 'iot':
                    if any(keyword in dhcp_os for keyword in ['embedded', 'iot', 'esp', 'arduino']):
                        confidence += 0.5 * dhcp_confidence
                        signals.append('dhcp_os')
                        dhcp_type_match = True

            # Service match (weight: 0.1)
            # TODO: Implement service detection

            # Only include if we have evidence
            if signals:
                candidates.append({
                    'type': device_type,
                    'confidence': min(confidence, 1.0),
                    'signals': signals,
                    'dhcp_os': dhcp_data.get('os_description') if dhcp_data else None
                })

        # 3. Check IoT ports (if no strong match yet)
        if open_ports and not any(c['confidence'] > 0.7 for c in candidates):
            iot_confidence = self._check_iot_ports(open_ports)
            if iot_confidence > 0:
                candidates.append({
                    'type': 'iot',
                    'confidence': iot_confidence,
                    'signals': ['iot_ports']
                })

        # 4. Gateway IP detection (network devices)
        if ip and (ip.endswith('.1') or ip.endswith('.254')):
            # Check if already classified as network
            has_network = any(c['type'] == 'network' for c in candidates)
            if not has_network:
                candidates.append({
                    'type': 'network',
                    'confidence': 0.7,
                    'signals': ['gateway_ip']
                })
            else:
                # Boost existing network classification
                for c in candidates:
                    if c['type'] == 'network':
                        c['confidence'] = min(c['confidence'] + 0.2, 1.0)
                        c['signals'].append('gateway_ip')

        return candidates

    def _is_docker_ip(self, ip: str) -> bool:
        """Check if IP is in Docker's default ranges"""
        if not ip:
            return False
        # Docker uses 172.17-19.x.x by default
        return ip.startswith('172.17.') or ip.startswith('172.18.') or ip.startswith('172.19.')

    def _match_user_agent(self, user_agent: str) -> Optional[Tuple[str, float]]:
        """
        Match HTTP user agent to device type
        Returns (device_type, confidence) or None
        """
        if not user_agent:
            return None

        ua_lower = user_agent.lower()

        # Check mobile patterns
        mobile_patterns = self.user_agents.get('mobile', {})

        # iOS detection
        ios_patterns = mobile_patterns.get('ios', [])
        for pattern in ios_patterns:
            if pattern.lower() in ua_lower:
                return ('mobile', 0.9)

        # Android detection
        android_patterns = mobile_patterns.get('android', [])
        for pattern in android_patterns:
            if pattern.lower() in ua_lower:
                return ('mobile', 0.9)

        # Check desktop patterns
        desktop_patterns = self.user_agents.get('desktop', {})

        for os_type, pattern in desktop_patterns.items():
            if pattern.lower() in ua_lower:
                return ('laptop', 0.8)

        # Check IoT patterns
        iot_patterns = self.user_agents.get('iot', {})

        for device_type, pattern in iot_patterns.items():
            if pattern.lower() in ua_lower:
                return ('iot', 0.85)

        return None

    def _check_iot_ports(self, open_ports: List[int]) -> float:
        """Check if device has IoT-specific ports open"""
        iot_ports = self.port_services.get('iot_ports', {})
        if not iot_ports:
            return 0.0

        iot_port_numbers = [int(p) for p in iot_ports.keys()]
        matching = set(open_ports) & set(iot_port_numbers)

        if not matching:
            return 0.0

        # More IoT ports = higher confidence
        confidence = min(0.3 + (len(matching) * 0.15), 0.8)
        return confidence
        return any(kw in hostname for kw in computer_keywords)
    
    def _is_iot(self, vendor: str, hostname: str) -> bool:
        """
        Detect IoT devices using device_signatures.json
        Extracts ALL IoT vendors from signatures instead of hardcoding
        """
        # Get IoT vendors from device_signatures.json
        iot_vendors = []
        iot_keywords = []

        for sig in self.device_signatures.get('signatures', []):
            if sig['type'] == 'iot':
                indicators = sig.get('indicators', {})
                iot_vendors.extend(indicators.get('vendor', []))
                iot_keywords.extend(indicators.get('hostname_patterns', []))

        # Convert to lowercase for matching
        iot_vendors = [v.lower() for v in iot_vendors]

        # Check vendor
        if any(v in vendor for v in iot_vendors):
            return True

        # Check hostname patterns
        if any(re.search(kw.lower(), hostname) for kw in iot_keywords):
            return True

        return False

    def _is_gaming(self, vendor: str, hostname: str) -> bool:
        """
        Detect gaming consoles using device_signatures.json
        Extracts gaming vendors from signatures instead of hardcoding
        """
        # Get gaming vendors from device_signatures.json
        gaming_vendors = []
        gaming_keywords = []

        for sig in self.device_signatures.get('signatures', []):
            if sig['type'] == 'gaming':
                indicators = sig.get('indicators', {})
                gaming_vendors.extend(indicators.get('vendor', []))
                gaming_keywords.extend(indicators.get('hostname_patterns', []))

        # Convert to lowercase for matching
        gaming_vendors = [v.lower() for v in gaming_vendors]

        # Check vendor
        if any(v in vendor for v in gaming_vendors):
            return True

        # Check hostname patterns
        if any(re.search(kw.lower(), hostname) for kw in gaming_keywords):
            return True

        return False

    def classify_with_confidence_engine(self, mac: str, vendor: str = None, hostname: str = None,
                                       ip: str = None, open_ports: List[int] = None) -> Dict:
        """
        Use confidence engine for unified classification
        Returns: {'type': 'mobile', 'confidence': 0.85, 'reasoning': '...', 'breakdown': {...}}
        """
        if not CONFIDENCE_ENGINE:
            # Fallback to old method
            return self.classify(mac, vendor, hostname, ip, open_ports)

        try:
            # Gather all signals
            signals = {}

            # Get device data from registry
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Get relationship and sightings
            cursor.execute("""
                SELECT d.classification, d.ownership, d.relationship,
                       COUNT(s.id) as sightings,
                       julianday('now') - julianday(MIN(s.timestamp)) as days_known
                FROM devices d
                LEFT JOIN sightings s ON d.device_id = s.device_id
                WHERE d.mac = ?
                GROUP BY d.device_id
            """, (mac.upper(),))

            device_data = cursor.fetchone()
            conn.close()

            if device_data:
                current_classification, ownership, relationship, sightings, days_known = device_data

                # Check if user has manually classified this device
                if current_classification and current_classification != 'unknown':
                    signals['user_classified'] = True
                    signals['user_type'] = current_classification

                # Add relationship (personal/friend/allowlist/enemy/unknown)
                if relationship:
                    signals['relationship'] = relationship

                # Add temporal stability data
                if sightings and days_known:
                    signals['sightings'] = sightings
                    signals['days_known'] = max(days_known, 1)  # Avoid division by zero

            # Get DHCP fingerprint
            dhcp_data = self._get_dhcp_fingerprint(mac)
            if dhcp_data:
                signals['dhcp_os'] = dhcp_data.get('os_description', '')
                signals['dhcp_confidence'] = dhcp_data.get('confidence', 0.0)
                signals['dhcp_exact'] = dhcp_data.get('confidence', 0.0) > 0.9
                signals['dhcp_partial'] = 0.7 < dhcp_data.get('confidence', 0.0) <= 0.9

            # Add other signals
            signals['vendor'] = vendor
            signals['hostname'] = hostname
            signals['open_ports'] = open_ports or []

            # Check if vendor matches DHCP OS
            if vendor and dhcp_data:
                dhcp_os = dhcp_data.get('os_description', '').lower()
                vendor_lower = vendor.lower()
                if ('apple' in vendor_lower and any(k in dhcp_os for k in ['ios', 'mac'])) or \
                   ('microsoft' in vendor_lower and 'windows' in dhcp_os):
                    signals['mac_vendor_match'] = True

            # Use confidence engine
            engine = ConfidenceEngine()
            result = engine.get_classification_recommendation(signals)

            # Store in device_history
            if mac:
                self._store_classification_history(mac, result, signals)

            return result

        except Exception as e:
            logging.error(f"Confidence engine classification failed: {e}")
            # Fallback to old method
            return self.classify(mac, vendor, hostname, ip, open_ports)

    def _store_classification_history(self, mac: str, result: Dict, signals: Dict):
        """Store classification attempt in device_history"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Get device_id
            cursor.execute("SELECT device_id FROM devices WHERE mac = ?", (mac.upper(),))
            row = cursor.fetchone()

            if row:
                device_id = row[0]

                # Store in device_history
                cursor.execute("""
                    INSERT INTO device_history
                    (device_id, mac, device_type, confidence, dhcp_os, dhcp_confidence,
                     vendor, hostname, open_ports, evidence_signals, recorded_at, last_confirmed)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    device_id,
                    mac.upper(),
                    result.get('type'),
                    result.get('confidence'),
                    signals.get('dhcp_os'),
                    signals.get('dhcp_confidence'),
                    signals.get('vendor'),
                    signals.get('hostname'),
                    json.dumps(signals.get('open_ports', [])),
                    json.dumps(result.get('breakdown', {}).get('evidence', [])),
                    datetime.now().isoformat(),
                    datetime.now().isoformat()
                ))

                conn.commit()

            conn.close()

        except Exception as e:
            logging.error(f"Failed to store classification history: {e}")

