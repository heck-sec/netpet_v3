"""
Device Resolver - Smart device identity resolution

When a new MAC is seen:
1. Check device_identifiers for exact match
2. If not found, fuzzy match using multiple signals
3. If confident, link new MAC to existing device
4. If no match, create new device

This is the SINGLE entry point for device identification.
All scanners should use this instead of direct DB writes.
"""
import sqlite3
import logging
from typing import Optional, Dict, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

# Confidence weights for matching signals
MATCH_WEIGHTS = {
    'exact_mac': 1.0,           # Exact MAC match in identifiers
    'same_ip': 0.3,             # Same IP address
    'same_vendor': 0.15,        # Same OUI vendor
    'same_hostname': 0.4,       # Same hostname from DHCP
    'dhcp_fingerprint': 0.5,    # Same DHCP fingerprint
    'same_protocol': 0.1,       # Same protocol (WiFi/BLE)
}

CONFIDENCE_THRESHOLD = 0.7  # Need 70% confidence to auto-link


class DeviceResolver:
    """Resolves device identity from various signals"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
    
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def resolve(self, mac: str, ip: str = None, hostname: str = None, 
                vendor: str = None, protocol: str = None, 
                dhcp_fingerprint: str = None, profile_id: int = 2) -> Tuple[int, bool]:
        """
        Resolve a device from observed signals.
        
        Returns:
            (device_id, is_new) - device_id and whether it was newly created
        """
        mac = mac.upper().strip()
        
        # Step 1: Check for exact MAC match in device_identifiers
        device_id = self._find_by_identifier('mac', mac)
        if device_id:
            self._update_sighting(device_id, mac)
            return device_id, False
        
        # Step 2: Check main devices table (legacy)
        device_id = self._find_by_mac_legacy(mac)
        if device_id:
            # Found in legacy, ensure it's in identifiers too
            self._add_identifier(device_id, 'mac', mac, 1.0, 'legacy_migration')
            self._update_sighting(device_id, mac)
            return device_id, False
        
        # Step 3: Fuzzy match using multiple signals
        match_result = self._fuzzy_match(mac, ip, hostname, vendor, protocol, dhcp_fingerprint)
        if match_result:
            device_id, confidence = match_result
            if confidence >= CONFIDENCE_THRESHOLD:
                # Link this new MAC to existing device
                self._add_identifier(device_id, 'mac', mac, confidence, 'fuzzy_match')
                logger.info(f"Linked new MAC {mac} to device {device_id} (confidence: {confidence:.2f})")
                self._update_sighting(device_id, mac)
                return device_id, False
        
        # Step 4: No match - create new device
        device_id = self._create_device(mac, ip, vendor, protocol, profile_id)
        self._add_identifier(device_id, 'mac', mac, 1.0, 'new_device')
        if ip:
            self._add_identifier(device_id, 'ip', ip, 0.8, 'new_device')
        if hostname and hostname.lower() != 'unknown':
            self._add_identifier(device_id, 'hostname', hostname, 0.9, 'new_device')
        
        logger.info(f"Created new device {device_id} for MAC {mac}")
        return device_id, True
    
    def _find_by_identifier(self, id_type: str, value: str) -> Optional[int]:
        """Find device by identifier"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT device_id FROM device_identifiers 
            WHERE identifier_type = ? AND UPPER(identifier_value) = UPPER(?)
        """, (id_type, value))
        row = cursor.fetchone()
        conn.close()
        return row['device_id'] if row else None
    
    def _find_by_mac_legacy(self, mac: str) -> Optional[int]:
        """Find device by MAC in main devices table"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM devices WHERE UPPER(mac) = UPPER(?)", (mac,))
        row = cursor.fetchone()
        conn.close()
        return row['id'] if row else None

    def _fuzzy_match(self, mac: str, ip: str, hostname: str,
                     vendor: str, protocol: str, dhcp_fp: str) -> Optional[Tuple[int, float]]:
        """
        Try to match this device to an existing one using multiple signals.
        Returns (device_id, confidence) or None
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        candidates = {}  # device_id -> score

        # Check IP match (strong signal if same IP recently)
        if ip:
            cursor.execute("""
                SELECT device_id, last_seen FROM device_identifiers
                WHERE identifier_type = 'ip' AND identifier_value = ?
                AND last_seen > datetime('now', '-1 hour')
            """, (ip,))
            for row in cursor.fetchall():
                dev_id = row['device_id']
                candidates[dev_id] = candidates.get(dev_id, 0) + MATCH_WEIGHTS['same_ip']

        # Check hostname match
        if hostname and hostname.lower() != 'unknown':
            cursor.execute("""
                SELECT device_id FROM device_identifiers
                WHERE identifier_type = 'hostname' AND LOWER(identifier_value) = LOWER(?)
            """, (hostname,))
            for row in cursor.fetchall():
                dev_id = row['device_id']
                candidates[dev_id] = candidates.get(dev_id, 0) + MATCH_WEIGHTS['same_hostname']

        # Check vendor match (weak signal)
        if vendor:
            cursor.execute("""
                SELECT id FROM devices WHERE vendor = ? AND protocol = ?
            """, (vendor, protocol))
            for row in cursor.fetchall():
                dev_id = row['id']
                candidates[dev_id] = candidates.get(dev_id, 0) + MATCH_WEIGHTS['same_vendor']

        # Check DHCP fingerprint match (strong signal)
        if dhcp_fp:
            cursor.execute("""
                SELECT device_id FROM dhcp_fingerprints
                WHERE fingerprint = ? AND device_id IS NOT NULL
            """, (dhcp_fp,))
            for row in cursor.fetchall():
                dev_id = row['device_id']
                candidates[dev_id] = candidates.get(dev_id, 0) + MATCH_WEIGHTS['dhcp_fingerprint']

        conn.close()

        if not candidates:
            return None

        # Return best match
        best_id = max(candidates, key=candidates.get)
        best_score = candidates[best_id]

        return (best_id, best_score) if best_score >= 0.3 else None

    def _add_identifier(self, device_id: int, id_type: str, value: str,
                        confidence: float, method: str):
        """Add or update a device identifier"""
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO device_identifiers
            (device_id, identifier_type, identifier_value, confidence, link_method, first_seen, last_seen, seen_count)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)
            ON CONFLICT(identifier_type, identifier_value) DO UPDATE SET
                last_seen = CURRENT_TIMESTAMP,
                seen_count = seen_count + 1
        """, (device_id, id_type, value.upper() if id_type == 'mac' else value, confidence, method))

        conn.commit()
        conn.close()

    def _update_sighting(self, device_id: int, mac: str):
        """Update device last_seen timestamp"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE devices SET last_seen = CURRENT_TIMESTAMP WHERE id = ?
        """, (device_id,))
        conn.commit()
        conn.close()

    def _create_device(self, mac: str, ip: str, vendor: str,
                       protocol: str, profile_id: int) -> int:
        """Create a new device"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Generate UID from last 4 of MAC
        uid = mac.replace(':', '')[-4:].upper()

        cursor.execute("""
            INSERT INTO devices (mac, ip, vendor, uid, protocol, profile_id, first_seen, last_seen)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """, (mac, ip, vendor, uid, protocol, profile_id))

        device_id = cursor.lastrowid

        # Also add to profile_devices
        cursor.execute("""
            INSERT OR IGNORE INTO profile_devices (profile_id, device_id, relationship, confidence, linked_by)
            VALUES (?, ?, 'monitored', 0.5, 'device_resolver')
        """, (profile_id, device_id))

        conn.commit()
        conn.close()

        return device_id


# Singleton instance
_resolver = None

def get_resolver(db_path: str = "/opt/netpet/db/grimoire.db") -> DeviceResolver:
    """Get or create the device resolver singleton"""
    global _resolver
    if _resolver is None:
        _resolver = DeviceResolver(db_path)
    return _resolver

def resolve_device(mac: str, **kwargs) -> Tuple[int, bool]:
    """
    Convenience function to resolve a device.

    Usage:
        device_id, is_new = resolve_device(
            mac='AA:BB:CC:DD:EE:FF',
            ip='192.168.1.100',
            hostname='iPhone',
            vendor='Apple',
            protocol='WiFi'
        )
    """
    return get_resolver().resolve(mac, **kwargs)

