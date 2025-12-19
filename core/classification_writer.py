#!/usr/bin/env python3
"""
NetPet Classification Writer - THE ONLY WAY TO WRITE CLASSIFICATIONS

CRITICAL: ALL classification writes MUST go through this module.
NO OTHER CODE should directly INSERT/UPDATE device_classifications.

Rules enforced:
1. NEVER write 'unknown' as a device_type (if unknown, keep existing value)
2. ONLY human actions can set is_locked=1
3. All writes are logged to classification_audit_log
4. Automated scanners can NEVER overwrite locked classifications

Valid human sources (can lock):
- 'user' - direct user classification via /classify command
- 'user_classify' - classification via interactive flow

Invalid sources (NEVER lock, CANNOT write 'unknown'):
- 'auto', 'arp_scanner', 'passive_monitor', 'intelligence_engine', etc.
"""

import sqlite3
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

DB_PATH = "/opt/netpet/db/grimoire.db"

# ONLY these sources can lock classifications (human action)
HUMAN_SOURCES = {'user', 'user_classify'}


def write_classification(
    device_id: int,
    device_type: str,
    confidence: float,
    source: str,
    ownership: Optional[str] = None,
    relationship: Optional[str] = None,
    notes: Optional[str] = None,
    force_lock: bool = False
) -> bool:
    """
    THE ONLY FUNCTION THAT WRITES TO device_classifications.
    
    Args:
        device_id: The device ID to classify
        device_type: The classification type (e.g., 'mobile', 'iot', 'computer')
        confidence: Confidence score 0.0-1.0
        source: Who/what is making this classification
        ownership: Optional ownership (personal, work, friend, enemy)
        relationship: Optional relationship type
        notes: Optional notes about classification
        force_lock: If True AND source is human, lock the classification
    
    Returns:
        True if classification was written, False if skipped
    
    CRITICAL RULES:
    1. If device_type is 'unknown', empty, or None -> DO NOT WRITE, return False
    2. If source is not in HUMAN_SOURCES -> NEVER set is_locked=1
    3. If existing is_locked=1 and source is automated -> DO NOT WRITE
    4. ALL writes are logged to classification_audit_log
    """
    # RULE 1: NEVER write 'unknown'
    if not device_type or device_type.lower() in ('unknown', '', 'none'):
        logger.warning(f"BLOCKED: Attempted to write 'unknown' to device {device_id} from {source}")
        return False
    
    # Determine if this is a human action
    is_human = source in HUMAN_SOURCES
    should_lock = is_human and force_lock
    
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute('PRAGMA journal_mode=WAL')
    cursor = conn.cursor()
    
    try:
        # Get current classification
        cursor.execute("""
            SELECT device_type, confidence, is_locked, classified_by
            FROM device_classifications
            WHERE device_id = ?
        """, (device_id,))
        existing = cursor.fetchone()
        
        old_type = existing[0] if existing else None
        old_confidence = existing[1] if existing else 0.0
        is_locked = existing[2] if existing else 0
        old_source = existing[3] if existing else None
        
        # RULE 3: If locked and source is automated, DO NOT WRITE
        if is_locked == 1 and not is_human:
            logger.info(f"BLOCKED: Automated source '{source}' cannot overwrite locked device {device_id}")
            conn.close()
            return False
        
        # Write the classification
        if existing:
            cursor.execute("""
                UPDATE device_classifications
                SET device_type = ?,
                    confidence = ?,
                    ownership = COALESCE(?, ownership),
                    relationship = COALESCE(?, relationship),
                    classified_by = ?,
                    classified_at = CURRENT_TIMESTAMP,
                    is_locked = ?,
                    notes = COALESCE(?, notes)
                WHERE device_id = ?
            """, (device_type, confidence, ownership, relationship, source,
                  1 if should_lock else is_locked, notes, device_id))
        else:
            cursor.execute("""
                INSERT INTO device_classifications 
                (device_id, device_type, confidence, ownership, relationship, classified_by, is_locked, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (device_id, device_type, confidence, ownership, relationship, source,
                  1 if should_lock else 0, notes))
        
        # Log to audit table
        _log_audit(cursor, device_id, old_type, device_type, old_confidence, confidence,
                   old_source, source, is_locked, should_lock)
        
        conn.commit()
        logger.info(f"Classification written: device={device_id} type={device_type} conf={confidence:.2f} source={source}")

        # Notify prediction engine of classification (for learning)
        if is_human:
            _notify_prediction_engine(device_id, device_type, ownership, source)

        return True
        
    except Exception as e:
        logger.error(f"Failed to write classification for device {device_id}: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


def _notify_prediction_engine(device_id: int, device_type: str, ownership: Optional[str], source: str):
    """Notify prediction engine when human classifies a device"""
    try:
        from core.prediction_engine import PredictionEngine
        engine = PredictionEngine()
        engine.mark_device_classified(device_id, device_type, ownership, source)
        logger.debug(f"Prediction engine notified of classification: device={device_id}")
    except ImportError:
        logger.debug("Prediction engine not available")
    except Exception as e:
        logger.warning(f"Failed to notify prediction engine: {e}")


def _log_audit(cursor, device_id, old_type, new_type, old_conf, new_conf, old_source, new_source, was_locked, now_locked):
    """Log classification change to audit table"""
    try:
        cursor.execute("""
            INSERT INTO classification_audit_log
            (device_id, old_type, new_type, old_confidence, new_confidence,
             old_source, new_source, was_locked, now_locked, changed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (device_id, old_type, new_type, old_conf, new_conf, old_source, new_source, was_locked, now_locked))
    except sqlite3.OperationalError:
        # Table might not exist yet - create it
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS classification_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id INTEGER NOT NULL,
                old_type TEXT,
                new_type TEXT,
                old_confidence REAL,
                new_confidence REAL,
                old_source TEXT,
                new_source TEXT,
                was_locked INTEGER,
                now_locked INTEGER,
                changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (device_id) REFERENCES devices(id)
            )
        """)
        cursor.execute("""
            INSERT INTO classification_audit_log
            (device_id, old_type, new_type, old_confidence, new_confidence,
             old_source, new_source, was_locked, now_locked, changed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (device_id, old_type, new_type, old_conf, new_conf, old_source, new_source, was_locked, now_locked))

def lock_classification(device_id: int, source: str = 'user') -> bool:
    """
    Lock a classification so automated scanners cannot change it.
    ONLY human sources can lock.
    """
    if source not in HUMAN_SOURCES:
        logger.warning(f"BLOCKED: Non-human source '{source}' cannot lock device {device_id}")
        return False

    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE device_classifications SET is_locked = 1 WHERE device_id = ?", (device_id,))
        conn.commit()
        logger.info(f"Device {device_id} locked by {source}")
        return True
    except Exception as e:
        logger.error(f"Failed to lock device {device_id}: {e}")
        return False
    finally:
        conn.close()


def unlock_classification(device_id: int, source: str = 'user') -> bool:
    """Unlock a classification (only human sources can unlock)."""
    if source not in HUMAN_SOURCES:
        logger.warning(f"BLOCKED: Non-human source '{source}' cannot unlock device {device_id}")
        return False

    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE device_classifications SET is_locked = 0 WHERE device_id = ?", (device_id,))
        conn.commit()
        logger.info(f"Device {device_id} unlocked by {source}")
        return True
    except Exception as e:
        logger.error(f"Failed to unlock device {device_id}: {e}")
        return False
    finally:
        conn.close()


def is_classification_locked(device_id: int) -> bool:
    """Check if a device's classification is locked."""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute("SELECT is_locked FROM device_classifications WHERE device_id = ?", (device_id,))
    row = cursor.fetchone()
    conn.close()
    return row[0] == 1 if row else False


def get_device_id_by_mac(mac: str) -> Optional[int]:
    """Get device ID from MAC address."""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    # Normalize MAC for comparison
    clean_mac = mac.upper().replace(':', '').replace('-', '')
    cursor.execute("""
        SELECT id FROM devices
        WHERE UPPER(REPLACE(mac, ':', '')) = ?
    """, (clean_mac,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None


def get_device_id_by_uid(uid: str) -> Optional[int]:
    """Get device ID from 4-char UID (last 4 of MAC)."""
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id FROM devices
        WHERE UPPER(SUBSTR(REPLACE(mac, ':', ''), -4)) = UPPER(?)
    """, (uid,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else None
