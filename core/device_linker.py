"""
NetPet Device Linking System

Automatically detects when multiple MACs/IPs belong to the same logical device.
Handles iOS Private MAC rotation, multi-interface devices, etc.
"""

import sqlite3
import re
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Tuple
from pathlib import Path


class DeviceLinker:
    """Automatic device identifier linking"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def process_new_mac(self, mac: str, vendor: str, hostname: str,
                       location: str, ip: str = None) -> Dict:
        """
        Process newly seen MAC address with intelligent auto-linking

        CRITICAL: This is the main entry point for MAC rotation handling

        Returns:
            dict with:
                - device_id: ID of device (existing or newly created)
                - action: 'existing' | 'auto_linked' | 'needs_confirmation' | 'new_device'
                - confidence: 0.0-1.0 (if auto_linked or needs_confirmation)
                - candidate: dict with device info (if needs_confirmation)
        """
        conn = self.get_connection()

        try:
            # Check if MAC already exists in device_identifiers
            cursor = conn.execute("""
                SELECT device_id FROM device_identifiers
                WHERE identifier_type = 'mac' AND identifier_value = ?
            """, (mac,))

            existing = cursor.fetchone()

            if existing:
                # Update last_seen
                conn.execute("""
                    UPDATE device_identifiers
                    SET last_seen = CURRENT_TIMESTAMP, seen_count = seen_count + 1
                    WHERE identifier_type = 'mac' AND identifier_value = ?
                """, (mac,))
                conn.commit()
                return {
                    'device_id': existing['device_id'],
                    'action': 'existing',
                    'confidence': 1.0
                }

            # New MAC - try to link to existing device
            candidates = self._find_link_candidates(mac, vendor, hostname, location)

            if candidates:
                best_match = candidates[0]
                device_id = best_match['device_id']
                confidence = best_match['confidence']
                method = best_match['method']

                # AUTO-LINK: High confidence (90%+)
                if confidence >= 0.90:
                    self._link_identifier(device_id, 'mac', mac, confidence, method)
                    conn.commit()

                    # Log auto-link event
                    self._log_auto_link(device_id, mac, confidence, best_match['signals'])

                    return {
                        'device_id': device_id,
                        'action': 'auto_linked',
                        'confidence': confidence,
                        'uid': best_match['uid'],
                        'hostname': best_match['hostname'],
                        'signals': best_match['signals']
                    }

                # ASK USER: Medium confidence (70-89%)
                elif confidence >= 0.70:
                    return {
                        'device_id': None,
                        'action': 'needs_confirmation',
                        'confidence': confidence,
                        'candidate': best_match,
                        'new_mac': mac
                    }

                # LOW CONFIDENCE: Suggest but don't auto-link (50-69%)
                elif confidence >= 0.50:
                    # Create new device but log suggestion
                    device_id = self._create_device(vendor, hostname, location)
                    self._link_identifier(device_id, 'mac', mac, 1.0, 'new_device')
                    conn.commit()

                    return {
                        'device_id': device_id,
                        'action': 'new_device',
                        'confidence': 0.0,
                        'suggestion': best_match  # Include suggestion for user
                    }

            # No match - create new device
            device_id = self._create_device(vendor, hostname, location)
            self._link_identifier(device_id, 'mac', mac, 1.0, 'new_device')
            conn.commit()

            return {
                'device_id': device_id,
                'action': 'new_device',
                'confidence': 0.0
            }

        finally:
            conn.close()

    def _log_auto_link(self, device_id: int, new_mac: str, confidence: float, signals: List[str]):
        """Log automatic MAC linking for audit trail (NORMALIZED SCHEMA)"""
        conn = self.get_connection()

        try:
            # Get device info (JOIN with metadata for hostname)
            cursor = conn.execute("""
                SELECT d.uid, d.vendor, COALESCE(m.hostname, m.custom_name, 'unknown') as hostname
                FROM devices d
                LEFT JOIN device_details m ON d.id = m.device_id
                WHERE d.id = ?
            """, (device_id,))
            device = cursor.fetchone()

            if device:
                # Log to trust_events
                conn.execute("""
                    INSERT INTO trust_events (device_id, event_type, reason, performed_by)
                    VALUES (?, 'auto_linked', ?, 'system')
                """, (device_id, f"Auto-linked MAC {new_mac} (confidence: {confidence:.0%}, signals: {', '.join(signals)})"))

                conn.commit()

                print(f"🔗 Auto-linked {new_mac} to device {device['uid']} ({device['vendor']} {device['hostname']}) - Confidence: {confidence:.0%}")

        finally:
            conn.close()
    
    def _find_link_candidates(self, mac: str, vendor: str, hostname: str,
                              location: str) -> List[Dict]:
        """
        Find candidate devices that this MAC might belong to

        CRITICAL: This MUST work flawlessly for iOS MAC rotation

        Confidence Scoring:
        - 90-100%: Auto-link silently (high confidence)
        - 70-89%:  Ask user via Telegram (medium confidence)
        - 50-69%:  Suggest but require manual /link (low confidence)
        - <50%:    Don't suggest (too uncertain)

        Returns:
            List of candidates sorted by confidence (highest first)
        """
        conn = self.get_connection()
        candidates = []

        try:
            # SIGNAL 1: Same vendor + hostname pattern + temporal correlation
            # This is the PRIMARY signal for iOS MAC rotation (NORMALIZED SCHEMA)
            if vendor and hostname and hostname != 'unknown':
                hostname_pattern = self._extract_hostname_pattern(hostname)

                cursor = conn.execute("""
                    SELECT DISTINCT d.id as device_id, d.uid, d.vendor,
                           COALESCE(m.hostname, m.custom_name, 'unknown') as hostname,
                           d.last_seen, dt.trust_status, d.is_presence_indicator,
                           d.ip, m.location
                    FROM devices d
                    LEFT JOIN device_details m ON d.id = m.device_id
                    LEFT JOIN device_trust dt ON d.id = dt.device_id
                    WHERE d.vendor = ?
                    AND (m.hostname LIKE ? OR m.custom_name LIKE ?)
                    AND d.id NOT IN (
                        SELECT device_id FROM device_identifiers
                        WHERE identifier_type = 'mac' AND identifier_value = ?
                    )
                    ORDER BY d.last_seen DESC
                    LIMIT 5
                """, (vendor, f"{hostname_pattern}%", f"{hostname_pattern}%", mac))

                for row in cursor.fetchall():
                    confidence = 0.0
                    signals = []

                    # Base confidence: Same vendor + hostname pattern
                    confidence += 0.50
                    signals.append(f"vendor={vendor}")
                    signals.append(f"hostname~{hostname_pattern}")

                    # Temporal correlation (CRITICAL for MAC rotation)
                    last_seen = datetime.fromisoformat(row['last_seen'])
                    time_diff = (datetime.now() - last_seen).total_seconds()

                    if time_diff < 3600:  # 1 hour - VERY recent
                        confidence += 0.30
                        signals.append("offline<1h")
                    elif time_diff < 86400:  # 24 hours
                        confidence += 0.25
                        signals.append("offline<24h")
                    elif time_diff < 604800:  # 1 week
                        confidence += 0.15
                        signals.append("offline<1w")
                    elif time_diff < 1209600:  # 2 weeks (iOS rotation window)
                        confidence += 0.10
                        signals.append("offline<2w")

                    # Location match (same network)
                    if location and row['location'] == location:
                        confidence += 0.10
                        signals.append(f"location={location}")

                    # IP address similarity (same subnet)
                    if row['ip'] and self._same_subnet(row['ip'], location):
                        confidence += 0.05
                        signals.append("same_subnet")

                    # Trust status boost (trusted devices more likely to be same)
                    if row['trust_status'] == 'trusted':
                        confidence += 0.05
                        signals.append("trusted_device")

                    # Presence indicator boost (your personal devices)
                    if row['is_presence_indicator']:
                        confidence += 0.05
                        signals.append("presence_device")

                    # Only add if confidence meets minimum threshold
                    if confidence >= 0.50:
                        candidates.append({
                            'device_id': row['device_id'],
                            'uid': row['uid'],
                            'hostname': row['hostname'],
                            'confidence': min(confidence, 1.0),  # Cap at 100%
                            'method': 'auto_vendor_hostname_temporal',
                            'signals': signals,
                            'reason': f"Same vendor + hostname pattern + temporal ({', '.join(signals)})"
                        })

            # SIGNAL 2: Same vendor + location + temporal (no hostname) (NORMALIZED SCHEMA)
            # Fallback for devices with "unknown" hostname
            if vendor and location and location != 'unknown' and (not hostname or hostname == 'unknown'):
                cursor = conn.execute("""
                    SELECT DISTINCT d.id as device_id, d.uid, d.vendor, m.location,
                           d.last_seen, dt.trust_status, d.is_presence_indicator
                    FROM devices d
                    LEFT JOIN device_details m ON d.id = m.device_id
                    LEFT JOIN device_trust dt ON d.id = dt.device_id
                    WHERE d.vendor = ?
                    AND m.location = ?
                    AND datetime(d.last_seen) > datetime('now', '-14 days')
                    AND (m.hostname IS NULL OR m.hostname = 'unknown')
                    AND d.id NOT IN (
                        SELECT device_id FROM device_identifiers
                        WHERE identifier_type = 'mac' AND identifier_value = ?
                    )
                    ORDER BY d.last_seen DESC
                    LIMIT 3
                """, (vendor, location, mac))

                for row in cursor.fetchall():
                    confidence = 0.0
                    signals = []

                    # Base: Same vendor + location
                    confidence += 0.40
                    signals.append(f"vendor={vendor}")
                    signals.append(f"location={location}")

                    # Temporal correlation
                    last_seen = datetime.fromisoformat(row['last_seen'])
                    time_diff = (datetime.now() - last_seen).total_seconds()

                    if time_diff < 3600:
                        confidence += 0.25
                        signals.append("offline<1h")
                    elif time_diff < 86400:
                        confidence += 0.20
                        signals.append("offline<24h")
                    elif time_diff < 604800:
                        confidence += 0.10
                        signals.append("offline<1w")

                    # Trust/presence boosts
                    if row['trust_status'] == 'trusted':
                        confidence += 0.10
                        signals.append("trusted")
                    if row['is_presence_indicator']:
                        confidence += 0.10
                        signals.append("presence")

                    if confidence >= 0.50:
                        candidates.append({
                            'device_id': row['device_id'],
                            'uid': row['uid'],
                            'hostname': 'unknown',
                            'confidence': min(confidence, 1.0),
                            'method': 'auto_vendor_location_temporal',
                            'signals': signals,
                            'reason': f"Same vendor + location + temporal ({', '.join(signals)})"
                        })

            # Sort by confidence (highest first)
            candidates.sort(key=lambda x: x['confidence'], reverse=True)

            # Remove duplicates (keep highest confidence)
            seen_devices = set()
            unique_candidates = []
            for candidate in candidates:
                if candidate['device_id'] not in seen_devices:
                    seen_devices.add(candidate['device_id'])
                    unique_candidates.append(candidate)

            return unique_candidates

        finally:
            conn.close()

    def _same_subnet(self, ip1: str, ip2: str) -> bool:
        """Check if two IPs are in same /24 subnet"""
        try:
            parts1 = ip1.split('.')[:3]
            parts2 = ip2.split('.')[:3]
            return parts1 == parts2
        except:
            return False
    
    def _extract_hostname_pattern(self, hostname: str) -> str:
        """
        Extract pattern from hostname
        
        Examples:
            iPhone-14-Andrew-Private → iPhone-14-Andrew
            MacBook-Pro-ABC123 → MacBook-Pro
        """
        # Remove common suffixes
        hostname = re.sub(r'-(Private|Local|[0-9A-F]{6})$', '', hostname, flags=re.IGNORECASE)
        
        # Keep base pattern
        parts = hostname.split('-')
        if len(parts) >= 2:
            return '-'.join(parts[:2])
        
        return hostname
    
    def _device_recently_offline(self, device_id: int, hours: int = 48) -> bool:
        """Check if device's MACs have gone offline recently"""
        conn = self.get_connection()
        
        try:
            cursor = conn.execute("""
                SELECT MAX(last_seen) as last_seen
                FROM device_identifiers
                WHERE device_id = ? AND identifier_type = 'mac'
            """, (device_id,))
            
            row = cursor.fetchone()
            if not row or not row['last_seen']:
                return False
            
            last_seen = datetime.fromisoformat(row['last_seen'])
            time_diff = (datetime.now() - last_seen).total_seconds() / 3600
            
            # Offline if not seen in last N hours
            return time_diff > hours

        finally:
            conn.close()

    def _create_device(self, vendor: str, hostname: str, location: str) -> int:
        """Create new device entry (NORMALIZED SCHEMA)"""
        conn = self.get_connection()

        try:
            # Generate UID
            cursor = conn.execute("SELECT lower(substr(hex(randomblob(2)), 1, 4)) as uid")
            uid = cursor.fetchone()['uid']

            # Guess device type from vendor/hostname
            device_type = self._guess_device_type(vendor, hostname)

            # Insert into devices table (core data only)
            cursor = conn.execute("""
                INSERT INTO devices (uid, vendor, first_seen, last_seen, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """, (uid, vendor))
            device_id = cursor.lastrowid

            # Insert classification (not locked - auto-classified)
            # CRITICAL: NEVER write 'unknown' - leave device_type NULL if not classified
            if device_type and device_type.lower() != 'unknown':
                conn.execute("""
                    INSERT INTO device_classifications (device_id, device_type, classified_by, is_locked)
                    VALUES (?, ?, 'device_linker', 0)
                """, (device_id, device_type))
            else:
                # No classification yet - insert placeholder without device_type
                conn.execute("""
                    INSERT INTO device_classifications (device_id, classified_by, is_locked)
                    VALUES (?, 'device_linker', 0)
                """, (device_id,))

            # Insert metadata (hostname, location)
            conn.execute("""
                INSERT INTO device_details (device_id, hostname, location)
                VALUES (?, ?, ?)
            """, (device_id, hostname, location))

            # Insert trust defaults
            conn.execute("INSERT INTO device_trust (device_id) VALUES (?)", (device_id,))

            # Insert game stats defaults
            conn.execute("INSERT INTO device_game_stats (device_id) VALUES (?)", (device_id,))

            conn.commit()
            return device_id

        finally:
            conn.close()

    def _link_identifier(self, device_id: int, id_type: str, id_value: str,
                        confidence: float, method: str, notes: str = None):
        """Link identifier to device"""
        conn = self.get_connection()

        try:
            conn.execute("""
                INSERT OR REPLACE INTO device_identifiers (
                    device_id, identifier_type, identifier_value,
                    confidence, link_method, notes,
                    first_seen, last_seen, seen_count
                )
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)
            """, (device_id, id_type, id_value, confidence, method, notes))

            # Update device last_seen
            conn.execute("""
                UPDATE devices
                SET last_seen = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (device_id,))

        finally:
            conn.close()

    def _guess_device_type(self, vendor: str, hostname: str) -> str:
        """Guess device type from vendor and hostname"""
        if not vendor and not hostname:
            return 'unknown'

        vendor_lower = (vendor or '').lower()
        hostname_lower = (hostname or '').lower()

        # Mobile devices
        if 'iphone' in hostname_lower or 'android' in hostname_lower:
            return 'mobile'

        # Laptops
        if any(x in hostname_lower for x in ['macbook', 'laptop', 'thinkpad']):
            return 'laptop'

        # IoT devices
        if any(x in vendor_lower for x in ['espressif', 'tuya', 'xiaomi', 'philips']):
            return 'iot'

        # Network infrastructure
        if any(x in hostname_lower for x in ['router', 'ap-', 'switch', 'gateway']):
            return 'infrastructure'

        return 'unknown'

    def link_devices_manually(self, identifier1: str, identifier2: str,
                             link_type: str = 'same_device') -> bool:
        """
        Manually link two devices

        Args:
            identifier1: MAC, UID, or IP
            identifier2: MAC, UID, or IP
            link_type: Type of link (same_device, paired, gateway)

        Returns:
            True if successful
        """
        conn = self.get_connection()

        try:
            # Resolve identifiers to device IDs
            device_id_1 = self._resolve_identifier(identifier1)
            device_id_2 = self._resolve_identifier(identifier2)

            if not device_id_1 or not device_id_2:
                return False

            if link_type == 'same_device':
                # Merge devices - move all identifiers to device_id_1
                conn.execute("""
                    UPDATE device_identifiers
                    SET device_id = ?, confidence = 1.0, link_method = 'manual'
                    WHERE device_id = ?
                """, (device_id_1, device_id_2))

                # Delete the merged device
                conn.execute("DELETE FROM devices WHERE id = ?", (device_id_2,))
            else:
                # Create relationship
                conn.execute("""
                    INSERT OR REPLACE INTO device_links (
                        device_id_1, device_id_2, link_type,
                        confidence, created_by
                    )
                    VALUES (?, ?, ?, 1.0, 'manual')
                """, (device_id_1, device_id_2, link_type))

            conn.commit()
            return True

        finally:
            conn.close()

    def _resolve_identifier(self, identifier: str) -> Optional[int]:
        """Resolve MAC/UID/IP to device_id"""
        conn = self.get_connection()

        try:
            # Try as UID
            if len(identifier) == 4 and all(c in '0123456789abcdef' for c in identifier.lower()):
                cursor = conn.execute("SELECT id FROM devices WHERE uid = ?", (identifier.lower(),))
                row = cursor.fetchone()
                if row:
                    return row['id']

            # Try as MAC or IP
            cursor = conn.execute("""
                SELECT device_id FROM device_identifiers
                WHERE identifier_value = ?
                LIMIT 1
            """, (identifier.upper(),))

            row = cursor.fetchone()
            return row['device_id'] if row else None

        finally:
            conn.close()

    def get_device_identifiers(self, device_id: int) -> List[Dict]:
        """Get all identifiers for a device"""
        conn = self.get_connection()

        try:
            cursor = conn.execute("""
                SELECT identifier_type, identifier_value, confidence,
                       link_method, first_seen, last_seen, seen_count, notes
                FROM device_identifiers
                WHERE device_id = ?
                ORDER BY identifier_type, last_seen DESC
            """, (device_id,))

            return [dict(row) for row in cursor.fetchall()]

        finally:
            conn.close()

