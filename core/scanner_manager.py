#!/usr/bin/env python3
"""
NetPet Scanner Manager
Orchestrates scans across multiple nodes and protocols
"""

import sqlite3
import json
import subprocess
from typing import Dict, List, Optional
from datetime import datetime

from .protocol_handlers.wifi_handler import WiFiHandler
from .protocol_handlers.ble_handler import BLEHandler


class ScannerManager:
    """Manages scanning across multiple nodes and protocols"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.wifi_handler = WiFiHandler(db_path)
        self.ble_handler = BLEHandler(db_path)
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_available_nodes(self) -> List[Dict]:
        """Get list of available NetPet nodes"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 
                nn.device_name,
                nn.device_class,
                nn.status,
                nn.last_heartbeat,
                pc.wifi_scan,
                pc.ble_scan,
                pc.wifi_pcap,
                pc.ble_pcap
            FROM netpet_nodes nn
            LEFT JOIN protocol_capabilities pc ON nn.device_name = pc.node_name
            WHERE nn.status = 'online'
            ORDER BY nn.device_name
        """)
        
        nodes = []
        for row in cursor.fetchall():
            nodes.append({
                'name': row['device_name'],
                'class': row['device_class'],
                'status': row['status'],
                'last_heartbeat': row['last_heartbeat'],
                'capabilities': {
                    'wifi_scan': bool(row['wifi_scan']),
                    'ble_scan': bool(row['ble_scan']),
                    'wifi_pcap': bool(row['wifi_pcap']),
                    'ble_pcap': bool(row['ble_pcap'])
                }
            })
        
        conn.close()
        return nodes
    
    def trigger_scan(self, scan_type: str = "both", nodes: Optional[List[str]] = None,
                    target_mac: Optional[str] = None) -> Dict:
        """
        Trigger a scan across specified nodes
        
        Args:
            scan_type: wifi, ble, or both
            nodes: List of node names (None = all available)
            target_mac: Optional MAC to target
        
        Returns:
            Scan results
        """
        available_nodes = self.get_available_nodes()
        
        if not nodes:
            nodes = [n['name'] for n in available_nodes]
        
        results = {
            'scan_type': scan_type,
            'timestamp': datetime.now().isoformat(),
            'nodes': {},
            'total_devices': 0,
            'wifi_devices': 0,
            'ble_devices': 0
        }
        
        for node_name in nodes:
            node_info = next((n for n in available_nodes if n['name'] == node_name), None)
            
            if not node_info:
                results['nodes'][node_name] = {'status': 'offline'}
                continue
            
            node_results = {
                'status': 'success',
                'wifi': [],
                'ble': []
            }
            
            # WiFi scan
            if scan_type in ['wifi', 'both'] and node_info['capabilities']['wifi_scan']:
                try:
                    wifi_devices = self.wifi_handler.scan(target_mac)
                    node_results['wifi'] = wifi_devices
                    results['wifi_devices'] += len(wifi_devices)
                except Exception as e:
                    node_results['wifi_error'] = str(e)
            
            # BLE scan
            if scan_type in ['ble', 'both'] and node_info['capabilities']['ble_scan']:
                try:
                    ble_devices = self.ble_handler.scan(duration=10, target_mac=target_mac)
                    node_results['ble'] = ble_devices
                    results['ble_devices'] += len(ble_devices)
                except Exception as e:
                    node_results['ble_error'] = str(e)
            
            results['nodes'][node_name] = node_results
        
        results['total_devices'] = results['wifi_devices'] + results['ble_devices']
        
        # Store scan results
        self._store_scan_results(results)
        
        return results
    
    def _store_scan_results(self, results: Dict):
        """Store scan results in database"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        scan_id = None
        
        # Create scan record
        cursor.execute("""
            INSERT INTO scans (
                timestamp, scan_type, node_count, device_count, results
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            results['timestamp'],
            results['scan_type'],
            len(results['nodes']),
            results['total_devices'],
            json.dumps(results)
        ))
        
        scan_id = cursor.lastrowid
        
        # Store WiFi scan details
        for node_name, node_data in results['nodes'].items():
            for device in node_data.get('wifi', []):
                cursor.execute("""
                    INSERT INTO wifi_scans (
                        mac, ssid, channel, signal_strength, vendor,
                        seen_at, scanner_node, raw_data
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    device.get('mac'),
                    device.get('ssid'),
                    device.get('channel'),
                    device.get('signal_strength'),
                    device.get('vendor'),
                    device.get('timestamp'),
                    node_name,
                    json.dumps(device)
                ))
        
        # Store BLE scan details
        for node_name, node_data in results['nodes'].items():
            for device in node_data.get('ble', []):
                cursor.execute("""
                    INSERT INTO ble_scans (
                        mac, name, rssi, manufacturer, services,
                        seen_at, scanner_node, raw_data
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    device.get('mac'),
                    device.get('name'),
                    device.get('rssi'),
                    device.get('manufacturer'),
                    json.dumps(device.get('services', [])),
                    device.get('timestamp'),
                    node_name,
                    json.dumps(device)
                ))
        
        conn.commit()
        conn.close()
        
        return scan_id
    
    def get_scan_history(self, limit: int = 50) -> List[Dict]:
        """Get recent scan history"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM scans
            ORDER BY timestamp DESC
            LIMIT ?
        """, (limit,))
        
        scans = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        return scans
    
    def merge_scan_results(self, results: Dict) -> Dict:
        """
        Merge scan results from multiple nodes
        Deduplicates devices seen by multiple nodes
        """
        merged = {
            'timestamp': results['timestamp'],
            'scan_type': results['scan_type'],
            'devices': {},
            'total_devices': 0
        }
        
        # Merge WiFi devices
        for node_name, node_data in results['nodes'].items():
            for device in node_data.get('wifi', []):
                mac = device['mac']
                if mac not in merged['devices']:
                    merged['devices'][mac] = {
                        'mac': mac,
                        'protocol': 'wifi',
                        'seen_by': [],
                        'data': device
                    }
                merged['devices'][mac]['seen_by'].append(node_name)
        
        # Merge BLE devices
        for node_name, node_data in results['nodes'].items():
            for device in node_data.get('ble', []):
                mac = device['mac']
                if mac not in merged['devices']:
                    merged['devices'][mac] = {
                        'mac': mac,
                        'protocol': 'ble',
                        'seen_by': [],
                        'data': device
                    }
                else:
                    # Device seen by both WiFi and BLE
                    merged['devices'][mac]['protocol'] = 'both'
                merged['devices'][mac]['seen_by'].append(node_name)
        
        merged['total_devices'] = len(merged['devices'])
        merged['devices'] = list(merged['devices'].values())
        
        return merged


# =====================================================
#  CLI TESTING
# =====================================================
if __name__ == "__main__":
    import sys
    
    manager = ScannerManager()
    
    if len(sys.argv) < 2:
        print("Usage: python scanner_manager.py <scan_type> [target_mac]")
        print("  scan_type: wifi, ble, both")
        sys.exit(1)
    
    scan_type = sys.argv[1]
    target_mac = sys.argv[2] if len(sys.argv) > 2 else None
    
    print(f"Triggering {scan_type} scan...")
    if target_mac:
        print(f"Target: {target_mac}")
    
    results = manager.trigger_scan(scan_type, target_mac=target_mac)
    
    print(f"\nResults:")
    print(f"  Total devices: {results['total_devices']}")
    print(f"  WiFi devices: {results['wifi_devices']}")
    print(f"  BLE devices: {results['ble_devices']}")
    
    merged = manager.merge_scan_results(results)
    print(f"\nMerged (deduplicated): {merged['total_devices']} unique devices")

