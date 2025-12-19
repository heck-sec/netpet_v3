#!/usr/bin/env python3
"""
NetPet Profile Linker
Links profiles to devices, networks, and locations.
Creates the relationship fabric for OPSEC management.
"""

import sqlite3
import json
import uuid
from typing import Dict, Optional, List
from datetime import datetime


class ProfileLinker:
    """Manages profile relationships with devices, networks, and locations"""

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path

    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # =========================================================================
    # DEVICE LINKING
    # =========================================================================

    def link_device(self, profile_id: int, device_id: int,
                   relationship: str = 'owned',
                   is_primary: bool = False,
                   device_role: Optional[str] = None,
                   friendly_name: Optional[str] = None,
                   notes: Optional[str] = None) -> bool:
        """
        Link a device to a profile.
        
        Relationships: owned, borrowed, managed, monitored, target
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            # If marking as primary, unset other primaries first
            if is_primary:
                cursor.execute("""
                    UPDATE profile_devices SET is_primary = 0 
                    WHERE profile_id = ?
                """, (profile_id,))
            
            cursor.execute("""
                INSERT INTO profile_devices (
                    profile_id, device_id, relationship, is_primary,
                    device_role, friendly_name, notes, linked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(profile_id, device_id) DO UPDATE SET
                    relationship = excluded.relationship,
                    is_primary = excluded.is_primary,
                    device_role = excluded.device_role,
                    friendly_name = excluded.friendly_name,
                    notes = excluded.notes
            """, (profile_id, device_id, relationship, is_primary,
                  device_role, friendly_name, notes, datetime.now().isoformat()))
            
            conn.commit()
            return True
        except Exception as e:
            print(f"Error linking device: {e}")
            return False
        finally:
            conn.close()

    def unlink_device(self, profile_id: int, device_id: int) -> bool:
        """Unlink a device from a profile"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            DELETE FROM profile_devices 
            WHERE profile_id = ? AND device_id = ?
        """, (profile_id, device_id))
        success = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return success

    def get_profile_devices(self, profile_id: int) -> List[Dict]:
        """Get all devices linked to a profile with device details"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT pd.*, d.uid, dd.hostname, dd.label, dm.custom_name,
                   dc.device_type, dc.confidence
            FROM profile_devices pd
            JOIN devices d ON pd.device_id = d.id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_metadata dm ON d.id = dm.device_id
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE pd.profile_id = ?
            ORDER BY pd.is_primary DESC, pd.linked_at
        """, (profile_id,))
        
        devices = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return devices

    def get_device_owner(self, device_id: int) -> Optional[Dict]:
        """Get the profile that owns a device"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT up.*, pd.relationship, pd.is_primary, pd.friendly_name
            FROM profile_devices pd
            JOIN user_profiles up ON pd.profile_id = up.id
            WHERE pd.device_id = ? AND pd.relationship = 'owned'
            LIMIT 1
        """, (device_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None

    # =========================================================================
    # NETWORK MANAGEMENT
    # =========================================================================

    def create_network(self, name: str, network_type: str = 'wifi',
                      ssid: Optional[str] = None, bssid: Optional[str] = None,
                      security_type: Optional[str] = None,
                      trust_level: str = 'unknown',
                      is_home: bool = False, is_work: bool = False,
                      typical_location: Optional[str] = None,
                      notes: Optional[str] = None) -> Optional[str]:
        """Create a network entry"""
        network_id = f"net_{uuid.uuid4().hex[:12]}"
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT INTO networks (
                    id, name, network_type, ssid, bssid, security_type,
                    trust_level, is_home_network, is_work_network,
                    typical_location, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (network_id, name, network_type, ssid, bssid, security_type,
                  trust_level, is_home, is_work, typical_location, notes,
                  datetime.now().isoformat()))
            conn.commit()
            return network_id
        except Exception as e:
            print(f"Error creating network: {e}")
            return None
        finally:
            conn.close()

    def link_network(self, profile_id: int, network_id: str,
                    relationship: str = 'member',
                    access_level: str = 'user') -> bool:
        """Link a profile to a network"""
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO profile_networks (
                    profile_id, network_id, relationship, access_level,
                    has_access, linked_at
                ) VALUES (?, ?, ?, ?, 1, ?)
                ON CONFLICT(profile_id, network_id) DO UPDATE SET
                    relationship = excluded.relationship,
                    access_level = excluded.access_level
            """, (profile_id, network_id, relationship, access_level,
                  datetime.now().isoformat()))
            conn.commit()
            return True
        except Exception as e:
            print(f"Error linking network: {e}")
            return False
        finally:
            conn.close()

    def get_profile_networks(self, profile_id: int) -> List[Dict]:
        """Get all networks for a profile"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT n.*, pn.relationship, pn.access_level, pn.last_connected
            FROM profile_networks pn
            JOIN networks n ON pn.network_id = n.id
            WHERE pn.profile_id = ?
            ORDER BY n.is_home_network DESC, n.last_seen DESC
        """, (profile_id,))
        networks = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return networks

    def get_network_by_ssid(self, ssid: str) -> Optional[Dict]:
        """Find network by SSID"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM networks WHERE ssid = ?", (ssid,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None

    # =========================================================================
    # LOCATION MANAGEMENT
    # =========================================================================

    def create_location(self, name: str, profile_id: Optional[int] = None,
                       location_type: str = 'general',
                       latitude: Optional[float] = None,
                       longitude: Optional[float] = None,
                       address: Optional[str] = None,
                       primary_ssid: Optional[str] = None,
                       trust_level: str = 'neutral',
                       notes: Optional[str] = None) -> Optional[str]:
        """Create a location entry"""
        location_id = f"loc_{uuid.uuid4().hex[:12]}"
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO profile_locations (
                    id, profile_id, name, location_type, latitude, longitude,
                    address, primary_ssid, trust_level, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (location_id, profile_id, name, location_type, latitude, longitude,
                  address, primary_ssid, trust_level, notes, datetime.now().isoformat()))
            conn.commit()
            return location_id
        except Exception as e:
            print(f"Error creating location: {e}")
            return None
        finally:
            conn.close()

    def get_profile_locations(self, profile_id: int) -> List[Dict]:
        """Get all locations for a profile"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM profile_locations
            WHERE profile_id = ? OR profile_id IS NULL
            ORDER BY location_type, name
        """, (profile_id,))
        locations = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return locations

    def update_location_visit(self, location_id: str) -> bool:
        """Record a visit to a location"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE profile_locations
            SET visit_count = visit_count + 1, last_visit = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), location_id))
        success = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return success

    # =========================================================================
    # FORMATTING
    # =========================================================================

    def format_device_link(self, device: Dict) -> str:
        """Format linked device for display"""
        name = device.get('friendly_name') or device.get('custom_name') or \
               device.get('hostname') or device.get('uid', 'Unknown')

        rel_emoji = {'owned': '🏠', 'borrowed': '🤝', 'managed': '🔧',
                     'monitored': '👁️', 'target': '🎯'}
        emoji = rel_emoji.get(device.get('relationship', 'owned'), '📱')

        primary = '⭐' if device.get('is_primary') else ''

        text = f"{emoji} <b>{name}</b> {primary}\n"
        if device.get('device_type'):
            text += f"   Type: {device['device_type']}\n"
        if device.get('device_role'):
            text += f"   Role: {device['device_role']}\n"
        return text

    def format_network(self, network: Dict) -> str:
        """Format network for display"""
        type_emoji = {'wifi': '📶', 'vpn': '🔒', 'mesh': '🕸️',
                      'cellular': '📡', 'ethernet': '🔌'}
        emoji = type_emoji.get(network.get('network_type'), '🌐')

        trust_emoji = {'trusted': '🟢', 'neutral': '🟡',
                       'untrusted': '🟠', 'hostile': '🔴', 'unknown': '⚪'}
        trust = trust_emoji.get(network.get('trust_level', 'unknown'), '⚪')

        home = '🏠' if network.get('is_home_network') else ''
        work = '💼' if network.get('is_work_network') else ''

        text = f"{emoji} <b>{network['name']}</b> {trust} {home}{work}\n"
        if network.get('ssid'):
            text += f"   SSID: {network['ssid']}\n"
        if network.get('security_type'):
            text += f"   Security: {network['security_type']}\n"
        return text

    def format_location(self, location: Dict) -> str:
        """Format location for display"""
        type_emoji = {'home': '🏠', 'work': '💼', 'travel': '✈️',
                      'public': '🏪', 'secret': '🤫', 'general': '📍'}
        emoji = type_emoji.get(location.get('location_type', 'general'), '📍')

        trust_emoji = {'safe': '🟢', 'neutral': '🟡',
                       'cautious': '🟠', 'hostile': '🔴'}
        trust = trust_emoji.get(location.get('trust_level', 'neutral'), '⚪')

        text = f"{emoji} <b>{location['name']}</b> {trust}\n"
        if location.get('address'):
            text += f"   📫 {location['address']}\n"
        if location.get('primary_ssid'):
            text += f"   📶 {location['primary_ssid']}\n"
        if location.get('visit_count'):
            text += f"   Visits: {location['visit_count']}\n"
        return text

