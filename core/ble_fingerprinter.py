"""
BLE Fingerprinter - Persistent device identity across MAC randomization

Creates fingerprints from:
- Service UUIDs (most stable)
- Manufacturer ID + data pattern
- Apple Continuity protocol decoding
- Name pattern
- TX power presence
- Advertising characteristics

Usage:
    fp = BLEFingerprinter(db_path)
    fingerprint = fp.create_fingerprint(scan_data)
    match = fp.find_match(fingerprint)
"""

import hashlib
import json
import sqlite3
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

# Apple Continuity Protocol device types (byte at offset 0 after mfr ID)
APPLE_DEVICE_TYPES = {
    0x01: 'iCloud',
    0x02: 'iPhone',      # Handoff
    0x03: 'AirPrint',
    0x05: 'AirDrop',
    0x06: 'HomeKit',
    0x07: 'AirPods',     # Proximity pairing
    0x08: 'Siri',
    0x09: 'AirPlay',
    0x0a: 'iPhone',      # Device info
    0x0b: 'Watch',       # Apple Watch
    0x0c: 'Handoff',
    0x0d: 'WiFi',        # WiFi settings
    0x0e: 'Hotspot',
    0x0f: 'NearbyAction',
    0x10: 'iPhone',      # Nearby info
    0x12: 'FindMy',      # Find My / AirTag
    0x13: 'AirPods',     # AirPods
    0x14: 'AirPods',     # AirPods Pro
    0x19: 'MacBook',     # Mac nearby
}

# Apple device status indicators (secondary byte patterns)
APPLE_STATUS_HINTS = {
    0x07: {  # Proximity pairing
        0x01: 'AirPods',
        0x02: 'AirPods Pro',
        0x03: 'AirPods Max',
        0x04: 'AirPods 3',
        0x05: 'Beats Fit Pro',
        0x06: 'Beats Studio Buds',
        0x0a: 'AirPods Pro 2',
        0x0e: 'AirPods 4',
        0x0f: 'AirPods 4 ANC',
    }
}


class BLEFingerprinter:
    """Track BLE devices across MAC address randomization"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self._ensure_tables()
    
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _ensure_tables(self):
        """Create fingerprint tables if needed"""
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS ble_fingerprints (
                id INTEGER PRIMARY KEY,
                fingerprint_hash TEXT UNIQUE NOT NULL,
                services_hash TEXT,
                manufacturer_id INTEGER,
                mfr_data_prefix TEXT,
                name_pattern TEXT,
                has_tx_power BOOLEAN,
                device_id INTEGER REFERENCES devices(id),
                confidence REAL DEFAULT 0.5,
                seen_count INTEGER DEFAULT 1,
                first_seen DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_seen DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_mac TEXT,
                all_macs JSON DEFAULT '[]'
            );
            
            CREATE INDEX IF NOT EXISTS idx_ble_fp_hash ON ble_fingerprints(fingerprint_hash);
            CREATE INDEX IF NOT EXISTS idx_ble_fp_device ON ble_fingerprints(device_id);
        """)
        conn.commit()
        conn.close()
    
    def create_fingerprint(self, scan_data: Dict) -> Dict:
        """
        Create fingerprint from BLE scan data
        
        Args:
            scan_data: {
                'mac': 'AA:BB:CC:DD:EE:FF',
                'name': 'Device Name',
                'service_uuids': ['uuid1', 'uuid2'],
                'manufacturer_id': 76,  # Apple
                'manufacturer_data': bytes or hex string,
                'tx_power': -12,
                'rssi': -65
            }
        """
        # Extract stable components
        services = scan_data.get('service_uuids', []) or []
        services_hash = self._hash_services(services)

        mfr_id = scan_data.get('manufacturer_id') or scan_data.get('company_id')
        mfr_data = scan_data.get('manufacturer_data', b'')
        mfr_prefix = self._extract_mfr_prefix(mfr_data)

        name = scan_data.get('name', '')
        # Pass manufacturer data for Apple Continuity decoding
        name_pattern = self._extract_name_pattern(name, mfr_id, mfr_data)

        has_tx = scan_data.get('tx_power') is not None
        
        # Build composite hash
        fp_components = [
            services_hash or '',
            str(mfr_id or ''),
            mfr_prefix or '',
            name_pattern or '',
            '1' if has_tx else '0'
        ]
        fp_hash = hashlib.sha256('|'.join(fp_components).encode()).hexdigest()[:16]
        
        return {
            'fingerprint_hash': fp_hash,
            'services_hash': services_hash,
            'manufacturer_id': mfr_id,
            'mfr_data_prefix': mfr_prefix,
            'name_pattern': name_pattern,
            'has_tx_power': has_tx,
            'mac': scan_data.get('mac'),
            'raw_name': name
        }
    
    def _hash_services(self, services: List[str]) -> Optional[str]:
        """Hash sorted service UUIDs"""
        if not services:
            return None
        normalized = sorted([s.lower().replace('-', '') for s in services])
        return hashlib.md5(''.join(normalized).encode()).hexdigest()[:8]
    
    def _extract_mfr_prefix(self, data) -> Optional[str]:
        """Extract first 4 bytes of manufacturer data as hex"""
        if not data:
            return None
        if isinstance(data, str):
            return data[:8] if len(data) >= 8 else data
        if isinstance(data, (bytes, bytearray)):
            return data[:4].hex() if len(data) >= 4 else data.hex()
        return None

    def _decode_apple_device(self, mfr_data) -> Optional[str]:
        """
        Decode Apple Continuity protocol to identify device type

        Apple manufacturer data format:
        [type_byte][length][payload...]

        Returns device type string or None
        """
        if not mfr_data:
            return None

        # Convert to bytes if string
        if isinstance(mfr_data, str):
            try:
                data = bytes.fromhex(mfr_data.replace(' ', ''))
            except ValueError:
                return None
        else:
            data = bytes(mfr_data)

        if len(data) < 2:
            return None

        # First byte is continuity type
        msg_type = data[0]

        # Look up device type
        device_type = APPLE_DEVICE_TYPES.get(msg_type)

        if not device_type:
            return None

        # For proximity pairing (0x07), get specific model
        if msg_type == 0x07 and len(data) >= 3:
            model_hints = APPLE_STATUS_HINTS.get(0x07, {})
            model_byte = data[2] if len(data) > 2 else 0
            specific = model_hints.get(model_byte)
            if specific:
                return specific

        # For FindMy (0x12), could be AirTag or other tracker
        if msg_type == 0x12:
            return 'AirTag/FindMy'

        return device_type

    def _extract_name_pattern(self, name: str, mfr_id: int = None, mfr_data = None) -> Optional[str]:
        """Extract device type pattern from name or manufacturer data"""

        # For Apple devices, try to decode Continuity protocol first
        if mfr_id == 76:  # Apple
            apple_type = self._decode_apple_device(mfr_data)
            if apple_type:
                return apple_type

        if not name:
            # For Apple with no name, return generic but identifiable
            if mfr_id == 76:
                return 'Apple Device'
            return None

        # Remove random suffixes, keep type indicators
        patterns = [
            (r'iPhone.*', 'iPhone'),
            (r'iPad.*', 'iPad'),
            (r'MacBook.*', 'MacBook'),
            (r'Apple Watch.*', 'Watch'),
            (r'AirPods.*', 'AirPods'),
            (r".*'s AirPods.*", 'AirPods'),
            (r'Galaxy Watch.*', 'Galaxy Watch'),
            (r'Galaxy Buds.*', 'Galaxy Buds'),
            (r'Galaxy.*', 'Galaxy'),
            (r'Samsung.*', 'Samsung'),
            (r'Pixel.*', 'Pixel'),
            (r'JBL.*', 'JBL'),
            (r'Bose.*', 'Bose'),
            (r'Sony.*', 'Sony'),
            (r'Beats.*', 'Beats'),
            (r'Fitbit.*', 'Fitbit'),
            (r'Tile.*', 'Tile'),
            (r'Flipper.*', 'Flipper'),
            (r'Bruce.*', 'Bruce'),
        ]
        for regex, pattern in patterns:
            if re.match(regex, name, re.IGNORECASE):
                return pattern

        # Check if name looks like a randomized MAC (XX-XX-XX-X pattern)
        if re.match(r'^[0-9A-F]{2}[-:][0-9A-F]{2}[-:][0-9A-F]{2}', name, re.IGNORECASE):
            # This is a MAC-like name, try to infer from manufacturer
            if mfr_id == 76:
                return 'Apple Device'
            elif mfr_id == 117:
                return 'Samsung Device'
            elif mfr_id == 6:
                return 'Microsoft Device'
            return None

        # Return first word if no pattern match (but not if too short)
        first_word = name.split()[0][:12] if name else None
        if first_word and len(first_word) >= 3:
            return first_word
        return None
    
    def find_match(self, fingerprint: Dict, threshold: float = 0.6) -> Optional[Dict]:
        """Find existing fingerprint match"""
        conn = self._get_conn()
        
        # Exact hash match first
        cursor = conn.execute(
            "SELECT * FROM ble_fingerprints WHERE fingerprint_hash = ?",
            (fingerprint['fingerprint_hash'],)
        )
        exact = cursor.fetchone()
        if exact:
            conn.close()
            return dict(exact)
        
        # Fuzzy match on components
        cursor = conn.execute("""
            SELECT *, 
                (CASE WHEN services_hash = ? THEN 0.4 ELSE 0 END +
                 CASE WHEN manufacturer_id = ? THEN 0.3 ELSE 0 END +
                 CASE WHEN name_pattern = ? THEN 0.2 ELSE 0 END +
                 CASE WHEN mfr_data_prefix = ? THEN 0.1 ELSE 0 END) as score
            FROM ble_fingerprints
            WHERE score >= ?
            ORDER BY score DESC
            LIMIT 1
        """, (
            fingerprint.get('services_hash'),
            fingerprint.get('manufacturer_id'),
            fingerprint.get('name_pattern'),
            fingerprint.get('mfr_data_prefix'),
            threshold
        ))
        
        match = cursor.fetchone()
        conn.close()
        return dict(match) if match else None

    def store_fingerprint(self, fingerprint: Dict, device_id: int = None) -> int:
        """Store or update a fingerprint, return fingerprint ID"""
        conn = self._get_conn()
        mac = fingerprint.get('mac')

        # Check if exists
        existing = self.find_match(fingerprint)

        if existing:
            # Update existing
            macs = json.loads(existing.get('all_macs', '[]'))
            if mac and mac not in macs:
                macs.append(mac)

            conn.execute("""
                UPDATE ble_fingerprints SET
                    seen_count = seen_count + 1,
                    last_seen = CURRENT_TIMESTAMP,
                    last_mac = ?,
                    all_macs = ?,
                    confidence = MIN(0.95, confidence + 0.02),
                    device_id = COALESCE(device_id, ?)
                WHERE id = ?
            """, (mac, json.dumps(macs), device_id, existing['id']))
            conn.commit()
            fp_id = existing['id']
        else:
            # Insert new
            cursor = conn.execute("""
                INSERT INTO ble_fingerprints
                (fingerprint_hash, services_hash, manufacturer_id, mfr_data_prefix,
                 name_pattern, has_tx_power, device_id, last_mac, all_macs)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                fingerprint['fingerprint_hash'],
                fingerprint.get('services_hash'),
                fingerprint.get('manufacturer_id'),
                fingerprint.get('mfr_data_prefix'),
                fingerprint.get('name_pattern'),
                fingerprint.get('has_tx_power', False),
                device_id,
                mac,
                json.dumps([mac]) if mac else '[]'
            ))
            conn.commit()
            fp_id = cursor.lastrowid

        conn.close()
        return fp_id

    def link_to_device(self, fingerprint_hash: str, device_id: int) -> bool:
        """Link a fingerprint to a device"""
        conn = self._get_conn()
        cursor = conn.execute("""
            UPDATE ble_fingerprints
            SET device_id = ?, confidence = MIN(0.95, confidence + 0.1)
            WHERE fingerprint_hash = ?
        """, (device_id, fingerprint_hash))
        affected = cursor.rowcount
        conn.commit()
        conn.close()
        return affected > 0

    def get_device_fingerprints(self, device_id: int) -> List[Dict]:
        """Get all fingerprints for a device"""
        conn = self._get_conn()
        cursor = conn.execute(
            "SELECT * FROM ble_fingerprints WHERE device_id = ?",
            (device_id,)
        )
        results = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return results

    def identify_device(self, scan_data: Dict) -> Optional[int]:
        """
        Main entry point: scan data → device_id (if known)

        Returns device_id if fingerprint matches known device, else None
        """
        fp = self.create_fingerprint(scan_data)
        match = self.find_match(fp)

        if match and match.get('device_id'):
            # Update stats
            self.store_fingerprint(fp, match['device_id'])
            return match['device_id']

        # Store unknown fingerprint for later linking
        self.store_fingerprint(fp)
        return None

