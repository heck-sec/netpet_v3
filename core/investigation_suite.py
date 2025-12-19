#!/usr/bin/env python3
"""
NetPet Investigation Suite
Distributed, AI-powered, multi-protocol penetration testing framework
The real-life Watch Dogs ctOS
"""

import sqlite3
import json
import subprocess
import requests
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from pathlib import Path
import os
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/opt/netpet/logs/investigation.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('netpet.investigation')

# Import existing handlers
try:
    from core.protocol_handlers.wifi_handler import WiFiHandler
    from core.protocol_handlers.ble_handler import BLEHandler
    from core.capture_manager import CaptureManager
    from core.scanner_manager import ScannerManager
    HANDLERS_AVAILABLE = True
except ImportError:
    HANDLERS_AVAILABLE = False

# Import OUI lookup
try:
    import sys
    sys.path.insert(0, '/opt/netpet')
    from data.oui.oui_lookup import OUILookup
    OUI_LOOKUP = OUILookup()
    lookup_vendor = lambda mac: OUI_LOOKUP.lookup(mac)
    OUI_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  OUI lookup not available: {e}")
    OUI_AVAILABLE = False
    lookup_vendor = lambda mac: None

# Import new investigation modules
try:
    from core.web_investigator import WebInvestigator
    from core.osint_investigator import OSINTInvestigator
    EXTENDED_MODULES = True
except ImportError as e:
    print(f"⚠️  Extended investigation modules not available: {e}")
    EXTENDED_MODULES = False

# Import classification modules
try:
    from core.device_classifier import DeviceClassifier
    from core.pattern_engine import PatternEngine
    CLASSIFICATION_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Classification modules not available: {e}")
    CLASSIFICATION_AVAILABLE = False

# Import GPS module
try:
    from core.gps_module import get_location_context, has_gps
    GPS_AVAILABLE = True
except ImportError:
    GPS_AVAILABLE = False
    has_gps = lambda: False
    get_location_context = lambda: None


class InvestigationSuite:
    """Orchestrates distributed pen testing attacks"""

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.captures_dir = Path("/opt/netpet/captures")
        self.captures_dir.mkdir(exist_ok=True)

        # Initialize handlers
        if HANDLERS_AVAILABLE:
            self.wifi = WiFiHandler(db_path)
            self.ble = BLEHandler(db_path)
            self.capture_mgr = CaptureManager(db_path)
            self.scanner_mgr = ScannerManager(db_path)

        # Initialize extended modules
        if EXTENDED_MODULES:
            self.web_investigator = WebInvestigator()
            self.osint_investigator = OSINTInvestigator()

        # Initialize classification modules
        if CLASSIFICATION_AVAILABLE:
            self.device_classifier = DeviceClassifier(db_path)
            self.pattern_engine = PatternEngine(db_path)

        # Load data files for classification
        self._load_data_files()
    
    def _load_data_files(self):
        """Load classification data files"""
        self.ble_services = {}
        self.port_services = {}
        self.device_signatures = {}

        try:
            # Use absolute path for deployed environment
            data_dir = Path("/opt/netpet/data")

            # Load BLE services
            ble_file = data_dir / "signatures" / "ble_services.json"
            if ble_file.exists():
                with open(ble_file) as f:
                    self.ble_services = json.load(f)

            # Load port services
            port_file = data_dir / "signatures" / "port_services.json"
            if port_file.exists():
                with open(port_file) as f:
                    self.port_services = json.load(f)

            # Load device signatures
            sig_file = data_dir / "signatures" / "device_signatures.json"
            if sig_file.exists():
                with open(sig_file) as f:
                    self.device_signatures = json.load(f)

        except Exception as e:
            print(f"Warning: Could not load data files: {e}")

    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _is_private_ip(self, ip: str) -> bool:
        """Check if IP is private/local"""
        import ipaddress
        try:
            ip_obj = ipaddress.ip_address(ip)
            return ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local
        except:
            return True  # If invalid, treat as private
    
    def resolve_target(self, identifier: str) -> Optional[Dict]:
        """
        Resolve UID or MAC to device info
        
        Args:
            identifier: UID (e.g., 'e10d') or MAC (e.g., 'aa:bb:cc:dd:ee:ff')
        
        Returns:
            Device dict or None
        """
        conn = self.get_connection()

        # Check if it's a UID (4 chars, alphanumeric) - use v_devices_full view (NORMALIZED SCHEMA)
        if len(identifier) == 4 and identifier.isalnum():
            cursor = conn.execute("""
                SELECT * FROM v_devices_full WHERE UPPER(uid) = UPPER(?)
            """, (identifier,))
        else:
            # Assume it's a MAC address
            cursor = conn.execute("""
                SELECT * FROM v_devices_full WHERE UPPER(mac) = UPPER(?)
            """, (identifier,))

        device = cursor.fetchone()
        conn.close()

        return dict(device) if device else None
    
    def parse_flags(self, flags: str) -> Dict[str, bool]:
        """
        Parse investigation flags

        Flags:
            -d: Deauth attack
            -w: WiFi pcap
            -b: BLE pcap
            -r: RF analysis (Flipper)
            -p: Port scan
            -v: Vulnerability scan
            -x: External fingerprinting (OS detection, services)
            -a: Save all captures

        Returns:
            Dict of enabled flags
        """
        return {
            'deauth': 'd' in flags,
            'wifi_pcap': 'w' in flags,
            'ble_pcap': 'b' in flags,
            'rf_analysis': 'r' in flags,
            'port_scan': 'p' in flags,
            'vuln_scan': 'v' in flags,
            'external_fingerprint': 'x' in flags,
            'save_all': 'a' in flags
        }
    
    def investigate(self, identifier: str, flags: str = "", duration: int = 60, advanced: bool = False) -> Dict:
        """
        Main investigation orchestrator

        Args:
            identifier: UID or MAC address
            flags: Investigation flags (e.g., "-dwb")
            duration: Capture duration in seconds
            advanced: Enable advanced mode (longer timeouts, more thorough scans)

        Returns:
            Investigation results dict
        """
        # Resolve target
        device = self.resolve_target(identifier)
        if not device:
            return {
                'success': False,
                'error': f'Device not found: {identifier}'
            }

        # Parse flags
        options = self.parse_flags(flags)

        # Add advanced mode and scan parameters
        options['advanced'] = advanced
        if advanced:
            options['scan_params'] = {
                'timing': 'T5',           # Insane timing
                'timeout': 180,           # 3 minutes
                'top_ports': 1000,        # Top 1000 ports
                'auto_fallback': True,    # Enable auto-fallback in advanced mode
                'description': 'Advanced (T5, 180s timeout, 1000 ports, auto-fallback)'
            }
        else:
            options['scan_params'] = {
                'timing': 'T4',           # Aggressive timing
                'timeout': 90,            # 90 seconds
                'top_ports': 100,         # Top 100 ports
                'auto_fallback': False,   # No auto-fallback in basic mode
                'description': 'Standard (T4, 90s timeout, 100 ports)'
            }
        
        # Create investigation record
        investigation_id = self._create_investigation(device, options)

        # Enhanced vendor lookup - use vendor_resolver for multi-signal (DHCP hostname + OUI)
        # NEVER return "Unknown" variants - return None and let display handle it
        BAD_VENDORS = ['Unknown', 'Unknown locally administered', '(Unknown: locally administered)',
                       'None', '', 'null', 'unknown']
        vendor = device.get('vendor')

        # Check if current vendor is bad
        if vendor in BAD_VENDORS:
            vendor = None

        # Try vendor_resolver first (uses DHCP hostname + OUI)
        if not vendor:
            try:
                sys.path.insert(0, '/opt/netpet')
                from core.vendor_resolver import resolve_vendor
                resolved_vendor, source = resolve_vendor(device['mac'])
                if resolved_vendor:
                    vendor = resolved_vendor
            except ImportError:
                # Fall back to OUI only
                if OUI_AVAILABLE:
                    oui_vendor = lookup_vendor(device['mac'])
                    if oui_vendor:
                        vendor = oui_vendor

        # Default to "—" for display if still unknown
        if not vendor:
            vendor = "—"

        results = {
            'success': True,
            'investigation_id': investigation_id,
            'device': {
                'uid': device.get('uid', '????'),
                'mac': device.get('mac', 'unknown'),
                'vendor': vendor,  # Use OUI lookup if available
                'hostname': device.get('hostname', 'unknown'),
                'ip': device.get('ip', 'unknown')
            },
            'recon': {},
            'captures': {},
            'analysis': {}
        }

        # Add location context if GPS available (only if we have data)
        if GPS_AVAILABLE:
            location = get_location_context()
            if location:
                results['location'] = location

        # Execute reconnaissance (always)
        results['recon'] = self._execute_recon(device, options)

        # Auto-update device record with enhanced data
        self._update_device_from_recon(device, results['recon'])

        # Execute captures if requested
        if options['wifi_pcap'] or options['ble_pcap']:
            results['captures'] = self._execute_captures(device, options, duration)

        # Execute port/vuln scans if requested
        if options['port_scan'] or options['vuln_scan']:
            scan_params = options.get('scan_params', {})
            results['analysis']['network'] = self._execute_network_scan(device, options, scan_params)

        # Execute external fingerprinting if requested
        if options.get('external_fingerprint') and device.get('ip') and device['ip'] != 'unknown':
            results['analysis']['external_fingerprint'] = self._execute_external_fingerprint(device, options)

        # OSINT lookup (if IP available and advanced mode)
        if EXTENDED_MODULES and options.get('advanced') and device.get('ip') and device['ip'] != 'unknown':
            # Only do OSINT for non-private IPs
            ip = device['ip']
            if not self._is_private_ip(ip):
                results['analysis']['osint'] = self.osint_investigator.investigate_ip(ip)

        # Auto-classify device (if classification available)
        if CLASSIFICATION_AVAILABLE:
            # Use classify_with_confidence_engine which queries DHCP fingerprints from DB
            result = self.device_classifier.classify_with_confidence_engine(
                mac=device['mac'],
                vendor=device.get('vendor'),
                hostname=device.get('hostname'),
                ip=device.get('ip'),
                open_ports=results.get('analysis', {}).get('network', {}).get('ports', {}).get('open_ports')
            )

            device_type = result.get('type', 'unknown')
            confidence = result.get('confidence', 0.0)

            if device_type != 'unknown' and confidence > 0.3:
                # Store classification in results
                results['classification'] = {
                    'device_type': device_type,
                    'ownership': result.get('ownership'),
                    'purpose': result.get('purpose'),
                    'confidence': confidence,
                    'reasoning': result.get('reasoning', '')
                }

                # Update device in database
                classification_dict = {
                    'type': device_type,
                    'ownership': result.get('ownership'),
                    'purpose': result.get('purpose')
                }
                self._update_device_classification(device['mac'], classification_dict, confidence)

        # Add behavioral patterns (for n8n/AI analysis)
        try:
            from core.behavior_analyzer import get_behavior_for_investigation
            behavior = get_behavior_for_investigation(device['id'])
            if behavior:
                results['behavior'] = behavior
        except ImportError:
            pass  # behavior_analyzer not available

        # Update investigation status
        self._update_investigation(investigation_id, 'complete', results)

        return results

    def _create_investigation(self, device: Dict, options: Dict) -> int:
        """Create investigation record in database"""
        conn = self.get_connection()

        investigation_type = 'passive'
        if options['deauth'] or options['wifi_pcap'] or options['ble_pcap']:
            investigation_type = 'active'

        cursor = conn.execute("""
            INSERT INTO investigations
            (device_id, mac, investigation_type, status, priority, created_at)
            VALUES (?, ?, ?, 'in_progress', 50, datetime('now'))
        """, (device['id'], device['mac'], investigation_type))

        investigation_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return investigation_id

    def _update_investigation(self, investigation_id: int, status: str, results: Dict):
        """Update investigation with results"""
        conn = self.get_connection()

        findings = json.dumps(results, indent=2)

        conn.execute("""
            UPDATE investigations
            SET status = ?,
                findings = ?,
                completed_at = datetime('now')
            WHERE id = ?
        """, (status, findings, investigation_id))

        conn.commit()
        conn.close()

    def _execute_recon(self, device: Dict, options: Dict) -> Dict:
        """Execute comprehensive reconnaissance"""
        recon = {
            'wifi': None,
            'ble': None,
            'device_intel': {},
            'network': {},
            'history': {},
            'timestamp': datetime.now().isoformat()
        }

        # Device intelligence
        try:
            recon['device_intel'] = self._device_intelligence(device)
        except Exception as e:
            print(f"Error in device_intelligence: {e}")
            recon['device_intel'] = {'error': str(e)}

        # Network fingerprint
        try:
            recon['network'] = self._network_fingerprint(device)
        except Exception as e:
            print(f"Error in network_fingerprint: {e}")
            recon['network'] = {'error': str(e)}

        # Historical context
        try:
            recon['history'] = self._historical_context(device)
        except Exception as e:
            print(f"Error in historical_context: {e}")
            recon['history'] = {'error': str(e)}

        if not HANDLERS_AVAILABLE:
            return recon

        # WiFi scan - FAST: Only basic scan for target device
        try:
            # Get IP from basic arp-scan (fast, targeted)
            basic_wifi = self.wifi.scan(target_mac=device['mac'])
            if basic_wifi:
                recon['wifi'] = basic_wifi[0]

            # TODO: Add detailed WiFi scan only if needed (future enhancement)
            # For now, basic scan is fast and reliable

        except Exception as e:
            print(f"Error in WiFi scan: {e}")
            recon['wifi'] = {'error': str(e)}

        # BLE scan - SKIP for now (Le Potato has no BLE, Pi Zero is slow)
        # Only run if explicitly requested via flags
        try:
            if options.get('ble_pcap') and self.ble.check_available():
                # Only scan if BLE capture was requested
                ble_results = self.ble.scan(duration=5, target_mac=device['mac'])
                if ble_results:
                    recon['ble'] = ble_results[0]

        except Exception as e:
            print(f"Error in BLE scan: {e}")
            recon['ble'] = {'error': str(e)}

        return recon

    def _classify_device(self, device: Dict, recon: Dict) -> Optional[str]:
        """
        Classify device type based on reconnaissance data

        Returns:
            Device type string or None
        """
        # Get all available indicators
        vendor = device.get('vendor', '').lower()
        hostname = device.get('hostname', '').lower()

        # BLE services
        ble_services = []
        ble = recon.get('ble')
        if ble and 'error' not in ble and ble.get('services'):
            ble_services = [s.upper()[:4] for s in ble['services']]  # First 4 chars

        # Open ports (if available from previous scans)
        open_ports = []
        network = recon.get('analysis', {}).get('network', {})
        if network.get('ports'):
            open_ports = network['ports'].get('open_ports', [])

        # Match against signatures
        if self.device_signatures.get('signatures'):
            for sig in self.device_signatures['signatures']:
                score = 0
                indicators = sig.get('indicators', {})

                # Check vendor
                if vendor and indicators.get('vendor'):
                    if any(v.lower() in vendor for v in indicators['vendor']):
                        score += 3

                # Check hostname patterns
                if hostname and indicators.get('hostname_patterns'):
                    if any(p.lower() in hostname for p in indicators['hostname_patterns']):
                        score += 3

                # Check BLE services
                if ble_services and indicators.get('ble_services'):
                    matching = set(ble_services) & set(indicators['ble_services'])
                    score += len(matching) * 2

                # Check ports
                if open_ports and indicators.get('ports'):
                    matching = set(open_ports) & set(indicators['ports'])
                    score += len(matching)

                # If score is high enough, classify
                if score >= 3:
                    device_type = sig.get('type', 'unknown')
                    device_os = sig.get('os', '')
                    return f"{device_type}_{device_os}" if device_os else device_type

        return None

    def _update_device_from_recon(self, device: Dict, recon: Dict):
        """
        Update device record with enhanced data from reconnaissance (NORMALIZED SCHEMA)

        Updates:
        - devices: signal_strength
        - device_details: hostname, notes
        - device_classifications: device_type
        """
        conn = self.get_connection()

        try:
            # Get device_id from MAC
            cursor = conn.execute("SELECT id FROM devices WHERE UPPER(mac) = UPPER(?)", (device['mac'],))
            row = cursor.fetchone()
            if not row:
                return
            device_id = row[0]

            # Collect updates for each table
            device_updates = []
            device_params = []
            metadata_updates = {}
            classification_update = None

            # Extract WiFi data
            wifi = recon.get('wifi')
            if wifi and 'error' not in wifi:
                if wifi.get('signal_strength'):
                    device_updates.append("signal_strength = ?")
                    device_params.append(wifi['signal_strength'])
                if wifi.get('ssid') and not device.get('hostname'):
                    metadata_updates['hostname'] = wifi['ssid']

            # Extract BLE data
            ble = recon.get('ble')
            if ble and 'error' not in ble:
                if ble.get('rssi') and not wifi:
                    device_updates.append("signal_strength = ?")
                    device_params.append(ble['rssi'])
                if ble.get('services'):
                    service_names = []
                    for svc_uuid in ble['services'][:5]:
                        svc_short = svc_uuid.upper()[:4]
                        if self.ble_services.get('standard_services', {}).get(svc_short):
                            service_names.append(self.ble_services['standard_services'][svc_short]['name'])
                        else:
                            service_names.append(svc_uuid[:8])
                    metadata_updates['notes'] = f"BLE: {', '.join(service_names)}"

            # Network hostname resolution
            network = recon.get('network')
            if network and network.get('hostname'):
                metadata_updates['hostname'] = network['hostname']

            # Auto-classify if currently unknown
            if device.get('device_type') == 'unknown' or device.get('classification') == 'unknown':
                device_type = self._classify_device(device, recon)
                if device_type:
                    classification_update = device_type

            # Execute updates
            if device_updates:
                device_updates.append("last_seen = CURRENT_TIMESTAMP")
                device_params.append(device_id)
                sql = f"UPDATE devices SET {', '.join(device_updates)} WHERE id = ?"
                conn.execute(sql, device_params)

            if metadata_updates:
                if 'hostname' in metadata_updates:
                    conn.execute("""
                        INSERT INTO device_details (device_id, hostname)
                        VALUES (?, ?)
                        ON CONFLICT(device_id) DO UPDATE SET
                            hostname = COALESCE(NULLIF(excluded.hostname, 'unknown'), device_details.hostname),
                            updated_at = CURRENT_TIMESTAMP
                    """, (device_id, metadata_updates['hostname']))
                if 'notes' in metadata_updates:
                    conn.execute("""
                        INSERT INTO device_details (device_id, notes)
                        VALUES (?, ?)
                        ON CONFLICT(device_id) DO UPDATE SET
                            notes = COALESCE(device_details.notes || '\n' || excluded.notes, excluded.notes),
                            updated_at = CURRENT_TIMESTAMP
                    """, (device_id, metadata_updates['notes']))

            if classification_update and classification_update.lower() != 'unknown':
                # SKIP if is_locked = 1 (user classified)
                # CRITICAL: NEVER write 'unknown' - only write real classifications
                conn.execute("""
                    INSERT INTO device_classifications (device_id, device_type, classified_by, is_locked)
                    VALUES (?, ?, 'investigation_suite', 0)
                    ON CONFLICT(device_id) DO UPDATE SET
                        device_type = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.device_type ELSE excluded.device_type END,
                        classified_at = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_at ELSE CURRENT_TIMESTAMP END,
                        classified_by = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_by ELSE 'investigation_suite' END
                """, (device_id, classification_update))

            conn.commit()

        except Exception as e:
            print(f"Error updating device from recon: {e}")
        finally:
            conn.close()

    def _device_intelligence(self, device: Dict) -> Dict:
        """Pull intelligence from grimoire database + OUI + fingerprinting (NORMALIZED SCHEMA)"""
        conn = self.get_connection()

        try:
            # Use v_devices_full view for normalized data
            cursor = conn.execute("""
                SELECT
                    device_type as classification,
                    notes,
                    datetime(first_seen) as first_seen,
                    datetime(last_seen) as last_seen,
                    (julianday('now') - julianday(first_seen)) as days_known,
                    id as device_id
                FROM v_devices_full
                WHERE UPPER(mac) = UPPER(?)
            """, (device['mac'],))

            row = cursor.fetchone()
            if not row:
                return {}

            intel = dict(row)
            device_id = intel.pop('device_id', None)

            # Get sighting count (scan_count from devices table)
            cursor = conn.execute("""
                SELECT scan_count as sightings FROM devices WHERE id = ?
            """, (device_id,))

            sighting_row = cursor.fetchone()
            if sighting_row:
                intel['total_sightings'] = sighting_row[0] or 0

            # Enhanced vendor lookup via OUI database
            if OUI_AVAILABLE:
                oui_vendor = lookup_vendor(device['mac'])
                if oui_vendor:
                    intel['oui_vendor'] = oui_vendor

                    # Update device record with vendor if unknown
                    conn.execute("""
                        UPDATE devices
                        SET vendor = ?
                        WHERE id = ? AND (vendor IS NULL OR vendor = 'Unknown' OR vendor = '')
                    """, (oui_vendor, device_id))
                    conn.commit()

            return intel
        finally:
            conn.close()

    def _network_fingerprint(self, device: Dict) -> Dict:
        """Network-level device fingerprinting"""
        info = {}

        if not device.get('ip') or device['ip'] == 'unknown':
            return info

        # Hostname lookup
        try:
            import socket
            hostname = socket.gethostbyaddr(device['ip'])[0]
            info['hostname'] = hostname
        except:
            pass

        return info

    def _historical_context(self, device: Dict) -> Dict:
        """Pull historical data from grimoire"""
        conn = self.get_connection()

        try:
            # Capture stats
            cursor = conn.execute("""
                SELECT
                    COUNT(*) as total_captures,
                    SUM(packet_count) as total_packets
                FROM captures
                WHERE mac = ?
            """, (device['mac'],))

            row = cursor.fetchone()
            stats = dict(row) if row else {}

            # Investigation count
            cursor = conn.execute("""
                SELECT COUNT(*) as investigations
                FROM investigations
                WHERE mac = ?
            """, (device['mac'],))

            inv_row = cursor.fetchone()
            if inv_row:
                stats['investigations'] = inv_row[0]

            return stats
        finally:
            conn.close()

    def _execute_captures(self, device: Dict, options: Dict, duration: int) -> Dict:
        """Execute packet captures"""
        captures = {}

        if not HANDLERS_AVAILABLE:
            return captures

        # Deauth first if requested
        if options['deauth']:
            captures['deauth'] = self._execute_deauth(device)

        # WiFi pcap
        if options['wifi_pcap']:
            try:
                capture_id = self.capture_mgr.start_capture(
                    device['mac'],
                    capture_type='wifi',
                    duration=duration,
                    triggered_by='investigation'
                )
                captures['wifi_pcap'] = {
                    'capture_id': capture_id,
                    'duration': duration,
                    'status': 'started'
                }
            except Exception as e:
                captures['wifi_pcap'] = {'error': str(e)}

        # BLE pcap
        if options['ble_pcap']:
            try:
                capture_id = self.capture_mgr.start_capture(
                    device['mac'],
                    capture_type='ble',
                    duration=duration,
                    triggered_by='investigation'
                )
                captures['ble_pcap'] = {
                    'capture_id': capture_id,
                    'duration': duration,
                    'status': 'started'
                }
            except Exception as e:
                captures['ble_pcap'] = {'error': str(e)}

        return captures

    def _execute_deauth(self, device: Dict) -> Dict:
        """Execute deauth attack"""
        try:
            # Check if device is a router/AP (can't deauth an AP itself)
            classification = device.get('classification', '').lower()
            if classification in ['router', 'infrastructure', 'gateway']:
                return {
                    'status': 'error',
                    'message': 'Cannot deauth a router/AP (it IS the access point)'
                }

            # Get AP MAC - try multiple methods
            ap_mac = None
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Method 1: Check if device has stored AP association
            cursor.execute("""
                SELECT data FROM sightings
                WHERE mac = ?
                AND protocol = 'wifi'
                AND data IS NOT NULL
                ORDER BY seen_at DESC
                LIMIT 1
            """, (device['mac'],))

            row = cursor.fetchone()
            if row and row[0]:
                try:
                    data = json.loads(row[0])
                    ap_mac = data.get('ap_mac') or data.get('bssid')
                except:
                    pass

            # Method 2: Find the strongest AP from recent WiFi scans
            if not ap_mac:
                wifi_handler = WiFiHandler(self.db_path)
                networks = wifi_handler.scan_detailed()

                if networks:
                    # Sort by signal strength, get strongest
                    networks_sorted = sorted(
                        networks,
                        key=lambda x: x.get('signal_strength', -100),
                        reverse=True
                    )
                    if networks_sorted:
                        ap_mac = networks_sorted[0].get('bssid')

            # Method 3: Look for classified routers/infrastructure (NORMALIZED SCHEMA)
            if not ap_mac:
                cursor.execute("""
                    SELECT d.mac FROM devices d
                    JOIN device_classifications dc ON d.id = dc.device_id
                    WHERE dc.device_type IN ('router', 'infrastructure', 'network')
                    AND d.mac != ?
                    ORDER BY d.last_seen DESC
                    LIMIT 1
                """, (device['mac'],))

                row = cursor.fetchone()
                if row:
                    ap_mac = row[0]

            conn.close()

            if not ap_mac:
                return {
                    'status': 'error',
                    'message': 'Could not determine AP MAC. Try: /classify <router_mac> router'
                }

            # Execute deauth
            wifi_handler = WiFiHandler(self.db_path)
            result = wifi_handler.deauth(
                target_mac=device['mac'],
                ap_mac=ap_mac,
                count=10
            )

            # Add AP info to result
            if result.get('status') == 'success':
                result['ap_mac'] = ap_mac

            return result

        except Exception as e:
            return {
                'status': 'error',
                'message': f'Deauth failed: {str(e)}'
            }

    def _execute_network_scan(self, device: Dict, options: Dict, scan_params: Dict = None) -> Dict:
        """Execute nmap port/vulnerability scan"""
        if not device.get('ip') or device['ip'] == 'unknown':
            return {'error': 'No IP address available'}

        # Use provided scan params or defaults
        if not scan_params:
            scan_params = {
                'timing': 'T4',
                'timeout': 90,
                'top_ports': 100,
                'description': 'Standard (T4, 90s timeout, 100 ports)'
            }

        results = {
            'scan_config': scan_params  # Include config in results for display
        }

        # Port scan
        if options['port_scan']:
            results['ports'] = self._nmap_port_scan(device['ip'], scan_params)

        # Vulnerability scan
        if options['vuln_scan']:
            results['vulnerabilities'] = self._nmap_vuln_scan(device['ip'], scan_params)

        return results

    def _nmap_port_scan(self, ip: str, scan_params: Dict = None) -> Dict:
        """Port scan with configurable parameters and auto-fallback"""
        if not scan_params:
            scan_params = {'timing': 'T4', 'timeout': 90, 'top_ports': 100}

        try:
            # Build command with scan parameters
            timing = scan_params.get('timing', 'T4')
            timeout = scan_params.get('timeout', 90)
            top_ports = scan_params.get('top_ports', 100)
            auto_fallback = scan_params.get('auto_fallback', False)

            # -Pn: Skip ping check (treat host as up)
            # This is critical for scanning devices with firewalls (like macOS)
            cmd = ['nmap', '-Pn', '-sV', f'-{timing}', '--top-ports', str(top_ports), '--open', ip]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

            ports_info = self._parse_nmap_ports_detailed(result.stdout)

            # Check if we found nothing and should try fallback
            if not ports_info and auto_fallback:
                fallback_result = self._nmap_fallback_scan(ip, scan_params)
                if fallback_result.get('open_ports'):
                    # Fallback found something!
                    return {
                        'status': 'complete',
                        'output': result.stdout,
                        'open_ports': fallback_result['open_ports'],
                        'services': fallback_result['services'],
                        'scan_config': scan_params,
                        'fallback_used': True,
                        'fallback_method': fallback_result.get('method', 'aggressive')
                    }

            return {
                'status': 'complete',
                'output': result.stdout,
                'open_ports': [p['port'] for p in ports_info],
                'services': ports_info,
                'scan_config': scan_params,
                'fallback_used': False
            }
        except subprocess.TimeoutExpired:
            return {
                'status': 'timeout',
                'error': f'Port scan timed out after {timeout}s. Target may have firewall enabled. Try advanced mode (-A) for longer timeout.'
            }
        except Exception as e:
            return {
                'status': 'error',
                'error': str(e)
            }

    def _execute_external_fingerprint(self, device: Dict, options: Dict) -> Dict:
        """
        Execute external fingerprinting using ExternalFingerprinter

        Args:
            device: Device dict with IP address
            options: Investigation options

        Returns:
            Fingerprinting results dict
        """
        try:
            from core.external_fingerprinter import ExternalFingerprinter

            fp = ExternalFingerprinter()
            ip = device.get('ip')
            mac = device.get('mac')
            advanced = options.get('advanced', False)

            logger.info(f"[Investigation] Starting external fingerprint for {ip} (MAC: {mac})")

            if not ip or ip == 'unknown':
                logger.warning(f"[Investigation] No IP address for device {mac}")
                return {
                    'status': 'error',
                    'error': 'No IP address available'
                }

            # Run fingerprinting
            result = fp.fingerprint_device(ip, mac, advanced=advanced)

            services_count = len(result.get('services', []))
            logger.info(f"[Investigation] External fingerprint complete: {services_count} services found")

            return {
                'status': 'complete',
                'os_detection': result.get('os_detection'),
                'services': result.get('services', []),
                'classification': result.get('classification'),
                'confidence': result.get('confidence', 0.0),
                'fingerprints': result.get('fingerprints', {})
            }

        except ImportError as e:
            logger.error(f"[Investigation] External fingerprinter import failed: {e}")
            return {
                'status': 'error',
                'error': 'External fingerprinter not available'
            }
        except Exception as e:
            logger.error(f"[Investigation] External fingerprint error: {e}")
            import traceback
            logger.debug(f"[Investigation] Traceback: {traceback.format_exc()}")
            return {
                'status': 'error',
                'error': str(e)
            }

    def _nmap_fallback_scan(self, ip: str, scan_params: Dict = None) -> Dict:
        """
        Fallback scan when initial scan finds nothing
        Uses more aggressive techniques to detect filtered/stealthed ports
        """
        try:
            # Level 2: SYN scan + UDP + OS detection (more aggressive)
            # -sS: SYN scan (stealth scan)
            # -sU: UDP scan (top 20 UDP ports)
            # -O: OS detection
            # --osscan-guess: Aggressive OS guessing
            cmd = [
                'nmap',
                '-Pn',              # Skip ping
                '-sS',              # SYN scan
                '-sU',              # UDP scan
                '-O',               # OS detection
                '--osscan-guess',   # Aggressive OS guessing
                '-T5',              # Insane timing
                '--top-ports', '50',  # Top 50 ports (TCP + UDP)
                ip
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=180)

            ports_info = self._parse_nmap_ports_detailed(result.stdout)
            os_info = self._parse_os_detection(result.stdout)

            return {
                'status': 'complete',
                'output': result.stdout,
                'open_ports': [p['port'] for p in ports_info],
                'services': ports_info,
                'os_detection': os_info,
                'method': 'SYN + UDP + OS detection'
            }
        except subprocess.TimeoutExpired:
            return {
                'status': 'timeout',
                'error': 'Fallback scan timed out after 180s'
            }
        except Exception as e:
            return {
                'status': 'error',
                'error': f'Fallback scan failed: {str(e)}'
            }

    def _parse_os_detection(self, output: str) -> Dict:
        """Parse OS detection from nmap output"""
        os_info = {
            'os_match': None,
            'accuracy': None,
            'device_type': None
        }

        lines = output.split('\n')
        for i, line in enumerate(lines):
            if 'OS details:' in line or 'Running:' in line:
                os_info['os_match'] = line.split(':', 1)[1].strip() if ':' in line else None
            elif 'Aggressive OS guesses:' in line and i + 1 < len(lines):
                # Parse first guess
                next_line = lines[i + 1].strip()
                if '%' in next_line:
                    parts = next_line.split('(')
                    if len(parts) >= 2:
                        os_info['os_match'] = parts[0].strip()
                        accuracy_str = parts[1].split('%')[0]
                        try:
                            os_info['accuracy'] = int(accuracy_str)
                        except:
                            pass
            elif 'Device type:' in line:
                os_info['device_type'] = line.split(':', 1)[1].strip() if ':' in line else None

        return os_info

    def _nmap_vuln_scan(self, ip: str, scan_params: Dict = None) -> Dict:
        """
        Vulnerability scan with configurable parameters
        Basic mode: Fast scan, top 100 ports
        Advanced mode: Thorough scan, top 1000 ports
        """
        if not scan_params:
            scan_params = {'timing': 'T4', 'timeout': 300, 'top_ports': 100}

        try:
            # Build command with scan parameters
            timing = scan_params.get('timing', 'T4')
            top_ports = scan_params.get('top_ports', 100)

            cmd = [
                'nmap',
                '-Pn',                    # Skip ping check (treat host as up)
                '-sV',                    # Version detection
                f'-{timing}',             # Timing from params
                '--top-ports', str(top_ports),  # Ports from params
                '--script', 'vuln',       # All vuln scripts
                '--script-timeout', '60s',
                '--max-retries', '2',
                '--host-timeout', '900s', # 15 min max per host
                ip
            ]

            # Let it run! No timeout on subprocess (vuln scans take time)
            result = subprocess.run(cmd, capture_output=True, text=True)

            # Parse everything useful
            cves = self._parse_cves(result.stdout)
            services = self._parse_nmap_ports_detailed(result.stdout)
            vulns = self._parse_vulnerabilities(result.stdout)

            return {
                'status': 'complete',
                'output': result.stdout,
                'cves': cves,
                'services': services,
                'vulnerabilities': vulns,
                'summary': {
                    'cve_count': len(cves),
                    'vuln_count': len(vulns),
                    'service_count': len(services)
                },
                'scan_config': scan_params  # Include config for display
            }
        except Exception as e:
            return {'error': str(e), 'status': 'failed'}

    def _parse_nmap_ports(self, output: str) -> List[int]:
        """Parse open ports from nmap output"""
        ports = []
        for line in output.split('\n'):
            if '/tcp' in line and 'open' in line:
                try:
                    port = int(line.split('/')[0])
                    ports.append(port)
                except:
                    pass
        return ports

    def _parse_nmap_ports_detailed(self, output: str) -> List[Dict]:
        """Parse open ports with service info from nmap output"""
        services = []

        # Handle None or empty output
        if not output:
            return services

        for line in output.split('\n'):
            if '/tcp' in line and 'open' in line:
                try:
                    parts = line.split()
                    port_proto = parts[0]
                    port = int(port_proto.split('/')[0])
                    state = parts[1]
                    service = parts[2] if len(parts) > 2 else 'unknown'
                    version = ' '.join(parts[3:]) if len(parts) > 3 else ''

                    services.append({
                        'port': port,
                        'state': state,
                        'service': service,
                        'version': version.strip()
                    })
                except:
                    pass
        return services

    def _parse_cves(self, output: str) -> List[Dict]:
        """Parse CVEs from nmap output"""
        import re
        cves = []
        seen = set()

        # Handle None or empty output
        if not output:
            return cves

        for line in output.split('\n'):
            if 'CVE-' in line:
                # Find all CVE IDs in the line
                cve_matches = re.findall(r'CVE-\d{4}-\d{4,}', line)
                for cve_id in cve_matches:
                    if cve_id not in seen:
                        seen.add(cve_id)

                        # Try to extract score if present
                        score = None
                        score_match = re.search(r'(\d+\.\d+)', line)
                        if score_match:
                            try:
                                score = float(score_match.group(1))
                            except:
                                pass

                        cves.append({
                            'id': cve_id,
                            'score': score,
                            'context': line.strip()[:100]  # First 100 chars
                        })

        return cves

    def _parse_vulnerabilities(self, output: str) -> List[Dict]:
        """Parse vulnerability descriptions from nmap vulners script output"""
        import re
        vulns = []
        lines = output.split('\n')

        for line in lines:
            # Parse vulners.com format: ID SCORE URL
            # Example: 42CCDE5C-056D-562C-B4F8-58703B6A1EF5 7.5 https://vulners.com/githubexploit/42CCDE5C...
            if 'vulners.com' in line or any(c in line for c in ['-', '_']) and any(d.isdigit() for d in line):
                parts = line.strip().split()

                vuln_id = None
                score = None
                url = None

                # Find ID (UUID or CVE-like pattern)
                for part in parts:
                    if len(part) > 20 and ('-' in part or '_' in part):
                        vuln_id = part
                        break

                # Find score (float)
                for part in parts:
                    try:
                        score = float(part)
                        break
                    except:
                        pass

                # Find URL
                for part in parts:
                    if part.startswith('http'):
                        url = part
                        break

                if vuln_id and score:
                    # Extract short name from ID
                    name = vuln_id.split('-')[0][:20] if '-' in vuln_id else vuln_id[:20]

                    vulns.append({
                        'id': vuln_id,
                        'name': name,
                        'score': score,
                        'url': url,
                        'severity': 'CRITICAL' if score >= 9.0 else 'HIGH' if score >= 7.0 else 'MEDIUM' if score >= 4.0 else 'LOW'
                    })

        return vulns[:10]  # Top 10

    def _guess_severity(self, text: str) -> str:
        """Guess severity from vulnerability text"""
        text_lower = text.lower()
        if any(word in text_lower for word in ['critical', 'remote code execution', 'rce']):
            return 'CRITICAL'
        elif any(word in text_lower for word in ['high', 'exploit', 'dangerous']):
            return 'HIGH'
        elif any(word in text_lower for word in ['medium', 'moderate']):
            return 'MEDIUM'
        else:
            return 'LOW'

    def _parse_cves(self, output: str) -> List[Dict]:
        """Parse CVEs from nmap vulners script output"""
        cves = []
        lines = output.split('\n')

        for i, line in enumerate(lines):
            # Look for CVE patterns
            if 'CVE-' in line:
                try:
                    # Extract CVE ID
                    cve_id = None
                    score = None

                    # Pattern: CVE-YYYY-XXXXX
                    import re
                    cve_match = re.search(r'(CVE-\d{4}-\d{4,})', line)
                    if cve_match:
                        cve_id = cve_match.group(1)

                    # Try to find CVSS score
                    score_match = re.search(r'(\d+\.\d+)', line)
                    if score_match:
                        score = float(score_match.group(1))

                    if cve_id:
                        cves.append({
                            'id': cve_id,
                            'score': score,
                            'line': line.strip()
                        })
                except:
                    pass

        # Deduplicate CVEs
        seen = set()
        unique_cves = []
        for cve in cves:
            if cve['id'] not in seen:
                seen.add(cve['id'])
                unique_cves.append(cve)

        return unique_cves

    def _update_device_classification(self, mac: str, classification: Dict, confidence: float):
        """Update device classification in database (NORMALIZED SCHEMA)"""
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            # Get device_id from MAC
            cursor.execute("SELECT id FROM devices WHERE UPPER(mac) = UPPER(?)", (mac,))
            row = cursor.fetchone()
            if not row:
                return
            device_id = row[0]

            # Handle both 'type' and 'device_type' keys (auto_classify_device returns 'type')
            device_type = classification.get('type') or classification.get('device_type')

            # CRITICAL: NEVER write 'unknown' - only write real classifications
            if not device_type or device_type.lower() == 'unknown':
                return  # Skip - don't write 'unknown' to database

            # Update device_classifications - SKIP if is_locked = 1
            cursor.execute("""
                INSERT INTO device_classifications (device_id, device_type, confidence, ownership, classified_at, classified_by, is_locked)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, 'investigation_suite', 0)
                ON CONFLICT(device_id) DO UPDATE SET
                    device_type = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.device_type ELSE excluded.device_type END,
                    confidence = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.confidence ELSE excluded.confidence END,
                    ownership = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.ownership ELSE COALESCE(excluded.ownership, device_classifications.ownership) END,
                    classified_at = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_at ELSE CURRENT_TIMESTAMP END,
                    classified_by = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_by ELSE 'investigation_suite' END
            """, (device_id, device_type, confidence, classification.get('ownership')))

            # Update purpose in metadata table
            if classification.get('purpose'):
                cursor.execute("""
                    INSERT INTO device_details (device_id, purpose)
                    VALUES (?, ?)
                    ON CONFLICT(device_id) DO UPDATE SET
                        purpose = excluded.purpose,
                        updated_at = CURRENT_TIMESTAMP
                """, (device_id, classification.get('purpose')))

            conn.commit()
        finally:
            conn.close()