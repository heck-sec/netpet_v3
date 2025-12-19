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
            conn = sqlite3.connect('/opt/netpet/db/grimoire.db', timeout=30.0)
            conn.execute('PRAGMA journal_mode=WAL')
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
            conn = sqlite3.connect('/opt/netpet/db/grimoire.db', timeout=30.0)
            conn.execute('PRAGMA journal_mode=WAL')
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
        conn = sqlite3.connect('/opt/netpet/db/grimoire.db', timeout=30.0)
        conn.execute('PRAGMA journal_mode=WAL')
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
        """Classify using heuristics - FALLBACK when signatures don't match"""
        vendor = (device.get('vendor') or '').lower()
        hostname = (device.get('hostname') or '').lower()
        ip = device.get('ip', '')

        # Docker/container detection
        # DO NOT trust IP range alone for high confidence.
        # Require virtual hints in vendor/hostname as well.
        if ip and self._is_docker_ip(ip) and self._is_virtual(vendor, hostname):
            return {'type': 'virtual', 'purpose': 'container'}, 0.8, "Docker IP range + virtual hostname/vendor"

        # Virtual/Container detection (by vendor/hostname only)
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

        if any(kw in hostname for kw in computer_keywords):
            return True

        return False

    def _get_all_candidates(self, mac: str, vendor: str = None, hostname: str = None,
                           ip: str = None, open_ports: List[int] = None) -> List[Dict]:
        """Get ALL possible device type candidates with confidence scores.
        Uses all resources: device_signatures.json, OUI database, port services, DHCP fingerprints.
        """
        candidates = []

        # If no vendor provided, look it up from OUI database
        if not vendor and mac:
            vendor = self._lookup_vendor_from_oui(mac)

        vendor_lower = vendor.lower() if vendor else ''
        hostname_lower = hostname.lower() if hostname else ''

        # Get DHCP fingerprint data (if available)
        dhcp_data = self._get_dhcp_fingerprint(mac) if mac else None

        # =================================================================
        # HIGH-CONFIDENCE EARLY CHECKS (can return early if very confident)
        # =================================================================

        # 1a. Test/fake MAC detection (AA:BB:CC:DD:EE:FF pattern or locally administered)
        if mac:
            mac_upper = mac.upper().replace(':', '').replace('-', '')
            # Check for common test MACs
            if mac_upper == 'AABBCCDDEEFF' or mac_upper.startswith('DEADBEEF'):
                candidates.append({
                    'type': 'test',
                    'confidence': 1.0,
                    'signals': ['test_mac_pattern']
                })
                return candidates  # No need to continue

        # 1b. Docker container detection - MAC prefix 02:42: (Docker-generated)
        if mac and mac.upper().startswith('02:42:'):
            candidates.append({
                'type': 'container',
                'confidence': 0.95,
                'signals': ['docker_mac_prefix']
            })
            return candidates  # High confidence, no need to continue

        # 1c. Docker container detection - IP in Docker bridge ranges
        if ip and self._is_docker_ip(ip):
            candidates.append({
                'type': 'container',
                'confidence': 0.9,
                'signals': ['docker_ip_range']
            })
            return candidates  # High confidence for Docker IPs

        # 1d. Gaming console detection from DHCP fingerprint
        if dhcp_data:
            dhcp_os = dhcp_data.get('os_description', '').lower()
            dhcp_confidence = dhcp_data.get('confidence', 0.0)
            if any(keyword in dhcp_os for keyword in ['playstation', 'ps2', 'ps3', 'ps4', 'ps5', 'xbox', 'nintendo', 'switch']):
                candidates.append({
                    'type': 'gaming',
                    'confidence': dhcp_confidence,
                    'signals': ['dhcp_gaming'],
                    'dhcp_os': dhcp_data.get('os_description')
                })
                if dhcp_confidence >= 0.8:
                    return candidates  # High confidence gaming device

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

        # 5. Vendor-based fallback heuristics (low confidence guesses)
        # Only apply if we have NO strong candidates yet
        if not any(c['confidence'] > 0.5 for c in candidates):
            # Espressif = ESP32/ESP8266 chips used in IoT devices
            if vendor_lower and 'espressif' in vendor_lower:
                candidates.append({
                    'type': 'iot',
                    'confidence': 0.35,
                    'signals': ['vendor_heuristic']
                })

            # AzureWave = WiFi chip manufacturer (used in many device types)
            # Don't guess - too ambiguous (could be PS5, TV, IoT, etc.)

            # Raspberry Pi = usually computer or pentest device
            elif vendor_lower and 'raspberry' in vendor_lower:
                candidates.append({
                    'type': 'computer',
                    'confidence': 0.35,
                    'signals': ['vendor_heuristic']
                })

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
            # Fallback to multi-candidate classification
            candidates = self.classify_multi(mac, vendor, hostname, ip, open_ports)
            if candidates:
                best = candidates[0]
                return {
                    'type': best.get('type', 'unknown'),
                    'confidence': best.get('confidence', 0.0),
                    'ownership': best.get('ownership'),
                    'purpose': best.get('purpose'),
                    'reasoning': best.get('reasoning', '')
                }
            return {'type': 'unknown', 'confidence': 0.0, 'reasoning': 'No classification found'}

        try:
            # Gather all signals
            signals = {}

            # Get device data from registry
            conn = sqlite3.connect(self.db_path, timeout=30.0)
            conn.execute('PRAGMA journal_mode=WAL')
            cursor = conn.cursor()

            # Get relationship and sightings (NORMALIZED SCHEMA)
            cursor.execute("""
                SELECT dc.device_type, dc.ownership, dc.relationship,
                        COUNT(s.id) as sightings,
                        julianday('now') - julianday(MIN(s.seen_at)) as days_known
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN sightings s ON d.id = s.device_id
                WHERE UPPER(REPLACE(d.mac, ':', '')) = UPPER(REPLACE(?, ':', ''))
                GROUP BY d.id
            """, (mac,))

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
                vendor_lower = (vendor or '').lower()
                if vendor_lower and (('apple' in vendor_lower and any(k in dhcp_os for k in ['ios', 'mac'])) or \
                    ('microsoft' in vendor_lower and 'windows' in dhcp_os)):
                    signals['mac_vendor_match'] = True

# Use confidence engine as primary source of truth
            engine = ConfidenceEngine()
            result = engine.get_classification_recommendation(signals)

            # If the confidence engine has no strong opinion yet (unknown or very low
            # confidence), fall back to the legacy heuristic classifier pipeline
            # (DNS + signatures) to avoid leaving everything as "unknown".
            try:
                needs_fallback = (
                    not result
                    or result.get('type') == 'unknown'
                    or result.get('confidence', 0.0) < 0.2
                )
            except Exception:
                needs_fallback = True

            if needs_fallback:
                device = {
                    'mac': mac,
                    'vendor': vendor,
                    'hostname': hostname,
                    'ip': ip,
                }
                heuristic_class, heuristic_conf, heuristic_reason = self.auto_classify_device(
                    device,
                    use_external=False,
                    advanced=False,
                )
                if heuristic_class:
                    # Prefer the stronger of the two confidence scores
                    base_conf = result.get('confidence', 0.0) if isinstance(result, dict) else 0.0
                    final_conf = max(base_conf, heuristic_conf or 0.0)
                    # Preserve any breakdown the confidence engine produced, but
                    # let the heuristic decide the actual type when it has a
                    # concrete opinion.
                    breakdown = result.get('breakdown', {}) if isinstance(result, dict) else {}
                    result = {
                        'type': heuristic_class.get('type', 'unknown'),
                        'confidence': final_conf,
                        'reasoning': heuristic_reason,
                        'breakdown': breakdown,
                    }

            # Store in device_history
            if mac and isinstance(result, dict):
                self._store_classification_history(mac, result, signals)

            return result

        except Exception as e:
            logging.error(f"Confidence engine classification failed: {e}")
            # Fallback to multi-candidate classification
            candidates = self.classify_multi(mac, vendor, hostname, ip, open_ports)
            if candidates:
                best = candidates[0]
                return {
                    'type': best.get('type', 'unknown'),
                    'confidence': best.get('confidence', 0.0),
                    'ownership': best.get('ownership'),
                    'purpose': best.get('purpose'),
                    'reasoning': best.get('reasoning', '')
                }
            return {'type': 'unknown', 'confidence': 0.0, 'reasoning': 'No classification found'}

    def _store_classification_history(self, mac: str, result: Dict, signals: Dict):
        """
        TEMPORARILY DISABLED
        ---------------------
        Classification history writes are turned off to avoid SQLite
        write contention / "database is locked" storms while we stabilize
        the classifier itself.

        This function must be 100% side-effect free so it can never slow
        down or break /devices. Once things are stable we can re-introduce
        a best-effort async history writer.
        """
        return


# =============================================================================
# SINGLE SOURCE OF TRUTH: device_classifications table
# ALL classification queries MUST use these functions
# =============================================================================

def get_classification(device_id: int) -> Optional[Dict]:
    """Get classification for a device by ID."""
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("""
        SELECT device_type, confidence, ownership, relationship, classified_by, classified_at, notes
        FROM device_classifications WHERE device_id = ?
    """, (device_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return {"device_type": "unknown", "confidence": 0.0, "ownership": None, "relationship": "unknown"}
    return {
        "device_type": row[0] or "unknown",
        "confidence": row[1] or 0.0,
        "ownership": row[2],
        "relationship": row[3] or "unknown",
        "classified_by": row[4] or "auto",
        "classified_at": row[5],
        "notes": row[6]
    }


def get_classification_by_mac(mac: str) -> Optional[Dict]:
    """Get classification for a device by MAC address."""
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("""
        SELECT dc.device_type, dc.confidence, dc.ownership, dc.relationship,
               dc.classified_by, dc.classified_at, dc.notes
        FROM device_classifications dc
        JOIN devices d ON dc.device_id = d.id
        WHERE UPPER(d.mac) = UPPER(?)
    """, (mac,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return {"device_type": "unknown", "confidence": 0.0, "ownership": None, "relationship": "unknown"}
    return {
        "device_type": row[0] or "unknown",
        "confidence": row[1] or 0.0,
        "ownership": row[2],
        "relationship": row[3] or "unknown",
        "classified_by": row[4] or "auto",
        "classified_at": row[5],
        "notes": row[6]
    }


def is_device_unknown(device_id: int) -> bool:
    """Check if a device is truly unknown (no classification or low confidence)."""
    c = get_classification(device_id)
    return c["device_type"] in ("unknown", "", None) or c["confidence"] < 0.5


def get_unknown_device_ids() -> List[int]:
    """Get IDs of all unknown devices."""
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("""
        SELECT device_id FROM device_classifications
        WHERE (device_type IS NULL OR device_type = '' OR device_type = 'unknown')
           OR confidence < 0.5
    """)
    ids = [row[0] for row in cursor.fetchall()]
    conn.close()
    return ids


def get_known_device_ids() -> List[int]:
    """Get IDs of all known (classified) devices."""
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("""
        SELECT device_id FROM device_classifications
        WHERE device_type IS NOT NULL AND device_type != '' AND device_type != 'unknown'
          AND confidence >= 0.5
    """)
    ids = [row[0] for row in cursor.fetchall()]
    conn.close()
    return ids


def get_devices_by_type(device_type: str) -> List[int]:
    """Get device IDs by classification type."""
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("SELECT device_id FROM device_classifications WHERE device_type = ?", (device_type,))
    ids = [row[0] for row in cursor.fetchall()]
    conn.close()
    return ids


def count_by_type() -> Dict[str, int]:
    """Get count of devices by type."""
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("SELECT device_type, COUNT(*) FROM device_classifications GROUP BY device_type")
    result = {row[0] or "unknown": row[1] for row in cursor.fetchall()}
    conn.close()
    return result


def set_classification(device_id: int, device_type: str, confidence: float = 0.85,
                       ownership: str = None, relationship: str = None,
                       classified_by: str = "user") -> bool:
    """Set/update classification for a device.

    CRITICAL: This function NEVER writes 'unknown' as a device_type.
    Only 'user' and 'user_classify' sources can lock classifications.
    'manual' is NOT a valid source - it should never be used by code.
    """
    # CRITICAL: NEVER write 'unknown' - only write real classifications
    if not device_type or device_type.lower() == 'unknown':
        return False  # Refuse to write 'unknown'

    # CRITICAL: 'manual' is NOT a valid source - only 'user' and 'user_classify' can lock
    # Remove 'manual' from the list - it was causing bugs
    is_human_source = classified_by in ('user', 'user_classify')

    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()

    if is_human_source:
        # User classification - always update and lock
        cursor.execute("""
            INSERT INTO device_classifications (device_id, device_type, confidence, ownership, relationship, classified_by, classified_at, is_locked)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, 1)
            ON CONFLICT(device_id) DO UPDATE SET
                device_type = excluded.device_type,
                confidence = excluded.confidence,
                ownership = COALESCE(excluded.ownership, ownership),
                relationship = COALESCE(excluded.relationship, relationship),
                classified_by = excluded.classified_by,
                classified_at = CURRENT_TIMESTAMP,
                is_locked = 1
        """, (device_id, device_type, confidence, ownership, relationship, classified_by))
    else:
        # Auto classification - skip if locked
        cursor.execute("""
            INSERT INTO device_classifications (device_id, device_type, confidence, ownership, relationship, classified_by, classified_at, is_locked)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, 0)
            ON CONFLICT(device_id) DO UPDATE SET
                device_type = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.device_type ELSE excluded.device_type END,
                confidence = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.confidence ELSE excluded.confidence END,
                ownership = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.ownership ELSE COALESCE(excluded.ownership, ownership) END,
                relationship = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.relationship ELSE COALESCE(excluded.relationship, relationship) END,
                classified_by = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_by ELSE excluded.classified_by END,
                classified_at = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_at ELSE CURRENT_TIMESTAMP END
        """, (device_id, device_type, confidence, ownership, relationship, classified_by))

    conn.commit()
    conn.close()
    return True

