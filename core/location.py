#!/usr/bin/env python3
"""
NetPet Location System
Handles location mapping, baselines, and anomaly detection
Works with existing database schema
"""

import sqlite3
import json
from typing import Dict, List, Optional, Tuple
from datetime import datetime

class LocationManager:
    """Manages location baselines and device expectations"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def create_location(self, name: str, description: str = "") -> int:
        """
        Create a new location and take baseline scan
        
        Args:
            name: Location name (e.g., "home", "work")
            description: Optional description
        
        Returns:
            location_id
        """
        conn = self.get_connection()
        
        try:
            # Get current devices as baseline (NORMALIZED SCHEMA - use v_devices_full)
            cursor = conn.execute("""
                SELECT mac, hostname, vendor, device_type as classification, last_seen
                FROM v_devices_full
                WHERE datetime(last_seen) > datetime('now', '-10 minutes')
            """)

            current_devices = [dict(row) for row in cursor.fetchall()]
            device_count = len(current_devices)
            
            # Create scan record
            cursor = conn.execute("""
                INSERT INTO scans (timestamp, scan_type, device_count, location, notes)
                VALUES (datetime('now'), 'baseline', ?, ?, ?)
            """, (device_count, name, description))
            scan_id = cursor.lastrowid
            
            # Create location (check if table exists first)
            try:
                cursor = conn.execute("""
                    INSERT INTO locations (name, anchor_scan_id, created_at)
                    VALUES (?, ?, datetime('now'))
                """, (name, scan_id))
                location_id = cursor.lastrowid
            except sqlite3.OperationalError:
                # If locations table doesn't have these columns, use simpler insert
                cursor = conn.execute("""
                    INSERT INTO locations (name, created_at)
                    VALUES (?, datetime('now'))
                """, (name,))
                location_id = cursor.lastrowid
            
            # Map all current devices to this location
            for device in current_devices:
                mac = device['mac']
                
                # Add to device_locations
                conn.execute("""
                    INSERT OR REPLACE INTO device_locations 
                    (mac, location, confidence, last_seen, expected, first_seen_at_location, appearance_count)
                    VALUES (?, ?, 1.0, datetime('now'), 1, datetime('now'), 1)
                """, (mac, name))
            
            conn.commit()
            return location_id
            
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()
    
    def get_location(self, name: str) -> Optional[Dict]:
        """Get location details"""
        conn = self.get_connection()
        cursor = conn.execute("""
            SELECT * FROM locations WHERE name = ?
        """, (name,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            location = dict(row)
            # Get device count
            conn2 = self.get_connection()
            cursor2 = conn2.execute("""
                SELECT COUNT(*) as count FROM device_locations 
                WHERE location = ? AND expected = 1
            """, (name,))
            location['expected_devices'] = cursor2.fetchone()['count']
            conn2.close()
            return location
        
        return None
    
    def list_locations(self) -> List[Dict]:
        """Get all locations"""
        conn = self.get_connection()
        cursor = conn.execute("""
            SELECT l.*, COUNT(dl.mac) as device_count
            FROM locations l
            LEFT JOIN device_locations dl ON l.name = dl.location AND dl.expected = 1
            GROUP BY l.name
            ORDER BY l.created_at DESC
        """)
        
        locations = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return locations
    
    def get_expected_devices(self, location: str) -> List[Dict]:
        """Get devices expected at this location"""
        conn = self.get_connection()
        cursor = conn.execute("""
            SELECT 
                dl.mac,
                dl.confidence,
                dl.last_seen,
                dl.appearance_count,
                d.hostname,
                d.vendor,
                d.classification
            FROM device_locations dl
            JOIN devices d ON dl.mac = d.mac
            WHERE dl.location = ? AND dl.expected = 1
            ORDER BY dl.confidence DESC, dl.appearance_count DESC
        """, (location,))
        
        devices = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return devices
    
    def compare_to_baseline(self, location: str) -> Dict:
        """
        Compare current devices to location baseline
        
        Args:
            location: Location name
        
        Returns:
            {
                'location': str,
                'expected_count': int,
                'current_count': int,
                'matched': [...],
                'new': [...],
                'missing': [...]
            }
        """
        conn = self.get_connection()
        
        # Get expected devices
        expected_macs = set()
        cursor = conn.execute("""
            SELECT mac FROM device_locations
            WHERE location = ? AND expected = 1 AND confidence > 0.5
        """, (location,))
        
        for row in cursor.fetchall():
            expected_macs.add(row['mac'])
        
        # Get current devices (seen in last 5 minutes)
        current_macs = set()
        current_devices = {}
        
        cursor = conn.execute("""
            SELECT mac, hostname, vendor, device_type as classification, last_seen
            FROM v_devices_full
            WHERE datetime(last_seen) > datetime('now', '-5 minutes')
        """)

        for row in cursor.fetchall():
            mac = row['mac']
            current_macs.add(mac)
            current_devices[mac] = dict(row)

        conn.close()
        
        # Calculate differences
        matched_macs = expected_macs & current_macs
        new_macs = current_macs - expected_macs
        missing_macs = expected_macs - current_macs
        
        # Build detailed results
        matched = [current_devices.get(mac, {'mac': mac}) for mac in matched_macs]
        new = [current_devices.get(mac, {'mac': mac}) for mac in new_macs]
        
        # Get details for missing devices
        missing = []
        if missing_macs:
            conn2 = self.get_connection()
            placeholders = ','.join('?' * len(missing_macs))
            cursor2 = conn2.execute(f"""
                SELECT mac, hostname, vendor, device_type as classification
                FROM v_devices_full
                WHERE mac IN ({placeholders})
            """, tuple(missing_macs))

            missing = [dict(row) for row in cursor2.fetchall()]
            conn2.close()
        
        return {
            'location': location,
            'expected_count': len(expected_macs),
            'current_count': len(current_macs),
            'matched': matched,
            'new': new,
            'missing': missing
        }
    
    def update_device_at_location(self, mac: str, location: str):
        """Update device presence at location"""
        conn = self.get_connection()
        
        # Check if device-location exists
        cursor = conn.execute("""
            SELECT * FROM device_locations
            WHERE mac = ? AND location = ?
        """, (mac, location))
        
        existing = cursor.fetchone()
        
        if existing:
            # Update existing
            conn.execute("""
                UPDATE device_locations
                SET last_seen = datetime('now'),
                    appearance_count = appearance_count + 1,
                    confidence = MIN(1.0, confidence + 0.1)
                WHERE mac = ? AND location = ?
            """, (mac, location))
        else:
            # Create new
            conn.execute("""
                INSERT INTO device_locations
                (mac, location, confidence, last_seen, expected, first_seen_at_location, appearance_count)
                VALUES (?, ?, 0.5, datetime('now'), 0, datetime('now'), 1)
            """, (mac, location))
        
        conn.commit()
        conn.close()
    
    def decay_confidence(self, days: int = 30):
        """
        Decay confidence for devices not seen recently
        Formula: confidence = confidence * (0.95 ^ days_since_seen)
        """
        conn = self.get_connection()
        
        # Decay based on time
        conn.execute("""
            UPDATE device_locations
            SET confidence = confidence * POWER(0.95, 
                CAST((julianday('now') - julianday(last_seen)) AS INTEGER)
            )
            WHERE datetime(last_seen) < datetime('now', '-1 day')
        """)
        
        # Mark as not expected if confidence drops too low
        conn.execute("""
            UPDATE device_locations
            SET expected = 0
            WHERE confidence < 0.3
        """)
        
        conn.commit()
        conn.close()

# =====================================================
#  CLI TESTING
# =====================================================
if __name__ == "__main__":
    manager = LocationManager()
    
    print("📍 NetPet Location Manager\n")
    
    # List locations
    locations = manager.list_locations()
    
    if locations:
        print("Existing locations:")
        for loc in locations:
            print(f"  • {loc['name']} ({loc['device_count']} devices)")
    else:
        print("No locations mapped yet")
        print("\nTo create: manager.create_location('home')")