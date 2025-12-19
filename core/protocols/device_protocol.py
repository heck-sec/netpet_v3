#!/usr/bin/env python3
"""
NetPet DeviceProtocol - Single Entry Point for ALL Device Operations

This is the GATEKEEPER. NO command should write to devices, device_classifications,
device_details, or device_trust tables directly. Everything flows through here.

The Protocol:
1. VALIDATES all input data
2. CALLS appropriate engines (Confidence, Prediction, Intelligence)
3. WRITES to database with proper schema
4. RETURNS validated Device objects

Usage:
    from core.protocols import DeviceProtocol
    
    dp = DeviceProtocol()
    device = dp.get_or_create(mac='AA:BB:CC:DD:EE:FF')
    dp.classify(device.id, device_type='mobile', confidence=0.85)
    dp.update_name(device.id, name='iPhone')
"""

import sqlite3
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

DB_PATH = '/opt/netpet/db/grimoire.db'


@dataclass
class Device:
    """Validated device object returned by protocol"""
    id: int
    mac: str
    uid: str  # Last 4 of MAC, UPPERCASE
    ip: Optional[str] = None
    hostname: Optional[str] = None
    vendor: Optional[str] = None
    device_type: Optional[str] = None
    custom_name: Optional[str] = None
    confidence: float = 0.0
    trust_level: int = 5  # 1-10 scale
    trust_status: str = 'unknown'  # personal/trusted/known/unknown/suspicious/blocked
    is_physical: bool = True
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None
    signals: Dict = field(default_factory=dict)  # {wifi: [], ble: [], arp: []}


class DeviceProtocol:
    """
    Single entry point for ALL device operations.
    Engines are called HERE, not in commands.
    """
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._init_engines()
    
    def _init_engines(self):
        """Initialize available engines"""
        self.confidence_engine = None
        self.prediction_engine = None
        self.intelligence_engine = None
        
        try:
            from core.confidence_engine import ConfidenceEngine
            self.confidence_engine = ConfidenceEngine()
            logger.info("ConfidenceEngine loaded")
        except ImportError as e:
            logger.warning(f"ConfidenceEngine not available: {e}")
        
        try:
            from core.prediction_engine import PredictionEngine
            self.prediction_engine = PredictionEngine(self.db_path)
            logger.info("PredictionEngine loaded")
        except ImportError as e:
            logger.warning(f"PredictionEngine not available: {e}")
        
        try:
            from core.intelligence_engine import IntelligenceEngine
            self.intelligence_engine = IntelligenceEngine(self.db_path)
            logger.info("IntelligenceEngine loaded")
        except ImportError as e:
            logger.warning(f"IntelligenceEngine not available: {e}")
    
    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _mac_to_uid(self, mac: str) -> str:
        """Convert MAC to 4-char UID (UPPERCASE)"""
        clean = mac.replace(':', '').replace('-', '')
        return clean[-4:].upper()
    
    # =========================================================
    #  CORE OPERATIONS - The only way to touch device tables
    # =========================================================
    
    def get_by_id(self, device_id: int) -> Optional[Device]:
        """Get device by ID"""
        conn = self._get_conn()
        cursor = conn.execute("""
            SELECT d.*,
                   dc.device_type, dc.confidence, dc.classified_by,
                   dd.custom_name, dd.purpose, dd.notes,
                   dt.trust_level, dt.trust_status
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            WHERE d.id = ?
        """, (device_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return self._row_to_device(row)
    
    def get_by_mac(self, mac: str) -> Optional[Device]:
        """Get device by MAC address (case-insensitive)"""
        mac_clean = mac.upper().replace('-', ':')
        conn = self._get_conn()
        cursor = conn.execute("""
            SELECT d.*,
                   dc.device_type, dc.confidence, dc.classified_by,
                   dd.custom_name, dd.purpose, dd.notes,
                   dt.trust_level, dt.trust_status
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            WHERE UPPER(d.mac) = ?
        """, (mac_clean,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return self._row_to_device(row)
    
    def get_by_uid(self, uid: str) -> Optional[Device]:
        """Get device by 4-char UID (case-insensitive)"""
        uid_upper = uid.upper()
        conn = self._get_conn()
        cursor = conn.execute("""
            SELECT d.*,
                   dc.device_type, dc.confidence, dc.classified_by,
                   dd.custom_name, dd.purpose, dd.notes,
                   dt.trust_level, dt.trust_status
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            WHERE UPPER(d.uid) = ?
        """, (uid_upper,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return self._row_to_device(row)
    
    def resolve(self, identifier: str) -> Optional[Device]:
        """Resolve device by name, UID, or MAC (priority order)"""
        # Try by custom name first
        conn = self._get_conn()
        cursor = conn.execute("""
            SELECT d.id FROM devices d
            JOIN device_details dd ON d.id = dd.device_id
            WHERE LOWER(dd.custom_name) = LOWER(?)
        """, (identifier,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return self.get_by_id(row['id'])
        
        # Try UID (4 chars)
        if len(identifier) == 4:
            device = self.get_by_uid(identifier)
            if device:
                return device
        
        # Try MAC
        if ':' in identifier or len(identifier) >= 12:
            return self.get_by_mac(identifier)

        return None

    def get_or_create(self, mac: str, ip: str = None, hostname: str = None,
                      vendor: str = None, source: str = 'unknown') -> Device:
        """
        Get existing device or create new one.
        This is THE way to register a device - engines are called here.
        """
        # Check if exists
        existing = self.get_by_mac(mac)
        if existing:
            # Update last_seen and any new info
            self._update_sighting(existing.id, ip, hostname)
            return self.get_by_id(existing.id)

        # Create new device
        uid = self._mac_to_uid(mac)
        mac_clean = mac.upper().replace('-', ':')
        now = datetime.now().isoformat()

        conn = self._get_conn()
        cursor = conn.execute("""
            INSERT INTO devices (mac, uid, ip, hostname, vendor, first_seen, last_seen, is_physical, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
        """, (mac_clean, uid, ip, hostname, vendor, now, now, source))
        device_id = cursor.lastrowid
        conn.commit()
        conn.close()

        logger.info(f"Created device {uid} ({mac_clean}) from {source}")

        # Run engines for initial classification
        device = self.get_by_id(device_id)
        self._run_initial_classification(device)

        return self.get_by_id(device_id)

    def _update_sighting(self, device_id: int, ip: str = None, hostname: str = None):
        """Update device last_seen and optional IP/hostname"""
        conn = self._get_conn()
        now = datetime.now().isoformat()

        if ip or hostname:
            conn.execute("""
                UPDATE devices SET last_seen = ?,
                    ip = COALESCE(?, ip),
                    hostname = COALESCE(?, hostname)
                WHERE id = ?
            """, (now, ip, hostname, device_id))
        else:
            conn.execute("UPDATE devices SET last_seen = ? WHERE id = ?", (now, device_id))

        conn.commit()
        conn.close()

    def _run_initial_classification(self, device: Device):
        """Run engines on new device for initial classification"""
        if not device:
            return

        # Gather signals for confidence engine
        signals = {}

        if device.vendor:
            signals['mac_vendor'] = device.vendor
        if device.hostname:
            signals['hostname'] = device.hostname

        # Use ConfidenceEngine if available
        if self.confidence_engine and signals:
            try:
                result = self.confidence_engine.calculate_confidence(signals)
                if result and result.get('device_type'):
                    self.classify(
                        device.id,
                        device_type=result['device_type'],
                        confidence=result.get('confidence', 0.5),
                        source='confidence_engine'
                    )
            except Exception as e:
                logger.error(f"ConfidenceEngine failed: {e}")

        # Use IntelligenceEngine for deeper analysis if available
        if self.intelligence_engine:
            try:
                # This populates additional device details
                self.intelligence_engine.analyze_device(device.mac)
            except Exception as e:
                logger.debug(f"IntelligenceEngine analysis: {e}")

    def classify(self, device_id: int, device_type: str, confidence: float = 0.5,
                 source: str = 'manual', force: bool = False) -> bool:
        """
        Classify a device. ONLY way to write to device_classifications.

        Rules:
        - Never overwrite 'unknown' with existing real type (unless force)
        - Higher confidence wins
        - Manual classification always wins
        """
        if not device_type or device_type == 'unknown':
            logger.warning(f"Rejecting classification of device {device_id} as 'unknown'")
            return False

        conn = self._get_conn()

        # Check existing classification
        cursor = conn.execute("""
            SELECT device_type, confidence, classified_by, is_locked
            FROM device_classifications WHERE device_id = ?
        """, (device_id,))
        existing = cursor.fetchone()

        if existing:
            # Don't overwrite if locked (unless force)
            if existing['is_locked'] and not force:
                logger.info(f"Device {device_id} is locked, skipping classification")
                conn.close()
                return False

            # Don't overwrite higher confidence (unless manual or force)
            if existing['confidence'] > confidence and source != 'manual' and not force:
                logger.debug(f"Existing confidence {existing['confidence']} > {confidence}")
                conn.close()
                return False

            # Update
            conn.execute("""
                UPDATE device_classifications
                SET device_type = ?, confidence = ?, classified_by = ?, classified_at = ?
                WHERE device_id = ?
            """, (device_type, confidence, source, datetime.now().isoformat(), device_id))
        else:
            # Insert
            conn.execute("""
                INSERT INTO device_classifications (device_id, device_type, confidence, classified_by, classified_at)
                VALUES (?, ?, ?, ?, ?)
            """, (device_id, device_type, confidence, source, datetime.now().isoformat()))

        conn.commit()
        conn.close()
        logger.info(f"Classified device {device_id} as {device_type} ({confidence:.0%})")
        return True

    def update_name(self, device_id: int, name: str) -> bool:
        """Set custom name for device. ONLY way to write custom_name."""
        conn = self._get_conn()

        # Upsert into device_details
        conn.execute("""
            INSERT INTO device_details (device_id, custom_name)
            VALUES (?, ?)
            ON CONFLICT(device_id) DO UPDATE SET custom_name = ?
        """, (device_id, name, name))

        conn.commit()
        conn.close()
        logger.info(f"Named device {device_id} as '{name}'")
        return True

    def set_trust(self, device_id: int, trust_status: str, trust_level: int = 5) -> bool:
        """Set trust status. ONLY way to write to device_trust."""
        valid_statuses = ['personal', 'trusted', 'known', 'unknown', 'suspicious', 'blocked']
        if trust_status not in valid_statuses:
            logger.error(f"Invalid trust status: {trust_status}")
            return False

        conn = self._get_conn()
        conn.execute("""
            INSERT INTO device_trust (device_id, trust_level, trust_status)
            VALUES (?, ?, ?)
            ON CONFLICT(device_id) DO UPDATE SET trust_level = ?, trust_status = ?
        """, (device_id, trust_level, trust_status, trust_level, trust_status))
        conn.commit()
        conn.close()
        return True

    # =========================================================
    #  QUERY METHODS
    # =========================================================

    def list_devices(self, filter_type: str = None, online_only: bool = False,
                     limit: int = 50) -> List[Device]:
        """List devices with optional filtering"""
        conn = self._get_conn()

        query = """
            SELECT d.*,
                   dc.device_type, dc.confidence, dc.classified_by,
                   dd.custom_name, dd.purpose, dd.notes,
                   dt.trust_level, dt.trust_status
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            WHERE d.is_physical = 1
        """
        params = []

        if filter_type:
            query += " AND dc.device_type = ?"
            params.append(filter_type)

        if online_only:
            query += " AND d.last_seen > datetime('now', '-5 minutes')"

        query += " ORDER BY d.last_seen DESC LIMIT ?"
        params.append(limit)

        cursor = conn.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        return [self._row_to_device(row) for row in rows]

    def _row_to_device(self, row: sqlite3.Row) -> Device:
        """Convert DB row to Device object"""
        # Convert row to dict for safe access
        row_dict = dict(row)
        return Device(
            id=row_dict['id'],
            mac=row_dict['mac'],
            uid=row_dict['uid'].upper() if row_dict.get('uid') else self._mac_to_uid(row_dict['mac']),
            ip=row_dict.get('ip'),
            hostname=row_dict.get('hostname'),
            vendor=row_dict.get('vendor'),
            device_type=row_dict.get('device_type'),
            custom_name=row_dict.get('custom_name'),
            confidence=row_dict.get('confidence') or 0.0,
            trust_level=row_dict.get('trust_level') or 5,
            trust_status=row_dict.get('trust_status') or 'unknown',
            is_physical=bool(row_dict.get('is_physical', True)),
            first_seen=row_dict.get('first_seen'),
            last_seen=row_dict.get('last_seen'),
        )

