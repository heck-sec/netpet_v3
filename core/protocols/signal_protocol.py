#!/usr/bin/env python3
"""
NetPet SignalProtocol - Single Entry Point for ALL Signal Registration

This handles WiFi, BLE, ARP, and other raw signals. Signals flow through here
and get linked to devices via DeviceProtocol.

The Protocol:
1. VALIDATES signal data
2. WRITES to appropriate signal table (wifi_scans, ble_sightings, arp_scans)
3. CORRELATES to existing device or creates new one via DeviceProtocol
4. TRIGGERS prediction/anomaly engines
5. RETURNS signal + linked device

Usage:
    from core.protocols import SignalProtocol
    
    sp = SignalProtocol()
    sp.register_ble(mac='AA:BB:CC:DD:EE:FF', rssi=-65, name='iPhone')
    sp.register_wifi(bssid='11:22:33:44:55:66', ssid='MyNetwork', rssi=-50)
    sp.register_arp(mac='AA:BB:CC:DD:EE:FF', ip='192.168.1.100')
"""

import sqlite3
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass

logger = logging.getLogger(__name__)

DB_PATH = '/opt/netpet/db/grimoire.db'


@dataclass
class Signal:
    """Validated signal object"""
    id: int
    signal_type: str  # 'wifi', 'ble', 'arp', 'probe'
    mac: str
    uid: str
    rssi: Optional[int] = None
    name: Optional[str] = None  # SSID or BLE name
    ip: Optional[str] = None
    seen_at: str = None
    device_id: Optional[int] = None  # Linked device


class SignalProtocol:
    """
    Single entry point for ALL signal registration.
    Signals are raw observations - they get linked to devices.
    """
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_device_protocol()
        self._init_engines()
    
    def _init_device_protocol(self):
        """Initialize DeviceProtocol for linking"""
        try:
            from core.protocols.device_protocol import DeviceProtocol
            self.device_protocol = DeviceProtocol(self.db_path)
        except ImportError:
            # Fallback - try relative import
            try:
                from .device_protocol import DeviceProtocol
                self.device_protocol = DeviceProtocol(self.db_path)
            except ImportError:
                logger.error("DeviceProtocol not available!")
                self.device_protocol = None
    
    def _init_engines(self):
        """Initialize prediction engine for anomaly detection"""
        self.prediction_engine = None
        try:
            from core.prediction_engine import PredictionEngine
            self.prediction_engine = PredictionEngine(self.db_path)
        except ImportError:
            pass
    
    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _mac_to_uid(self, mac: str) -> str:
        """Convert MAC to 4-char UID (UPPERCASE)"""
        clean = mac.replace(':', '').replace('-', '')
        return clean[-4:].upper()
    
    # =========================================================
    #  BLE SIGNALS
    # =========================================================
    
    def register_ble(self, mac: str, rssi: int = None, name: str = None,
                     adapter: str = 'hci0', services: List[str] = None) -> Signal:
        """
        Register a BLE sighting. THE way to write to ble_sightings.
        
        Flow:
        1. Write to ble_sightings table
        2. Try to link to existing device
        3. If no device, create one via DeviceProtocol
        4. Return Signal with device_id
        """
        mac_clean = mac.upper().replace('-', ':')
        uid = self._mac_to_uid(mac)
        now = datetime.now().isoformat()
        
        conn = self._get_conn()
        
        # Insert signal
        cursor = conn.execute("""
            INSERT INTO ble_sightings (mac, name, rssi, seen_at, adapter)
            VALUES (?, ?, ?, ?, ?)
        """, (mac_clean, name, rssi, now, adapter))
        signal_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        # Link to device
        device_id = self._link_to_device(mac_clean, signal_type='ble', name=name)
        
        # Store service UUIDs if provided
        if services and device_id:
            self._store_ble_services(device_id, services)
        
        logger.debug(f"BLE signal: {uid} rssi={rssi} device={device_id}")
        
        return Signal(
            id=signal_id,
            signal_type='ble',
            mac=mac_clean,
            uid=uid,
            rssi=rssi,
            name=name,
            seen_at=now,
            device_id=device_id
        )
    
    def _store_ble_services(self, device_id: int, services: List[str]):
        """Store BLE service UUIDs for device"""
        conn = self._get_conn()
        for service_uuid in services:
            conn.execute("""
                INSERT OR IGNORE INTO ble_services (device_id, service_uuid, seen_at)
                VALUES (?, ?, ?)
            """, (device_id, service_uuid, datetime.now().isoformat()))
        conn.commit()
        conn.close()
    
    # =========================================================
    #  WIFI SIGNALS
    # =========================================================
    
    def register_wifi(self, bssid: str, ssid: str = None, rssi: int = None,
                      channel: int = None, encryption: str = None,
                      is_client: bool = False) -> Signal:
        """
        Register a WiFi sighting (AP or client). THE way to write to wifi_scans.
        """
        mac_clean = bssid.upper().replace('-', ':')
        uid = self._mac_to_uid(bssid)
        now = datetime.now().isoformat()

        conn = self._get_conn()

        # Insert signal
        cursor = conn.execute("""
            INSERT INTO wifi_scans (bssid, ssid, rssi, channel, encryption, seen_at, is_client)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (mac_clean, ssid, rssi, channel, encryption, now, 1 if is_client else 0))
        signal_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # Link to device (APs and clients both become devices)
        device_id = self._link_to_device(mac_clean, signal_type='wifi', name=ssid)

        return Signal(
            id=signal_id,
            signal_type='wifi',
            mac=mac_clean,
            uid=uid,
            rssi=rssi,
            name=ssid,
            seen_at=now,
            device_id=device_id
        )

    # =========================================================
    #  ARP SIGNALS (Network presence)
    # =========================================================

    def register_arp(self, mac: str, ip: str, hostname: str = None,
                     vendor: str = None) -> Signal:
        """
        Register an ARP sighting. THE way to write to arp_scans.
        ARP = device is actually ON the network (not just nearby like BLE/WiFi)
        """
        mac_clean = mac.upper().replace('-', ':')
        uid = self._mac_to_uid(mac)
        now = datetime.now().isoformat()

        conn = self._get_conn()

        # Insert signal
        cursor = conn.execute("""
            INSERT INTO arp_scans (mac, ip, hostname, vendor, seen_at)
            VALUES (?, ?, ?, ?, ?)
        """, (mac_clean, ip, hostname, vendor, now))
        signal_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # Link to device - ARP provides IP and hostname
        device_id = self._link_to_device(
            mac_clean,
            signal_type='arp',
            ip=ip,
            hostname=hostname,
            vendor=vendor
        )

        # Check for anomalies if prediction engine available
        if self.prediction_engine and device_id:
            try:
                self._check_anomalies(device_id, 'arp', ip)
            except Exception as e:
                logger.debug(f"Anomaly check failed: {e}")

        return Signal(
            id=signal_id,
            signal_type='arp',
            mac=mac_clean,
            uid=uid,
            ip=ip,
            name=hostname,
            seen_at=now,
            device_id=device_id
        )

    # =========================================================
    #  PROBE REQUESTS (Passive WiFi observation)
    # =========================================================

    def register_probe(self, mac: str, ssid: str = None, rssi: int = None) -> Signal:
        """
        Register a probe request. Passive observation of device searching for networks.
        """
        mac_clean = mac.upper().replace('-', ':')
        uid = self._mac_to_uid(mac)
        now = datetime.now().isoformat()

        conn = self._get_conn()

        # Insert signal
        cursor = conn.execute("""
            INSERT INTO probe_requests (mac, ssid, rssi, seen_at)
            VALUES (?, ?, ?, ?)
        """, (mac_clean, ssid, rssi, now))
        signal_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # Link to device
        device_id = self._link_to_device(mac_clean, signal_type='probe')

        return Signal(
            id=signal_id,
            signal_type='probe',
            mac=mac_clean,
            uid=uid,
            rssi=rssi,
            name=ssid,
            seen_at=now,
            device_id=device_id
        )

    # =========================================================
    #  DEVICE LINKING - The magic happens here
    # =========================================================

    def _link_to_device(self, mac: str, signal_type: str,
                        ip: str = None, hostname: str = None,
                        name: str = None, vendor: str = None) -> Optional[int]:
        """
        Link signal to device. Creates device if needed via DeviceProtocol.

        This is where signals become devices.
        """
        if not self.device_protocol:
            logger.warning("No DeviceProtocol - cannot link signal to device")
            return None

        # Get or create device
        device = self.device_protocol.get_or_create(
            mac=mac,
            ip=ip,
            hostname=hostname,
            vendor=vendor,
            source=signal_type
        )

        if device:
            return device.id
        return None

    def _check_anomalies(self, device_id: int, signal_type: str, ip: str = None):
        """Check if this signal is anomalous using PredictionEngine"""
        if not self.prediction_engine:
            return

        # Get device prediction
        try:
            # Check if device should be here at this time
            prediction = self.prediction_engine.predict_device_presence(device_id)
            if prediction and prediction.get('expected') == False:
                logger.warning(f"ANOMALY: Device {device_id} unexpected at this time")
                self._log_anomaly(device_id, 'unexpected_presence', f"Device seen but not expected")
        except Exception as e:
            pass  # Prediction engine may not have enough data yet

    def _log_anomaly(self, device_id: int, anomaly_type: str, description: str):
        """Log anomaly to anomaly_log table"""
        conn = self._get_conn()
        conn.execute("""
            INSERT INTO anomaly_log (device_id, anomaly_type, description, detected_at, severity)
            VALUES (?, ?, ?, ?, 'medium')
        """, (device_id, anomaly_type, description, datetime.now().isoformat()))
        conn.commit()
        conn.close()

    # =========================================================
    #  QUERY METHODS
    # =========================================================

    def get_recent_ble(self, minutes: int = 5, min_rssi: int = -90) -> List[Signal]:
        """Get recent BLE signals above RSSI threshold"""
        conn = self._get_conn()
        cursor = conn.execute("""
            SELECT bs.*, d.id as device_id
            FROM ble_sightings bs
            LEFT JOIN devices d ON UPPER(bs.mac) = UPPER(d.mac)
            WHERE bs.seen_at > datetime('now', ?)
            AND (bs.rssi IS NULL OR bs.rssi >= ?)
            ORDER BY bs.rssi DESC
        """, (f'-{minutes} minutes', min_rssi))
        rows = cursor.fetchall()
        conn.close()

        return [Signal(
            id=row['id'],
            signal_type='ble',
            mac=row['mac'],
            uid=self._mac_to_uid(row['mac']),
            rssi=row['rssi'],
            name=row['name'],
            seen_at=row['seen_at'],
            device_id=row['device_id']
        ) for row in rows]

    def get_recent_arp(self, minutes: int = 5) -> List[Signal]:
        """Get recent ARP signals (devices on network)"""
        conn = self._get_conn()
        cursor = conn.execute("""
            SELECT ars.*, d.id as device_id
            FROM arp_scans ars
            LEFT JOIN devices d ON UPPER(ars.mac) = UPPER(d.mac)
            WHERE ars.seen_at > datetime('now', ?)
            ORDER BY ars.seen_at DESC
        """, (f'-{minutes} minutes',))
        rows = cursor.fetchall()
        conn.close()

        return [Signal(
            id=row['id'],
            signal_type='arp',
            mac=row['mac'],
            uid=self._mac_to_uid(row['mac']),
            ip=row['ip'],
            name=row['hostname'],
            seen_at=row['seen_at'],
            device_id=row['device_id']
        ) for row in rows]
