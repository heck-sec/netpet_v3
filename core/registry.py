#!/usr/bin/env python3
"""
NetPet Device Registry
Manages NetPet hardware nodes (Potato, Pi Zero, etc.)
Separate from network device tracking
"""

import json
import sqlite3
from typing import Dict, List, Optional
from datetime import datetime

class DeviceRegistry:
    """Manages NetPet hardware infrastructure devices"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_all_nodes(self, active_only: bool = True) -> List[Dict]:
        """
        Get all NetPet hardware nodes
        
        Args:
            active_only: Only return active devices
        
        Returns:
            List of device dictionaries
        """
        conn = self.get_connection()
        
        query = """
            SELECT device_id, device_name, device_class, hostname,
                   tailscale_ip, local_ip, capabilities, status,
                   last_heartbeat, physical_location
            FROM netpet_nodes
        """
        
        if active_only:
            query += " WHERE status = 'active'"
        
        query += " ORDER BY device_name"
        
        cursor = conn.execute(query)
        nodes = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        # Parse capabilities JSON
        for node in nodes:
            caps_str = node.get('capabilities', '[]')
            try:
                node['capabilities'] = json.loads(caps_str)
            except json.JSONDecodeError:
                node['capabilities'] = []
        
        return nodes
    
    def get_node(self, identifier: str) -> Optional[Dict]:
        """
        Get specific node by name or ID
        
        Args:
            identifier: device_name or device_id
        
        Returns:
            Device dict or None
        """
        conn = self.get_connection()
        cursor = conn.execute("""
            SELECT * FROM netpet_nodes 
            WHERE device_name = ? OR device_id = ?
        """, (identifier, identifier))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            node = dict(row)
            try:
                node['capabilities'] = json.loads(node.get('capabilities', '[]'))
            except json.JSONDecodeError:
                node['capabilities'] = []
            return node
        
        return None
    
    def get_capable_nodes(self, required_caps: List[str]) -> List[Dict]:
        """
        Get nodes with specific capabilities
        
        Args:
            required_caps: List of required capabilities (e.g., ["wifi_scan", "ble_scan"])
        
        Returns:
            List of capable devices
        """
        all_nodes = self.get_all_nodes(active_only=True)
        capable = []
        
        for node in all_nodes:
            caps = node.get('capabilities', [])
            if all(cap in caps for cap in required_caps):
                capable.append(node)
        
        return capable
    
    def update_heartbeat(self, device_name: str) -> bool:
        """
        Update last heartbeat timestamp
        
        Args:
            device_name: Device to update
        
        Returns:
            Success boolean
        """
        conn = self.get_connection()
        cursor = conn.execute("""
            UPDATE netpet_nodes 
            SET last_heartbeat = strftime('%s', 'now'),
                updated_at = strftime('%s', 'now')
            WHERE device_name = ?
        """, (device_name,))
        
        rows_affected = cursor.rowcount
        conn.commit()
        conn.close()
        
        return rows_affected > 0
    
    def update_status(self, device_name: str, status: str) -> bool:
        """
        Update device status
        
        Args:
            device_name: Device to update
            status: New status ("active", "offline", "maintenance")
        
        Returns:
            Success boolean
        """
        valid_statuses = ['active', 'offline', 'maintenance']
        if status not in valid_statuses:
            raise ValueError(f"Invalid status: {status}. Must be one of {valid_statuses}")
        
        conn = self.get_connection()
        cursor = conn.execute("""
            UPDATE netpet_nodes 
            SET status = ?,
                updated_at = strftime('%s', 'now')
            WHERE device_name = ?
        """, (status, device_name))
        
        rows_affected = cursor.rowcount
        conn.commit()
        conn.close()
        
        return rows_affected > 0
    
    def get_presence_devices(self) -> List[Dict]:
        """
        Get user's presence tracking devices
        
        Returns:
            List of presence devices (phone, laptop, etc.)
        """
        conn = self.get_connection()
        cursor = conn.execute("""
            SELECT * FROM presence_devices
            ORDER BY priority ASC
        """)
        
        devices = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return devices
    
    def is_user_present(self, location: str = None, timeout_minutes: int = None) -> bool:
        """
        Check if user is present based on device detection
        Uses configurable timeout from settings (default 30 minutes)
        
        Args:
            location: Check presence at specific location (None = any)
            timeout_minutes: Minutes since last seen (None = use setting)
        
        Returns:
            True if user present, False otherwise
        """
        # Get timeout from settings if not specified
        if timeout_minutes is None:
            conn = self.get_connection()
            cursor = conn.execute("SELECT value FROM settings WHERE key='presence_timeout_minutes'")
            row = cursor.fetchone()
            timeout_minutes = int(row[0]) if row else 30
            conn.close()
        
        presence_devices = self.get_presence_devices()
        
        if not presence_devices:
            # No presence devices configured, assume present
            return True
        
        conn = self.get_connection()
        
        for device in presence_devices:
            mac = device['mac']
            
            # Check if this MAC was seen recently (devices table still has last_seen)
            query = f"""
                SELECT COUNT(*) as count
                FROM devices
                WHERE UPPER(mac) = UPPER(?)
                AND datetime(last_seen) > datetime('now', '-{timeout_minutes} minutes')
            """

            if location:
                # Location is now in device_details
                query = f"""
                    SELECT COUNT(*) as count
                    FROM devices d
                    LEFT JOIN device_details m ON d.id = m.device_id
                    WHERE UPPER(d.mac) = UPPER(?)
                    AND datetime(d.last_seen) > datetime('now', '-{timeout_minutes} minutes')
                    AND m.location = ?
                """
                cursor = conn.execute(query, (mac, location))
            else:
                cursor = conn.execute(query, (mac,))
            
            result = cursor.fetchone()
            
            if result['count'] > 0:
                conn.close()
                return True
        
        conn.close()
        return False
    
    def get_system_summary(self) -> Dict:
        """
        Get summary of NetPet system
        
        Returns:
            Dictionary with system stats
        """
        conn = self.get_connection()
        
        # Count nodes
        cursor = conn.execute("SELECT COUNT(*) as count FROM netpet_nodes WHERE status='active'")
        active_nodes = cursor.fetchone()['count']
        
        # Count network devices
        cursor = conn.execute("SELECT COUNT(*) as count FROM devices")
        total_devices = cursor.fetchone()['count']
        
        # Count locations
        cursor = conn.execute("SELECT COUNT(*) as count FROM locations")
        locations_count = cursor.fetchone()['count']
        
        # Get current mode
        cursor = conn.execute("SELECT value FROM settings WHERE key='alert_mode'")
        result = cursor.fetchone()
        alert_mode = result['value'] if result else 'silent'
        
        # Check user presence
        user_present = self.is_user_present()
        
        conn.close()
        
        return {
            'active_nodes': active_nodes,
            'total_devices': total_devices,
            'locations': locations_count,
            'alert_mode': alert_mode,
            'user_present': user_present,
            'timestamp': datetime.now().isoformat()
        }

# =====================================================
#  CLI TESTING
# =====================================================
if __name__ == "__main__":
    registry = DeviceRegistry()
    
    print("🔮 NetPet Hardware Registry\n")
    
    # List all nodes
    print("📡 NetPet Nodes:")
    nodes = registry.get_all_nodes()
    for node in nodes:
        print(f"\n  {node['device_name']} ({node['device_class']})")
        print(f"    IP: {node['tailscale_ip']} / {node['local_ip']}")
        print(f"    Status: {node['status']}")
        print(f"    Capabilities: {', '.join(node['capabilities'])}")
    
    # Check WiFi scan capability
    print("\n\n📶 Devices capable of WiFi scanning:")
    wifi_capable = registry.get_capable_nodes(['wifi_scan'])
    for node in wifi_capable:
        print(f"  • {node['device_name']}")
    
    # Check presence
    print(f"\n\n🏠 User present: {registry.is_user_present()}")
    
    # System summary
    print("\n📊 System Summary:")
    summary = registry.get_system_summary()
    for key, value in summary.items():
        print(f"  {key}: {value}")