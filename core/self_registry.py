"""
NetPet Self-Registry - Each NetPet device registers ALL its own emissions

This ensures we KNOW which signals belong to us vs external devices.
Run on startup and periodically to keep registry current.

Usage:
    from core.self_registry import SelfRegistry
    registry = SelfRegistry(db_path)
    registry.register_all()  # Run on boot
"""
import sqlite3
import subprocess
import json
import socket
import re
from typing import Dict, List, Optional, Tuple
from datetime import datetime


class SelfRegistry:
    """Register all signals/emissions from this NetPet device"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.my_device_id = None
        self.my_hostname = socket.gethostname()
    
    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_my_device_id(self) -> Optional[int]:
        """Find this device's ID in the database by hostname or known MACs"""
        if self.my_device_id:
            return self.my_device_id

        conn = self.get_connection()
        cursor = conn.cursor()

        # Try by hostname first (hostname is in device_details table)
        cursor.execute("""
            SELECT d.id FROM devices d
            LEFT JOIN device_details dd ON d.id = dd.device_id
            WHERE dd.hostname LIKE ? OR dd.custom_name LIKE ?
            LIMIT 1
        """, (f"%{self.my_hostname}%", f"%{self.my_hostname}%"))

        row = cursor.fetchone()
        if row:
            self.my_device_id = row[0]
            conn.close()
            return self.my_device_id

        # Try by known NetPet MACs (from primary interface)
        primary_mac = self._get_primary_mac()
        if primary_mac:
            cursor.execute("SELECT id FROM devices WHERE UPPER(mac) = UPPER(?)", (primary_mac,))
            row = cursor.fetchone()
            if row:
                self.my_device_id = row[0]
                conn.close()
                return self.my_device_id

        conn.close()
        return self.my_device_id
    
    def _get_primary_mac(self) -> Optional[str]:
        """Get the primary network interface MAC"""
        try:
            result = subprocess.run(
                ['ip', 'link', 'show'],
                capture_output=True, text=True, timeout=5
            )
            # Parse for eth0 or wlan0 MAC
            for line in result.stdout.split('\n'):
                if 'link/ether' in line and 'docker' not in line.lower():
                    mac = line.split('link/ether')[1].strip().split()[0]
                    return mac.upper()
        except Exception:
            pass
        return None
    
    def register_all(self) -> Dict[str, int]:
        """Register all emissions from this device. Returns counts."""
        counts = {
            'docker': 0,
            'virtual_interfaces': 0,
            'bridges': 0
        }
        
        device_id = self.get_my_device_id()
        if not device_id:
            print(f"[SelfRegistry] Could not find my device_id for {self.my_hostname}")
            return counts
        
        counts['docker'] = self._register_docker_containers(device_id)
        counts['virtual_interfaces'] = self._register_virtual_interfaces(device_id)
        counts['bridges'] = self._register_bridges(device_id)
        
        print(f"[SelfRegistry] Registered: {counts}")
        return counts
    
    def _register_docker_containers(self, parent_id: int) -> int:
        """Register all Docker containers as children of this device"""
        try:
            # Get container IDs
            result = subprocess.run(
                ['docker', 'ps', '-q'],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode != 0:
                return 0
            
            container_ids = result.stdout.strip().split('\n')
            container_ids = [c for c in container_ids if c]  # Remove empty
            
            conn = self.get_connection()
            cursor = conn.cursor()
            registered = 0
            
            for idx, container_id in enumerate(container_ids):
                info = self._get_container_info(container_id)
                if not info:
                    continue
                
                # Ensure container exists in devices table
                child_id = self._ensure_device(
                    cursor, info['mac'], info['ip'], 
                    info['name'], 'container'
                )
                
                if child_id:
                    # Link to parent with index
                    self._link_child(cursor, parent_id, child_id, idx, 'contains')
                    # Also record in self_registry
                    self._record_emission(
                        cursor, parent_id, 'docker', 
                        container_id[:12], info['name'], info['ip'],
                        json.dumps({'image': info.get('image', ''), 'mac': info['mac']})
                    )
                    registered += 1
            
            conn.commit()
            conn.close()
            return registered
            
        except FileNotFoundError:
            # Docker not installed
            return 0
        except Exception as e:
            print(f"[SelfRegistry] Docker error: {e}")
            return 0
    
    def _get_container_info(self, container_id: str) -> Optional[Dict]:
        """Get container details: name, MAC, IP"""
        try:
            result = subprocess.run(
                ['docker', 'inspect', container_id],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode != 0:
                return None
            
            data = json.loads(result.stdout)[0]
            name = data.get('Name', '').lstrip('/')
            
            # Get network info (first network)
            networks = data.get('NetworkSettings', {}).get('Networks', {})
            mac = ip = None
            for net_name, net_info in networks.items():
                mac = net_info.get('MacAddress', '')
                ip = net_info.get('IPAddress', '')
                if mac and ip:
                    break
            
            return {
                'name': name,
                'mac': mac.upper() if mac else None,
                'ip': ip,
                'image': data.get('Config', {}).get('Image', '')
            }
        except Exception:
            return None

    def _register_virtual_interfaces(self, parent_id: int) -> int:
        """Register virtual network interfaces (veth, tap, tun)"""
        try:
            result = subprocess.run(
                ['ip', 'link', 'show'],
                capture_output=True, text=True, timeout=5
            )

            conn = self.get_connection()
            cursor = conn.cursor()
            registered = 0

            lines = result.stdout.split('\n')
            for i, line in enumerate(lines):
                # Match veth, tap, tun interfaces
                match = re.match(r'\d+:\s+(veth[a-f0-9]+|tap\d+|tun\d+)[@:]', line)
                if match:
                    iface_name = match.group(1)
                    # Get MAC from next line
                    if i + 1 < len(lines) and 'link/ether' in lines[i + 1]:
                        mac = lines[i + 1].split('link/ether')[1].strip().split()[0]
                        self._record_emission(
                            cursor, parent_id, 'veth',
                            mac.upper(), iface_name, None, None
                        )
                        registered += 1

            conn.commit()
            conn.close()
            return registered
        except Exception as e:
            print(f"[SelfRegistry] Virtual interface error: {e}")
            return 0

    def _register_bridges(self, parent_id: int) -> int:
        """Register Docker bridge networks"""
        try:
            result = subprocess.run(
                ['docker', 'network', 'ls', '-q'],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode != 0:
                return 0

            conn = self.get_connection()
            cursor = conn.cursor()
            registered = 0

            for network_id in result.stdout.strip().split('\n'):
                if not network_id:
                    continue
                info = subprocess.run(
                    ['docker', 'network', 'inspect', network_id],
                    capture_output=True, text=True, timeout=10
                )
                if info.returncode == 0:
                    data = json.loads(info.stdout)[0]
                    name = data.get('Name', '')
                    ipam_config = data.get('IPAM', {}).get('Config', [])
                    subnet = ipam_config[0].get('Subnet', '') if ipam_config else ''
                    self._record_emission(
                        cursor, parent_id, 'bridge',
                        network_id[:12], name, subnet,
                        json.dumps({'driver': data.get('Driver', '')})
                    )
                    registered += 1

            conn.commit()
            conn.close()
            return registered
        except FileNotFoundError:
            return 0
        except Exception as e:
            print(f"[SelfRegistry] Bridge error: {e}")
            return 0

    def _ensure_device(self, cursor, mac: str, ip: str, name: str, device_type: str) -> Optional[int]:
        """Ensure device exists in devices table, return device_id"""
        if not mac:
            return None

        # Check if exists
        cursor.execute("SELECT id FROM devices WHERE UPPER(mac) = UPPER(?)", (mac,))
        row = cursor.fetchone()
        if row:
            return row[0]

        # Create new device (hostname goes in device_details, not devices)
        uid = mac.replace(':', '')[-4:].upper()
        cursor.execute("""
            INSERT INTO devices (mac, ip, uid, first_seen, last_seen)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """, (mac.upper(), ip, uid))
        device_id = cursor.lastrowid

        # Add hostname to device_details
        if name:
            cursor.execute("""
                INSERT INTO device_details (device_id, hostname, custom_name, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(device_id) DO UPDATE SET
                    hostname = excluded.hostname,
                    custom_name = excluded.custom_name,
                    updated_at = CURRENT_TIMESTAMP
            """, (device_id, name, name))

        # Add classification
        cursor.execute("""
            INSERT INTO device_classifications (device_id, device_type, confidence, classified_by, is_locked, classified_at)
            VALUES (?, ?, 0.95, 'self_registry', 0, CURRENT_TIMESTAMP)
            ON CONFLICT(device_id) DO UPDATE SET
                classified_at = CURRENT_TIMESTAMP
        """, (device_id, device_type))

        return device_id

    def _link_child(self, cursor, parent_id: int, child_id: int, index: int, relationship: str):
        """Create parent-child link in device_hierarchy"""
        cursor.execute("""
            INSERT INTO device_hierarchy (parent_id, child_id, child_index, relationship)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(parent_id, child_id) DO UPDATE SET
                child_index = excluded.child_index,
                updated_at = CURRENT_TIMESTAMP
        """, (parent_id, child_id, index, relationship))

    def _record_emission(self, cursor, device_id: int, emission_type: str,
                         identifier: str, name: str, ip: str, metadata: str):
        """Record emission in self_registry table"""
        cursor.execute("""
            INSERT INTO netpet_self_registry (device_id, emission_type, identifier, name, ip_address, metadata)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(device_id, emission_type, identifier) DO UPDATE SET
                name = excluded.name,
                ip_address = excluded.ip_address,
                metadata = excluded.metadata,
                last_seen = CURRENT_TIMESTAMP
        """, (device_id, emission_type, identifier, name, ip, metadata))

    def get_my_emissions(self) -> List[Dict]:
        """Get all registered emissions for this device"""
        device_id = self.get_my_device_id()
        if not device_id:
            return []

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM netpet_self_registry WHERE device_id = ?
        """, (device_id,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def is_my_emission(self, mac: str) -> bool:
        """Check if a MAC belongs to this device (self-emission)"""
        device_id = self.get_my_device_id()
        if not device_id:
            return False

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 1 FROM netpet_self_registry
            WHERE device_id = ? AND (identifier = ? OR metadata LIKE ?)
        """, (device_id, mac.upper(), f'%{mac.upper()}%'))
        result = cursor.fetchone() is not None
        conn.close()
        return result


# CLI entry point
if __name__ == '__main__':
    import sys
    registry = SelfRegistry()

    if len(sys.argv) > 1 and sys.argv[1] == 'list':
        emissions = registry.get_my_emissions()
        print(f"Emissions for {registry.my_hostname}:")
        for e in emissions:
            print(f"  [{e['emission_type']}] {e['name']} - {e['identifier']}")
    else:
        counts = registry.register_all()
        print(f"Registered: {counts}")

