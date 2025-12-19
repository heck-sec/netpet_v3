#!/usr/bin/env python3
"""
NetPet DHCP Monitor - Passive DHCP Fingerprinting
Captures DHCP packets and extracts fingerprints for device classification
"""

import sys
import sqlite3
import subprocess
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, List
from scapy.all import sniff, DHCP, BOOTP, Ether
from scapy.layers.dhcp import DHCPOptions

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('dhcp_monitor')

# Paths
DB_PATH = "/opt/netpet/db/grimoire.db"
DHCP_FP_PATH = "/opt/netpet/data/dhcp/dhcp_fingerprints.conf"


class DHCPMonitor:
    """Passive DHCP packet monitor for device fingerprinting"""
    
    def __init__(self, interface: str = "wlan0", db_path: str = DB_PATH):
        self.interface = interface
        self.db_path = db_path
        self.fingerprint_db = self._load_fingerprint_db()
        logger.info(f"DHCP Monitor initialized on {interface}")
        logger.info(f"Loaded {len(self.fingerprint_db)} DHCP fingerprints")
    
    def _load_fingerprint_db(self) -> Dict:
        """Load DHCP fingerprint database"""
        fingerprints = {}

        if not Path(DHCP_FP_PATH).exists():
            logger.warning(f"DHCP fingerprint database not found: {DHCP_FP_PATH}")
            return fingerprints

        try:
            # Manual parsing because ConfigParser doesn't handle <<EOT format well
            with open(DHCP_FP_PATH, 'r') as f:
                lines = f.readlines()

            current_section = None
            current_key = None
            multiline_value = []
            in_multiline = False

            for line in lines:
                line = line.rstrip('\n')

                # Skip comments and empty lines
                if line.startswith('#') or not line.strip():
                    continue

                # Section header [os 123]
                if line.startswith('[os '):
                    # Save previous section
                    if current_section and 'fingerprints' in current_section:
                        os_id = current_section['id']
                        fingerprints[os_id] = current_section

                    # Start new section
                    os_id = line.split()[1].rstrip(']')
                    current_section = {
                        'id': os_id,
                        'description': 'Unknown',
                        'fingerprints': [],
                        'vendor_id': ''
                    }
                    in_multiline = False
                    continue

                if not current_section:
                    continue

                # Handle multiline values (<<EOT format)
                if '<<EOT' in line:
                    current_key = line.split('=')[0].strip()
                    in_multiline = True
                    multiline_value = []
                    continue

                if in_multiline:
                    if line.strip() == 'EOT':
                        # End of multiline value
                        if current_key == 'fingerprints':
                            current_section['fingerprints'] = [v.strip() for v in multiline_value if v.strip()]
                        elif current_key == 'vendor_id':
                            current_section['vendor_id'] = '\n'.join(multiline_value)
                        in_multiline = False
                        multiline_value = []
                    else:
                        multiline_value.append(line.strip())
                    continue

                # Regular key=value
                if '=' in line:
                    key, value = line.split('=', 1)
                    key = key.strip()
                    value = value.strip()

                    if key == 'description':
                        current_section['description'] = value

            # Save last section
            if current_section and 'fingerprints' in current_section:
                os_id = current_section['id']
                fingerprints[os_id] = current_section

            logger.info(f"Loaded {len(fingerprints)} OS fingerprints")
        except Exception as e:
            logger.error(f"Failed to load DHCP fingerprints: {e}")
            import traceback
            logger.error(traceback.format_exc())

        return fingerprints
    
    def _extract_dhcp_options(self, packet) -> Optional[Dict]:
        """Extract DHCP options from packet"""
        if not packet.haslayer(DHCP):
            return None
        
        try:
            mac = packet[Ether].src.upper()
            dhcp_options = {}
            option_list = []
            vendor_id = None
            hostname = None
            
            # Extract DHCP options
            for opt in packet[DHCP].options:
                if isinstance(opt, tuple) and len(opt) >= 2:
                    opt_name, opt_value = opt[0], opt[1]
                    
                    # Option 55: Parameter Request List (the fingerprint!)
                    if opt_name == 'param_req_list':
                        option_list = [str(x) for x in opt_value]
                    
                    # Option 60: Vendor Class Identifier
                    elif opt_name == 'vendor_class_id':
                        vendor_id = opt_value.decode() if isinstance(opt_value, bytes) else str(opt_value)
                    
                    # Option 12: Hostname
                    elif opt_name == 'hostname':
                        hostname = opt_value.decode() if isinstance(opt_value, bytes) else str(opt_value)
            
            if not option_list:
                return None
            
            # Create fingerprint string (comma-separated option numbers)
            fingerprint = ','.join(option_list)
            
            return {
                'mac': mac,
                'fingerprint': fingerprint,
                'vendor_id': vendor_id,
                'hostname': hostname,
                'timestamp': datetime.now().isoformat()
            }
        
        except Exception as e:
            logger.error(f"Error extracting DHCP options: {e}")
            return None
    
    def _match_fingerprint(self, fingerprint: str, vendor_id: str = None) -> Optional[Dict]:
        """Match DHCP fingerprint against database"""
        best_match = None
        best_score = 0
        
        for os_id, fp_data in self.fingerprint_db.items():
            # Check vendor ID first (if available)
            if vendor_id and fp_data.get('vendor_id'):
                db_vendors = [v.strip() for v in fp_data['vendor_id'].split('\n') if v.strip()]
                if any(vendor_id.lower() in v.lower() for v in db_vendors):
                    # Vendor match gives high confidence
                    return {
                        'os_id': os_id,
                        'description': fp_data['description'],
                        'confidence': 0.9,
                        'match_type': 'vendor_id'
                    }
            
            # Check fingerprint match
            for db_fp in fp_data['fingerprints']:
                if fingerprint == db_fp:
                    # Exact match
                    return {
                        'os_id': os_id,
                        'description': fp_data['description'],
                        'confidence': 0.95,
                        'match_type': 'exact_fingerprint'
                    }
                
                # Partial match (calculate similarity)
                fp_set = set(fingerprint.split(','))
                db_set = set(db_fp.split(','))
                similarity = len(fp_set & db_set) / max(len(fp_set), len(db_set))
                
                if similarity > best_score and similarity > 0.7:
                    best_score = similarity
                    best_match = {
                        'os_id': os_id,
                        'description': fp_data['description'],
                        'confidence': similarity * 0.8,  # Reduce confidence for partial match
                        'match_type': 'partial_fingerprint'
                    }
        
        return best_match

    def _store_dhcp_fingerprint(self, dhcp_data: Dict, match: Optional[Dict]):
        """Store DHCP fingerprint in database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Create table if not exists
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS dhcp_fingerprints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mac TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    vendor_id TEXT,
                    hostname TEXT,
                    os_match TEXT,
                    os_description TEXT,
                    confidence REAL,
                    match_type TEXT,
                    captured_at TEXT NOT NULL,
                    UNIQUE(mac, fingerprint)
                )
            """)

            # Insert or update
            cursor.execute("""
                INSERT OR REPLACE INTO dhcp_fingerprints
                (mac, fingerprint, vendor_id, hostname, os_match, os_description,
                 confidence, match_type, captured_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                dhcp_data['mac'],
                dhcp_data['fingerprint'],
                dhcp_data.get('vendor_id'),
                dhcp_data.get('hostname'),
                match['os_id'] if match else None,
                match['description'] if match else None,
                match['confidence'] if match else 0.0,
                match['match_type'] if match else None,
                dhcp_data['timestamp']
            ))

            conn.commit()
            conn.close()

            logger.info(f"Stored DHCP fingerprint for {dhcp_data['mac']}")

            if match:
                logger.info(f"  → Matched: {match['description']} (confidence: {match['confidence']:.2f})")

                # Link to device registry and update classification
                self._link_to_device_registry(dhcp_data['mac'], match)

        except Exception as e:
            logger.error(f"Failed to store DHCP fingerprint: {e}")

    def _link_to_device_registry(self, mac: str, dhcp_match: Dict):
        """
        Link DHCP fingerprint to device registry and trigger confidence recalculation
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Find device by MAC (NORMALIZED SCHEMA - use v_devices_full)
            cursor.execute("""
                SELECT id as device_id, vendor, hostname, device_type as classification
                FROM v_devices_full
                WHERE UPPER(mac) = UPPER(?)
            """, (mac.upper(),))

            device = cursor.fetchone()

            if device:
                device_id, vendor, hostname, current_classification = device

                # TEMPORARILY DISABLED: device_history and confidence_evolution writes
                # These cause "database is locked" errors when DHCP monitor runs
                # concurrently with investigations and stance scanner.
                # TODO: Re-enable with async/queue-based writer once core system is stable.

                # # Store in device_history
                # cursor.execute("""
                #     INSERT INTO device_history
                #     (device_id, mac, device_type, confidence, dhcp_os, dhcp_confidence,
                #      vendor, hostname, evidence_signals, recorded_at, last_confirmed)
                #     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                # """, (
                #     device_id,
                #     mac.upper(),
                #     current_classification,
                #     dhcp_match['confidence'],
                #     dhcp_match['description'],
                #     dhcp_match['confidence'],
                #     vendor,
                #     hostname,
                #     '["dhcp_fingerprint"]',
                #     datetime.now().isoformat(),
                #     datetime.now().isoformat()
                # ))

                # # Store in confidence_evolution
                # cursor.execute("""
                #     INSERT INTO confidence_evolution
                #     (device_id, mac, confidence, device_type, trigger_event, evidence_count, recorded_at)
                #     VALUES (?, ?, ?, ?, ?, ?, ?)
                # """, (
                #     device_id,
                #     mac.upper(),
                #     dhcp_match['confidence'],
                #     current_classification,
                #     'dhcp_capture',
                #     1,
                #     datetime.now().isoformat()
                # ))

                # conn.commit()
                logger.info(f"  → Linked to device {device_id} in registry")
            else:
                logger.debug(f"  → Device {mac} not yet in registry (will link on next scan)")

            conn.close()

        except Exception as e:
            logger.error(f"Failed to link DHCP to device registry: {e}")

    def _process_packet(self, packet):
        """Process captured DHCP packet"""
        # Only process DHCP Request/Discover packets
        if packet.haslayer(DHCP):
            dhcp_type = None
            for opt in packet[DHCP].options:
                if isinstance(opt, tuple) and opt[0] == 'message-type':
                    dhcp_type = opt[1]
                    break

            # Type 1 = DHCP Discover, Type 3 = DHCP Request
            if dhcp_type in [1, 3]:
                dhcp_data = self._extract_dhcp_options(packet)

                if dhcp_data:
                    logger.info(f"📡 DHCP packet from {dhcp_data['mac']}")
                    logger.debug(f"   Fingerprint: {dhcp_data['fingerprint']}")

                    # Match against database
                    match = self._match_fingerprint(
                        dhcp_data['fingerprint'],
                        dhcp_data.get('vendor_id')
                    )

                    # Store in database
                    self._store_dhcp_fingerprint(dhcp_data, match)

    def start_monitoring(self, packet_count: int = 0):
        """
        Start passive DHCP monitoring

        Args:
            packet_count: Number of packets to capture (0 = infinite)
        """
        logger.info(f"🔍 Starting DHCP monitoring on {self.interface}")
        logger.info("   Listening for DHCP Discover/Request packets...")

        try:
            # Capture DHCP packets (UDP ports 67/68)
            sniff(
                iface=self.interface,
                filter="udp port 67 or udp port 68",
                prn=self._process_packet,
                store=False,
                count=packet_count
            )
        except KeyboardInterrupt:
            logger.info("DHCP monitoring stopped by user")
        except Exception as e:
            logger.error(f"DHCP monitoring error: {e}")


def main():
    """Main entry point"""
    import argparse

    parser = argparse.ArgumentParser(description='NetPet DHCP Monitor')
    parser.add_argument('-i', '--interface', default='wlan0', help='Network interface')
    parser.add_argument('-c', '--count', type=int, default=0, help='Packet count (0=infinite)')
    parser.add_argument('-d', '--debug', action='store_true', help='Debug logging')

    args = parser.parse_args()

    if args.debug:
        logger.setLevel(logging.DEBUG)

    monitor = DHCPMonitor(interface=args.interface)
    monitor.start_monitoring(packet_count=args.count)


if __name__ == '__main__':
    main()


