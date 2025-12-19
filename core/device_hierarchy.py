"""
Device Hierarchy System - Nesting Dolls

Manages composite devices (devices with multiple signals/interfaces).
Example: Bruce = WiFi MAC + BLE MAC + RF transmitter

Usage:
    hierarchy = DeviceHierarchy(db_path)
    group_id = hierarchy.create_group("Bruce", "composite", parent_device_id=42)
    hierarchy.add_member(group_id, device_id=43, signal_type="ble")
    hierarchy.add_signal(device_id=42, "rf_315", "CC1101")
"""

import json
import sqlite3
from typing import Dict, List, Optional

class DeviceHierarchy:
    """Manage device groups and signal relationships"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
    
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def create_group(self, name: str, group_type: str = "composite", 
                     description: str = None, parent_device_id: int = None) -> int:
        """Create a device group (composite device)"""
        conn = self._get_conn()
        cursor = conn.execute("""
            INSERT INTO device_groups (name, group_type, description, parent_device_id)
            VALUES (?, ?, ?, ?)
        """, (name, group_type, description, parent_device_id))
        group_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return group_id
    
    def add_member(self, group_id: int, device_id: int, 
                   signal_type: str = None, is_primary: bool = False) -> bool:
        """Add a device to a group"""
        conn = self._get_conn()
        try:
            conn.execute("""
                INSERT OR REPLACE INTO device_group_members 
                (group_id, device_id, signal_type, is_primary)
                VALUES (?, ?, ?, ?)
            """, (group_id, device_id, signal_type, is_primary))
            conn.commit()
            return True
        except Exception:
            return False
        finally:
            conn.close()
    
    def add_signal(self, device_id: int, signal_type: str, identifier: str = None,
                   protocol: str = None, capabilities: Dict = None) -> int:
        """Add a signal/interface to a device"""
        conn = self._get_conn()
        caps_json = json.dumps(capabilities) if capabilities else None
        cursor = conn.execute("""
            INSERT OR REPLACE INTO device_signals 
            (device_id, signal_type, identifier, protocol, capabilities, last_seen)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (device_id, signal_type, identifier, protocol, caps_json))
        signal_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return signal_id
    
    def get_group(self, group_id: int) -> Optional[Dict]:
        """Get group with all members"""
        conn = self._get_conn()
        cursor = conn.execute("SELECT * FROM device_groups WHERE id = ?", (group_id,))
        group = cursor.fetchone()
        if not group:
            conn.close()
            return None
        
        result = dict(group)
        
        # Get members
        cursor = conn.execute("""
            SELECT m.*, d.mac, d.uid, dc.device_type
            FROM device_group_members m
            JOIN devices d ON m.device_id = d.id
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE m.group_id = ?
        """, (group_id,))
        result['members'] = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return result
    
    def get_device_signals(self, device_id: int) -> List[Dict]:
        """Get all signals/interfaces for a device"""
        conn = self._get_conn()
        cursor = conn.execute(
            "SELECT * FROM device_signals WHERE device_id = ?", 
            (device_id,)
        )
        signals = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return signals
    
    def get_device_groups(self, device_id: int) -> List[Dict]:
        """Get all groups a device belongs to"""
        conn = self._get_conn()
        cursor = conn.execute("""
            SELECT g.*, m.signal_type, m.is_primary
            FROM device_groups g
            JOIN device_group_members m ON g.id = m.group_id
            WHERE m.device_id = ?
        """, (device_id,))
        groups = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return groups
    
    def find_group_by_name(self, name: str) -> Optional[Dict]:
        """Find a group by name"""
        conn = self._get_conn()
        cursor = conn.execute(
            "SELECT * FROM device_groups WHERE name = ? COLLATE NOCASE",
            (name,)
        )
        group = cursor.fetchone()
        conn.close()
        return dict(group) if group else None
    
    def list_groups(self) -> List[Dict]:
        """List all device groups"""
        conn = self._get_conn()
        cursor = conn.execute("""
            SELECT g.*, COUNT(m.id) as member_count
            FROM device_groups g
            LEFT JOIN device_group_members m ON g.id = m.group_id
            GROUP BY g.id
            ORDER BY g.name
        """)
        groups = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return groups

