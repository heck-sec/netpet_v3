#!/usr/bin/env python3
"""
NetPet Capture Manager
Handles packet capture for WiFi and BLE investigations
"""

import sqlite3
import json
import os
from typing import Dict, List, Optional
from datetime import datetime
from pathlib import Path

# Import protocol handlers
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.protocol_handlers.wifi_handler import WiFiHandler
from core.protocol_handlers.ble_handler import BLEHandler


class CaptureManager:
    """Manages packet captures for investigations"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.capture_dir = Path("/opt/netpet/captures")
        self.capture_dir.mkdir(parents=True, exist_ok=True)
        
        self.wifi_handler = WiFiHandler(db_path)
        self.ble_handler = BLEHandler(db_path)
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def start_capture(self, mac: str, capture_type: str = "wifi", 
                     duration: int = 60, triggered_by: str = "manual") -> int:
        """
        Start a packet capture
        
        Args:
            mac: Target device MAC address
            capture_type: wifi, ble, or both
            duration: Capture duration in seconds
            triggered_by: Who triggered (telegram_user, auto, manual)
        
        Returns:
            Capture ID
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Get device_id
        cursor.execute("SELECT id FROM devices WHERE mac = ?", (mac,))
        row = cursor.fetchone()
        device_id = row['id'] if row else None
        
        # Get node name
        import socket
        node_name = socket.gethostname()
        
        # Create capture record
        cursor.execute("""
            INSERT INTO captures (
                device_id, mac, capture_type, started_at, 
                duration_seconds, triggered_by, node_name
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            device_id, mac, capture_type, 
            datetime.now().isoformat(),
            duration, triggered_by, node_name
        ))
        
        capture_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        # Start actual capture
        if capture_type == "wifi":
            self._capture_wifi(capture_id, mac, duration)
        elif capture_type == "ble":
            self._capture_ble(capture_id, mac, duration)
        elif capture_type == "both":
            self._capture_wifi(capture_id, mac, duration)
            self._capture_ble(capture_id, mac, duration)
        
        return capture_id
    
    def _capture_wifi(self, capture_id: int, mac: str, duration: int):
        """Execute WiFi capture"""
        output_file = str(self.capture_dir / f"wifi_{capture_id}_{mac.replace(':', '')}.pcap")
        
        result = self.wifi_handler.sniff(
            duration=duration,
            target_mac=mac,
            output_file=output_file
        )
        
        # Update capture record
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE captures
            SET file_path = ?, file_size_bytes = ?, ended_at = ?
            WHERE id = ?
        """, (
            result.get('file_path'),
            result.get('file_size_bytes', 0),
            datetime.now().isoformat(),
            capture_id
        ))
        
        conn.commit()
        conn.close()
    
    def _capture_ble(self, capture_id: int, mac: str, duration: int):
        """Execute BLE capture"""
        output_file = str(self.capture_dir / f"ble_{capture_id}_{mac.replace(':', '')}.log")
        
        result = self.ble_handler.sniff(
            duration=duration,
            target_mac=mac,
            output_file=output_file
        )
        
        # Update capture record
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE captures
            SET file_path = ?, file_size_bytes = ?, packet_count = ?, ended_at = ?
            WHERE id = ?
        """, (
            result.get('file_path'),
            result.get('file_size_bytes', 0),
            result.get('packet_count', 0),
            datetime.now().isoformat(),
            capture_id
        ))
        
        conn.commit()
        conn.close()
    
    def analyze_capture(self, capture_id: int) -> Dict:
        """
        Analyze a completed capture for interesting findings
        
        Args:
            capture_id: Capture ID to analyze
        
        Returns:
            Analysis results
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM captures WHERE id = ?
        """, (capture_id,))
        
        capture = cursor.fetchone()
        if not capture:
            conn.close()
            return {"error": "Capture not found"}
        
        findings = []
        summary = ""
        
        # Basic analysis based on capture type
        if capture['capture_type'] == 'wifi':
            findings, summary = self._analyze_wifi_capture(capture)
        elif capture['capture_type'] == 'ble':
            findings, summary = self._analyze_ble_capture(capture)
        
        # Update capture with findings
        cursor.execute("""
            UPDATE captures
            SET interesting_findings = ?, summary = ?, analyzed = 1
            WHERE id = ?
        """, (
            json.dumps(findings),
            summary,
            capture_id
        ))
        
        conn.commit()
        conn.close()
        
        return {
            "capture_id": capture_id,
            "findings": findings,
            "summary": summary
        }
    
    def _analyze_wifi_capture(self, capture: sqlite3.Row) -> tuple:
        """Analyze WiFi pcap file"""
        findings = []
        
        # Check file size
        file_size = capture['file_size_bytes'] or 0
        if file_size == 0:
            findings.append({
                "type": "no_traffic",
                "description": "No packets captured",
                "severity": "low"
            })
            summary = "No WiFi traffic detected from device"
        elif file_size < 1000:
            findings.append({
                "type": "low_traffic",
                "description": f"Only {file_size} bytes captured",
                "severity": "low"
            })
            summary = "Minimal WiFi activity detected"
        else:
            findings.append({
                "type": "traffic_detected",
                "description": f"{file_size} bytes of traffic captured",
                "severity": "info"
            })
            summary = f"WiFi traffic captured ({file_size} bytes)"
        
        # TODO: Use tshark or scapy for deeper analysis
        # - Protocol breakdown (TCP, UDP, HTTP, HTTPS, DNS)
        # - Destination IPs and domains
        # - Suspicious patterns
        
        return findings, summary
    
    def _analyze_ble_capture(self, capture: sqlite3.Row) -> tuple:
        """Analyze BLE capture file"""
        findings = []
        
        packet_count = capture['packet_count'] or 0
        if packet_count == 0:
            findings.append({
                "type": "no_packets",
                "description": "No BLE packets captured",
                "severity": "low"
            })
            summary = "No BLE activity detected"
        else:
            findings.append({
                "type": "packets_detected",
                "description": f"{packet_count} BLE packets captured",
                "severity": "info"
            })
            summary = f"BLE activity detected ({packet_count} packets)"
        
        # TODO: Parse BLE advertising data
        # - Device name changes
        # - Service UUIDs
        # - Manufacturer data
        # - Connection attempts
        
        return findings, summary
    
    def get_capture(self, capture_id: int) -> Optional[Dict]:
        """Get capture details"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM captures WHERE id = ?", (capture_id,))
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        return dict(row)
    
    def list_captures(self, mac: Optional[str] = None, limit: int = 50) -> List[Dict]:
        """List recent captures"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if mac:
            cursor.execute("""
                SELECT * FROM captures 
                WHERE mac = ?
                ORDER BY started_at DESC
                LIMIT ?
            """, (mac, limit))
        else:
            cursor.execute("""
                SELECT * FROM captures 
                ORDER BY started_at DESC
                LIMIT ?
            """, (limit,))
        
        captures = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        return captures


# =====================================================
#  CLI TESTING
# =====================================================
if __name__ == "__main__":
    import sys
    
    manager = CaptureManager()
    
    if len(sys.argv) < 3:
        print("Usage: python capture_manager.py <mac> <type> [duration]")
        print("  type: wifi, ble, both")
        print("  duration: seconds (default 60)")
        sys.exit(1)
    
    mac = sys.argv[1]
    capture_type = sys.argv[2]
    duration = int(sys.argv[3]) if len(sys.argv) > 3 else 60
    
    print(f"Starting {capture_type} capture for {mac} ({duration}s)...")
    capture_id = manager.start_capture(mac, capture_type, duration, "cli")
    
    print(f"Capture ID: {capture_id}")
    print("Analyzing...")
    
    result = manager.analyze_capture(capture_id)
    print(f"\nFindings: {json.dumps(result, indent=2)}")

