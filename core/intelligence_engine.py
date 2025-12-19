#!/usr/bin/env python3
"""
NetPet Intelligence Engine
Multi-layer device intelligence with passive monitoring, active scanning, and AI analysis

ARCHITECTURE:
Layer 1: Passive Monitoring (always running) - DNS, mDNS, DHCP, ARP cache
Layer 2: Active Scanning (on-demand) - nmap, masscan, protocol-specific
Layer 3: Intelligence Processing - auto-linking, classification, temporal analysis
Layer 4: AI Analysis - complete dossier analysis via n8n
"""

import sqlite3
import json
import subprocess
import re
import configparser
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

class IntelligenceEngine:
    """
    Central intelligence coordinator for NetPet
    Aggregates data from all sources and builds complete device dossiers
    """

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.dhcp_fingerprints = self._load_dhcp_fingerprints()

    def _load_dhcp_fingerprints(self) -> Dict:
        """Load DHCP fingerprint database for device identification"""
        fingerprints = {}
        fp_path = Path("/opt/netpet/data/dhcp/dhcp_fingerprints.conf")

        if not fp_path.exists():
            return fingerprints

        try:
            config = configparser.ConfigParser()
            config.read(fp_path)

            # Load OS fingerprints
            for section in config.sections():
                if section.startswith('os '):
                    os_id = section.split()[1]
                    fingerprints[os_id] = {
                        'description': config.get(section, 'description', fallback='Unknown'),
                        'class': config.get(section, 'class', fallback=''),
                        'vendor': config.get(section, 'vendor_id', fallback=''),
                        'fingerprint': config.get(section, 'fingerprint', fallback='')
                    }
        except Exception as e:
            print(f"⚠️  Failed to load DHCP fingerprints: {e}")

        return fingerprints
    
    # =====================================================
    #  LAYER 1: PASSIVE MONITORING
    # =====================================================
    
    def collect_passive_intel(self) -> Dict[str, List[Dict]]:
        """
        Collect intelligence from passive sources (no active scanning)
        Returns: {'dns': [...], 'mdns': [...], 'dhcp': [...], 'arp': [...]}
        """
        intel = {
            'dns': self._collect_dns_queries(),
            'mdns': self._collect_mdns_devices(),
            'dhcp': self._collect_dhcp_leases(),
            'arp': self._collect_arp_cache()
        }
        return intel
    
    def _collect_dns_queries(self) -> List[Dict]:
        """
        Collect DNS queries from Pi-hole FTL database
        Shows WHAT each device is talking to

        Supports:
        - Local: /home/phenomenaut/pihole/etc-pihole/pihole-FTL.db (Pi Zero)
        - Remote: SSH to Pi Zero from Le Potato
        """
        queries = []

        # Try local Pi-hole database first
        pihole_db_paths = [
            "/home/phenomenaut/pihole/etc-pihole/pihole-FTL.db",  # Pi Zero local
            "/var/lib/pihole/pihole-FTL.db",  # Standard location
            "/etc/pihole/pihole-FTL.db"  # Docker internal
        ]

        pihole_db = None
        for path in pihole_db_paths:
            if Path(path).exists():
                pihole_db = path
                break

        # If no local Pi-hole, try remote Pi Zero via SSH
        if not pihole_db:
            return self._collect_dns_queries_remote()

        try:
            # Query recent DNS queries from Pi-hole FTL database
            conn = sqlite3.connect(f"file:{pihole_db}?mode=ro", uri=True, timeout=5)
            cursor = conn.cursor()

            # Get queries from last 5 minutes
            five_min_ago = int((datetime.now() - timedelta(minutes=5)).timestamp())

            cursor.execute("""
                SELECT timestamp, client, domain
                FROM queries
                WHERE timestamp > ?
                ORDER BY timestamp DESC
                LIMIT 500
            """, (five_min_ago,))

            for row in cursor.fetchall():
                timestamp, client_ip, domain = row
                queries.append({
                    'ip': client_ip,
                    'domain': domain,
                    'timestamp': datetime.fromtimestamp(timestamp).isoformat(),
                    'source': 'pihole-ftl'
                })

            conn.close()

        except Exception as e:
            print(f"⚠️  DNS collection failed: {e}")

        return queries

    def _collect_dns_queries_remote(self) -> List[Dict]:
        """
        Collect DNS queries from Pi Zero's Pi-hole via SSH
        Used when running on Le Potato
        """
        queries = []

        try:
            # Calculate timestamp locally
            five_min_ago = int((datetime.now() - timedelta(minutes=5)).timestamp())

            # Use shell=True to handle the command properly (like bash does)
            ssh_cmd = (
                f"ssh -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o BatchMode=yes "
                f"phenomenaut@100.117.227.81 "
                f"\"sqlite3 /home/phenomenaut/pihole/etc-pihole/pihole-FTL.db "
                f"'SELECT timestamp, client, domain FROM queries WHERE timestamp > {five_min_ago} "
                f"ORDER BY timestamp DESC LIMIT 500;'\""
            )

            result = subprocess.run(ssh_cmd, shell=True, capture_output=True, text=True, timeout=10)

            if result.returncode == 0:
                for line in result.stdout.strip().splitlines():
                    if not line or 'setlocale' in line:
                        continue
                    parts = line.split('|')
                    if len(parts) >= 3:
                        try:
                            timestamp = float(parts[0])
                            client_ip = parts[1]
                            domain = parts[2]
                            queries.append({
                                'ip': client_ip,
                                'domain': domain,
                                'timestamp': datetime.fromtimestamp(timestamp).isoformat(),
                                'source': 'pihole-remote'
                            })
                        except (ValueError, IndexError):
                            continue
            else:
                if result.stderr and 'setlocale' not in result.stderr:
                    print(f"⚠️  SSH to Pi Zero failed: {result.stderr.strip()}")

        except subprocess.TimeoutExpired:
            print(f"⚠️  SSH to Pi Zero timed out")
        except Exception as e:
            print(f"⚠️  Remote DNS collection failed: {e}")

        return queries
    
    def _collect_mdns_devices(self) -> List[Dict]:
        """
        Collect mDNS/Avahi announcements
        Apple devices, Chromecasts, printers announce themselves
        """
        devices = []
        
        try:
            # Use avahi-browse to discover mDNS services
            result = subprocess.run(
                ['avahi-browse', '-a', '-t', '-r', '-p'],
                capture_output=True, text=True, timeout=10
            )
            
            for line in result.stdout.splitlines():
                if line.startswith('='):
                    parts = line.split(';')
                    if len(parts) >= 9:
                        devices.append({
                            'hostname': parts[6],
                            'ip': parts[7],
                            'service': parts[4],
                            'source': 'mdns'
                        })
        except FileNotFoundError:
            print("⚠️  avahi-browse not installed (install avahi-utils)")
        except Exception as e:
            print(f"⚠️  mDNS collection failed: {e}")
        
        return devices
    
    def _collect_dhcp_leases(self) -> List[Dict]:
        """
        Collect DHCP leases from Pi-hole/dnsmasq
        Shows devices that have joined the network

        Supports both:
        - Pi Zero: /home/phenomenaut/pihole/etc-pihole/dhcp.leases (mounted volume)
        - Standard dnsmasq locations
        """
        leases = []

        # DHCP lease file locations (Pi-hole + standard)
        lease_files = [
            "/home/phenomenaut/pihole/etc-pihole/dhcp.leases",  # Pi Zero Pi-hole
            "/etc/pihole/dhcp.leases",  # Docker Pi-hole
            "/var/lib/misc/dnsmasq.leases",  # Standard dnsmasq
            "/var/lib/dnsmasq/dnsmasq.leases",
            "/tmp/dnsmasq.leases"
        ]

        for lease_file in lease_files:
            if Path(lease_file).exists():
                try:
                    with open(lease_file, 'r') as f:
                        for line in f:
                            parts = line.strip().split()
                            if len(parts) >= 4:
                                # Pi-hole format: timestamp mac ip hostname [client-id]
                                leases.append({
                                    'mac': parts[1].upper(),
                                    'ip': parts[2],
                                    'hostname': parts[3] if len(parts) > 3 else 'unknown',
                                    'lease_expires': parts[0],
                                    'source': 'dhcp'
                                })
                except Exception as e:
                    print(f"⚠️  DHCP lease read failed: {e}")
                break

        return leases
    
    def _collect_arp_cache(self) -> List[Dict]:
        """
        Collect ARP cache (passive, no scanning)
        Shows devices the system has recently communicated with
        """
        devices = []
        
        try:
            result = subprocess.run(
                ['ip', 'neigh', 'show'],
                capture_output=True, text=True, timeout=5
            )
            
            for line in result.stdout.splitlines():
                # Format: 192.168.1.1 dev eth0 lladdr aa:bb:cc:dd:ee:ff REACHABLE
                match = re.search(r'(\d+\.\d+\.\d+\.\d+).*lladdr ([0-9a-f:]+)', line, re.IGNORECASE)
                if match:
                    ip, mac = match.groups()
                    devices.append({
                        'ip': ip,
                        'mac': mac.upper(),
                        'source': 'arp_cache'
                    })
        except Exception as e:
            print(f"⚠️  ARP cache collection failed: {e}")

        return devices

    # =====================================================
    #  LAYER 2: ACTIVE SCANNING
    # =====================================================

    def scan_network(self, mode: str = 'quick', target: str = None) -> Dict:
        """
        Active network scanning with progressive depth

        Modes:
        - 'quick': Fast ping sweep (30s) - nmap -sn
        - 'verbose': Service detection (2min) - nmap -sV
        - 'advanced': Full scan (5min) - masscan + nmap -A

        Args:
            mode: Scan depth (quick/verbose/advanced)
            target: Specific IP/range or None for local subnet

        Returns:
            {'devices': [...], 'scan_time': 30.5, 'mode': 'quick'}
        """
        start_time = datetime.now()

        if target is None:
            target = self._get_local_subnet()

        devices = []

        if mode == 'quick':
            devices = self._nmap_ping_sweep(target)
        elif mode == 'verbose':
            devices = self._nmap_service_scan(target)
        elif mode == 'advanced':
            devices = self._masscan_full_scan(target)
        else:
            raise ValueError(f"Invalid scan mode: {mode}")

        scan_time = (datetime.now() - start_time).total_seconds()

        return {
            'devices': devices,
            'scan_time': scan_time,
            'mode': mode,
            'target': target
        }

    def _get_local_subnet(self) -> str:
        """Detect local subnet (e.g., 192.168.1.0/24)"""
        try:
            result = subprocess.run(
                ['ip', 'route', 'show'],
                capture_output=True, text=True, timeout=5
            )

            for line in result.stdout.splitlines():
                if 'default' not in line and '/' in line:
                    match = re.search(r'(\d+\.\d+\.\d+\.\d+/\d+)', line)
                    if match:
                        return match.group(1)
        except Exception:
            pass

        return "192.168.1.0/24"  # Fallback

    def _nmap_ping_sweep(self, target: str) -> List[Dict]:
        """Fast ping sweep - discovers live hosts"""
        devices = []

        try:
            result = subprocess.run(
                ['nmap', '-sn', '-T4', target],
                capture_output=True, text=True, timeout=60
            )

            current_device = {}
            for line in result.stdout.splitlines():
                if 'Nmap scan report for' in line:
                    if current_device:
                        devices.append(current_device)

                    # Extract IP and hostname
                    match = re.search(r'for (?:(\S+) \()?(\d+\.\d+\.\d+\.\d+)', line)
                    if match:
                        hostname, ip = match.groups()
                        current_device = {
                            'ip': ip,
                            'hostname': hostname or 'unknown',
                            'source': 'nmap_ping'
                        }

                elif 'MAC Address:' in line and current_device:
                    match = re.search(r'MAC Address: ([0-9A-F:]+) \((.+)\)', line)
                    if match:
                        current_device['mac'] = match.group(1)
                        current_device['vendor'] = match.group(2)

            if current_device:
                devices.append(current_device)

        except FileNotFoundError:
            print("❌ nmap not installed (install nmap)")
        except Exception as e:
            print(f"⚠️  Nmap scan failed: {e}")

        return devices

    def _nmap_service_scan(self, target: str) -> List[Dict]:
        """Service detection - identifies running services and OS"""
        # Simplified version - full implementation would parse nmap XML output
        devices = self._nmap_ping_sweep(target)

        # TODO: Add service detection parsing
        # nmap -sV -O --osscan-guess -oX output.xml target

        return devices

    def _masscan_full_scan(self, target: str) -> List[Dict]:
        """Fast full port scan using masscan"""
        devices = []

        try:
            # Masscan for fast port discovery
            result = subprocess.run(
                ['masscan', target, '-p1-65535', '--rate=1000'],
                capture_output=True, text=True, timeout=300
            )

            # Parse masscan output
            # Format: Discovered open port 80/tcp on 192.168.1.1
            for line in result.stdout.splitlines():
                match = re.search(r'port (\d+)/(\w+) on (\d+\.\d+\.\d+\.\d+)', line)
                if match:
                    port, proto, ip = match.groups()
                    devices.append({
                        'ip': ip,
                        'port': port,
                        'protocol': proto,
                        'source': 'masscan'
                    })

        except FileNotFoundError:
            print("⚠️  masscan not installed (falling back to nmap)")
            return self._nmap_service_scan(target)
        except Exception as e:
            print(f"⚠️  Masscan failed: {e}")

        return devices

    # =====================================================
    #  LAYER 3: INTELLIGENCE PROCESSING
    # =====================================================

    def process_intelligence(self, intel: Dict) -> List[Dict]:
        """
        Process collected intelligence and update device registry

        - Normalize MACs (uppercase)
        - Generate UIDs
        - OUI vendor lookup
        - Auto-classify using rules
        - Auto-link devices across protocols
        - Update grimoire.db

        Returns: List of processed devices
        """
        processed_devices = []

        # Aggregate all sources
        all_devices = {}

        # Process each source
        for source, devices in intel.items():
            for device in devices:
                mac = device.get('mac', '').upper()
                ip = device.get('ip')

                # Use MAC or IP as key
                key = mac if mac else ip

                if key not in all_devices:
                    all_devices[key] = {
                        'mac': mac,
                        'ip': ip,
                        'hostname': device.get('hostname', 'unknown'),
                        'vendor': device.get('vendor'),
                        'sources': []
                    }

                all_devices[key]['sources'].append(source)

                # Merge data
                if not all_devices[key]['mac'] and mac:
                    all_devices[key]['mac'] = mac
                if not all_devices[key]['ip'] and ip:
                    all_devices[key]['ip'] = ip

        # Process each unique device
        for key, device in all_devices.items():
            processed = self._process_single_device(device)
            if processed:
                processed_devices.append(processed)

        return processed_devices

    def process_passive_intel(self, intel: Dict) -> int:
        """
        Process passive intelligence and upsert into database

        This is the method called by /scan and passive_monitor to:
        1. Process intelligence through classification pipeline
        2. Upsert results into grimoire.db
        3. Return count of devices processed

        Args:
            intel: Dict with keys like 'dns', 'mdns', 'dhcp', 'arp'

        Returns:
            Number of devices processed
        """
        # Process intelligence to get classified devices
        devices = self.process_intelligence(intel)

        # Upsert each device into database
        conn = sqlite3.connect(self.db_path)
        try:
            for device in devices:
                self._upsert_device(conn, device)
            conn.commit()
        finally:
            conn.close()

        return len(devices)

    def _upsert_device(self, conn: sqlite3.Connection, device: dict):
        """
        Insert or update device in grimoire.db

        RULES:
        1. ALWAYS update last_seen timestamp
        2. ALWAYS update IP (devices get new IPs via DHCP)
        3. Use COALESCE to preserve existing data when new data is empty/unknown
        4. For classification: update if new confidence > 0 and (device was unknown OR new conf >= existing)
        5. NEVER overwrite good classification with 'unknown'
        """
        cursor = conn.cursor()

        mac = device.get('mac')
        ip = device.get('ip')

        if not mac and not ip:
            return

        try:
            if mac:
                # Check if device exists (NORMALIZED SCHEMA)
                cursor.execute("""
                    SELECT d.id, m.hostname, d.vendor, dc.device_type, dc.confidence
                    FROM devices d
                    LEFT JOIN device_details m ON d.id = m.device_id
                    LEFT JOIN device_classifications dc ON d.id = dc.device_id
                    WHERE UPPER(REPLACE(d.mac, ':', '')) = UPPER(REPLACE(?, ':', ''))
                """, (mac,))

                existing = cursor.fetchone()

                if existing:
                    existing_id = existing[0]
                    existing_hostname = existing[1]
                    existing_vendor = existing[2]
                    existing_type = existing[3] or 'unknown'
                    existing_conf = existing[4] or 0.0

                    # Get new values
                    new_hostname = device.get('hostname')
                    new_vendor = device.get('vendor')
                    new_type = device.get('device_type')
                    new_ownership = device.get('ownership')
                    new_purpose = device.get('purpose')
                    new_conf = device.get('confidence', 0.0) or 0.0

                    # Update devices table (core data only)
                    cursor.execute("""
                        UPDATE devices
                        SET ip = COALESCE(?, ip),
                            vendor = COALESCE(?, vendor),
                            last_seen = CURRENT_TIMESTAMP,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    """, (ip, new_vendor, existing_id))

                    # Update metadata (hostname, purpose)
                    if new_hostname or new_purpose:
                        cursor.execute("""
                            INSERT INTO device_details (device_id, hostname, purpose)
                            VALUES (?, ?, ?)
                            ON CONFLICT(device_id) DO UPDATE SET
                                hostname = COALESCE(NULLIF(excluded.hostname, 'unknown'), device_details.hostname),
                                purpose = COALESCE(excluded.purpose, device_details.purpose),
                                updated_at = CURRENT_TIMESTAMP
                        """, (existing_id, new_hostname, new_purpose))

                    # Decide whether to update classification
                    should_update_classification = (
                        new_type and
                        new_type != 'unknown' and
                        new_conf > 0 and
                        (existing_type == 'unknown' or new_conf >= existing_conf)
                    )

                    if should_update_classification:
                        # SKIP if is_locked = 1 (user classified)
                        cursor.execute("""
                            INSERT INTO device_classifications (device_id, device_type, confidence, ownership, classified_at, classified_by, is_locked)
                            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, 'intelligence_engine', 0)
                            ON CONFLICT(device_id) DO UPDATE SET
                                device_type = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.device_type ELSE excluded.device_type END,
                                confidence = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.confidence ELSE excluded.confidence END,
                                ownership = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.ownership ELSE COALESCE(excluded.ownership, device_classifications.ownership) END,
                                classified_at = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_at ELSE CURRENT_TIMESTAMP END,
                                classified_by = CASE WHEN device_classifications.is_locked = 1 THEN device_classifications.classified_by ELSE 'intelligence_engine' END
                        """, (existing_id, new_type, new_conf, new_ownership))
                else:
                    # Insert new device (NORMALIZED SCHEMA)
                    cursor.execute("""
                        INSERT INTO devices (mac, uid, ip, vendor, first_seen, last_seen, updated_at)
                        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    """, (mac, device.get('uid'), ip, device.get('vendor')))
                    device_id = cursor.lastrowid

                    # Insert classification (not locked - auto-classified)
                    # CRITICAL: NEVER write 'unknown' - leave device_type NULL if not classified
                    device_type = device.get('device_type')
                    if device_type and device_type.lower() != 'unknown':
                        cursor.execute("""
                            INSERT INTO device_classifications (device_id, device_type, confidence, ownership, classified_by, is_locked)
                            VALUES (?, ?, ?, ?, 'intelligence_engine', 0)
                        """, (device_id, device_type, device.get('confidence', 0.0), device.get('ownership')))
                    else:
                        # No classification yet - insert placeholder without device_type
                        cursor.execute("""
                            INSERT INTO device_classifications (device_id, confidence, classified_by, is_locked)
                            VALUES (?, 0.0, 'intelligence_engine', 0)
                        """, (device_id,))

                    # Insert metadata
                    cursor.execute("""
                        INSERT INTO device_details (device_id, hostname, purpose)
                        VALUES (?, ?, ?)
                    """, (device_id, device.get('hostname') if device.get('hostname') != 'unknown' else None, device.get('purpose')))

                    # Insert trust defaults
                    cursor.execute("INSERT INTO device_trust (device_id) VALUES (?)", (device_id,))

                    # Insert game stats defaults
                    cursor.execute("INSERT INTO device_game_stats (device_id) VALUES (?)", (device_id,))

        except Exception as e:
            logger.error(f"Failed to upsert device {mac or ip}: {e}")

    def _process_single_device(self, device: Dict) -> Optional[Dict]:
        """Process a single device through intelligence pipeline"""
        mac = device.get('mac')
        ip = device.get('ip')

        if not mac and not ip:
            return None

        # Normalize MAC
        if mac:
            mac = self._normalize_mac(mac)
            uid = mac.replace(':', '')[-4:].upper()
        else:
            uid = None

        # OUI vendor lookup
        vendor = self._lookup_vendor(mac) if mac else device.get('vendor')

        # Auto-classify
        classification = self._auto_classify(mac, ip, vendor, device.get('hostname'))

        # Check if Docker container
        is_docker = self._is_docker_container(mac, ip, device.get('hostname'))

        return {
            'mac': mac,
            'uid': uid,
            'ip': ip,
            'hostname': device.get('hostname'),
            'vendor': vendor,
            'device_type': classification.get('device_type', 'unknown'),
            'ownership': classification.get('ownership'),
            'confidence': classification.get('confidence', 0.0),
            'is_docker': is_docker,
            'sources': device.get('sources', [])
        }

    def _normalize_mac(self, mac: str) -> str:
        """Normalize MAC to AA:BB:CC:DD:EE:FF format"""
        if not mac:
            return ''
        mac = mac.upper().replace('-', ':')
        clean = mac.replace(':', '')
        if len(clean) == 12:
            return ':'.join([clean[i:i+2] for i in range(0, 12, 2)])
        return mac

    def _lookup_vendor(self, mac: str) -> Optional[str]:
        """Look up vendor from OUI database"""
        if not mac:
            return None

        try:
            from oui_manager import lookup_vendor
            return lookup_vendor(mac)
        except Exception:
            return None

    def _auto_classify(self, mac: str, ip: str, vendor: str, hostname: str) -> Dict:
        """
        Auto-classify device using DeviceClassifier

        ALWAYS returns best-guess classification with actual confidence score.
        Low confidence is still useful - it means "probably X but not sure"
        rather than "we gave up and returned unknown"
        """
        try:
            from device_classifier import DeviceClassifier

            classifier = DeviceClassifier(self.db_path)

            # Build device dict for classifier
            device = {
                'mac': mac,
                'ip': ip,
                'vendor': vendor,
                'hostname': hostname
            }

            # Get classification - ALWAYS return result with actual confidence
            classification, confidence, reasoning = classifier.auto_classify_device(device)

            if classification:
                device_type = classification.get('type', 'unknown')

                # Return classification with actual confidence
                # Let the caller decide if confidence is too low
                return {
                    'device_type': device_type,
                    'ownership': classification.get('ownership'),
                    'purpose': classification.get('purpose'),
                    'confidence': confidence
                }

        except Exception as e:
            print(f"Classification error: {e}")

        # Only return unknown if classification truly failed
        return {'device_type': 'unknown', 'ownership': None, 'purpose': None, 'confidence': 0.0}

    def _is_docker_container(self, mac: str, ip: str, hostname: str) -> bool:
        """Detect if device is a Docker container"""
        if ip and ip.startswith('172.17.0.'):
            return True
        if hostname and 'docker' in hostname.lower():
            return True
        return False

    # =====================================================
    #  PACKET CAPTURE & ANALYSIS
    # =====================================================

    def capture_traffic(self, interface: str = None, duration: int = 60,
                       filter_expr: str = None, output_file: str = None) -> Dict:
        """
        Capture network traffic using tcpdump/tshark

        Args:
            interface: Network interface (auto-detect if None)
            duration: Capture duration in seconds
            filter_expr: BPF filter (e.g., "host 192.168.1.1")
            output_file: Save pcap to file

        Returns: Capture statistics and analysis
        """
        if not interface:
            interface = self._get_default_interface()

        if not output_file:
            output_file = f"/opt/netpet/captures/capture_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pcap"

        Path(output_file).parent.mkdir(parents=True, exist_ok=True)

        try:
            # Use tcpdump for capture
            cmd = ['tcpdump', '-i', interface, '-w', output_file, '-G', str(duration), '-W', '1']

            if filter_expr:
                cmd.append(filter_expr)

            print(f"📡 Capturing traffic on {interface} for {duration}s...")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 10)

            # Analyze capture with tshark
            stats = self._analyze_pcap(output_file)
            stats['pcap_file'] = output_file

            return stats

        except FileNotFoundError:
            print("⚠️  tcpdump not installed (apt install tcpdump)")
            return {'error': 'tcpdump not found'}
        except Exception as e:
            print(f"⚠️  Capture failed: {e}")
            return {'error': str(e)}

    def _analyze_pcap(self, pcap_file: str) -> Dict:
        """Analyze pcap file with tshark"""
        stats = {
            'total_packets': 0,
            'protocols': {},
            'devices': set(),
            'conversations': []
        }

        try:
            # Get packet count
            result = subprocess.run(
                ['tshark', '-r', pcap_file, '-q', '-z', 'io,stat,0'],
                capture_output=True, text=True, timeout=30
            )

            # Parse tshark output for statistics
            # TODO: Implement full tshark analysis

        except FileNotFoundError:
            print("⚠️  tshark not installed (apt install tshark)")
        except Exception as e:
            print(f"⚠️  Analysis failed: {e}")

        return stats

    def _get_default_interface(self) -> str:
        """Get default network interface"""
        try:
            result = subprocess.run(
                ['ip', 'route', 'show', 'default'],
                capture_output=True, text=True, timeout=5
            )
            match = re.search(r'dev (\S+)', result.stdout)
            if match:
                return match.group(1)
        except Exception:
            pass

        return 'eth0'  # Fallback

    # =====================================================
    #  DEVICE DOSSIER SYSTEM
    # =====================================================

    def build_device_dossier(self, device_id: int = None, mac: str = None,
                            uid: str = None) -> Dict:
        """
        Build complete intelligence dossier for a device

        Aggregates:
        - Device profile (MAC, IP, vendor, hostname)
        - Classification (type, ownership, purpose, confidence)
        - DNS activity (queries, domains, patterns)
        - Scan history (ports, services, vulnerabilities)
        - Behavioral data (first/last seen, locations, patterns)
        - Threat assessment (anomalies, suspicious activity)

        Args:
            device_id: Database ID
            mac: MAC address
            uid: 4-char UID

        Returns: Complete device dossier dict
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Resolve device using v_devices_full view (NORMALIZED SCHEMA)
        if device_id:
            cursor.execute("SELECT * FROM v_devices_full WHERE id = ?", (device_id,))
        elif mac:
            cursor.execute("SELECT * FROM v_devices_full WHERE mac = ?", (mac.upper(),))
        elif uid:
            cursor.execute("SELECT * FROM v_devices_full WHERE uid = ?", (uid.upper(),))
        else:
            return {'error': 'No device identifier provided'}

        device = cursor.fetchone()
        if not device:
            conn.close()
            return {'error': 'Device not found'}

        # Get column names
        columns = [desc[0] for desc in cursor.description]
        device_dict = dict(zip(columns, device))
        device_id = device_dict['id']

        # Build dossier
        dossier = {
            'device': device_dict,
            'dns_activity': self._get_dns_activity(cursor, device_id),
            'scan_history': self._get_scan_history(cursor, device_id),
            'behavioral_data': self._get_behavioral_data(cursor, device_id),
            'threat_assessment': self._assess_threats(cursor, device_dict),
            'generated_at': datetime.now().isoformat()
        }

        conn.close()
        return dossier

    def _get_dns_activity(self, cursor, device_id: int) -> Dict:
        """Get DNS activity for device"""
        # Total queries
        cursor.execute("""
            SELECT COUNT(*) FROM dns_queries WHERE device_id = ?
        """, (device_id,))
        total_queries = cursor.fetchone()[0]

        # Top domains
        cursor.execute("""
            SELECT domain, COUNT(*) as count
            FROM dns_queries
            WHERE device_id = ?
            GROUP BY domain
            ORDER BY count DESC
            LIMIT 10
        """, (device_id,))
        top_domains = [{'domain': row[0], 'count': row[1]} for row in cursor.fetchall()]

        # Recent queries
        cursor.execute("""
            SELECT domain, query_time
            FROM dns_queries
            WHERE device_id = ?
            ORDER BY query_time DESC
            LIMIT 20
        """, (device_id,))
        recent_queries = [{'domain': row[0], 'time': row[1]} for row in cursor.fetchall()]

        # Query patterns (time-based)
        cursor.execute("""
            SELECT strftime('%H', query_time) as hour, COUNT(*) as count
            FROM dns_queries
            WHERE device_id = ?
            GROUP BY hour
            ORDER BY hour
        """, (device_id,))
        hourly_pattern = {row[0]: row[1] for row in cursor.fetchall()}

        return {
            'total_queries': total_queries,
            'top_domains': top_domains,
            'recent_queries': recent_queries,
            'hourly_pattern': hourly_pattern
        }

    def _get_scan_history(self, cursor, device_id: int) -> Dict:
        """Get scan history for device"""
        # Check if investigations table exists
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='investigations'
        """)

        if not cursor.fetchone():
            return {'scans': [], 'open_ports': [], 'services': []}

        # Get investigation history
        cursor.execute("""
            SELECT id, investigation_type, status, created_at, completed_at
            FROM investigations
            WHERE device_id = ?
            ORDER BY created_at DESC
            LIMIT 10
        """, (device_id,))

        scans = []
        for row in cursor.fetchall():
            scans.append({
                'id': row[0],
                'type': row[1],
                'status': row[2],
                'created': row[3],
                'completed': row[4]
            })

        return {
            'scans': scans,
            'open_ports': [],  # TODO: Parse from investigation results
            'services': []  # TODO: Parse from investigation results
        }

    def _get_behavioral_data(self, cursor, device_id: int) -> Dict:
        """Get behavioral patterns for device (NORMALIZED SCHEMA)"""
        device_dict = {}
        cursor.execute("SELECT * FROM v_devices_full WHERE id = ?", (device_id,))
        row = cursor.fetchone()
        if row:
            columns = [desc[0] for desc in cursor.description]
            device_dict = dict(zip(columns, row))

        return {
            'first_seen': device_dict.get('first_seen'),
            'last_seen': device_dict.get('last_seen'),
            'sighting_count': device_dict.get('scan_count', 0),
            'locations': [],  # TODO: Get from location_mappings
            'typical_hours': [],  # TODO: Analyze from sighting patterns
            'anomalies': []  # TODO: Detect unusual behavior
        }

    def _assess_threats(self, cursor, device_dict: Dict) -> Dict:
        """Assess potential threats for device"""
        threats = []
        risk_score = 0.0

        # Check for suspicious patterns
        if device_dict.get('classification') == 'unknown':
            threats.append({
                'type': 'unclassified_device',
                'severity': 'low',
                'description': 'Device has not been classified'
            })
            risk_score += 0.2

        # Check for blocked devices
        if device_dict.get('classification') == 'blocked':
            threats.append({
                'type': 'blocked_device',
                'severity': 'high',
                'description': 'Device is blocked but still active'
            })
            risk_score += 0.8

        # Check for locally administered MAC (spoofing?)
        mac = device_dict.get('mac', '')
        if mac and len(mac) >= 2:
            first_octet = int(mac.split(':')[0], 16)
            if first_octet & 0x02:  # Locally administered bit
                threats.append({
                    'type': 'locally_administered_mac',
                    'severity': 'medium',
                    'description': 'MAC address is locally administered (possible spoofing)'
                })
                risk_score += 0.3

        return {
            'threats': threats,
            'risk_score': min(risk_score, 1.0),
            'risk_level': 'high' if risk_score > 0.7 else 'medium' if risk_score > 0.3 else 'low'
        }

