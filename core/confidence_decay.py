"""
Confidence Decay System - Time-weighted confidence management

Rules:
- Devices lose confidence when not seen (-0.001/day by default)
- User-locked devices never decay (is_locked = 1)
- Minimum confidence is 0.1 (never goes to zero)
- Maximum auto-confidence is 0.95
- Anomalies cause -0.1 confidence hit

Usage:
    decay = ConfidenceDecay(db_path)
    decay.run_decay()  # Run daily
"""

import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Optional

class ConfidenceDecay:
    """Manage time-weighted confidence decay for devices"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.decay_rate = 0.001  # Per day
        self.min_confidence = 0.1
        self.max_confidence = 0.95
        self.anomaly_penalty = 0.1
    
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def run_decay(self) -> Dict:
        """
        Run confidence decay on all unlocked devices.
        Call this daily (e.g., from cron or stance scanner).
        
        Returns stats: {decayed: X, unchanged: Y}
        """
        conn = self._get_conn()
        now = datetime.now()
        
        # Get all devices with classifications that aren't locked
        cursor = conn.execute("""
            SELECT dc.device_id, dc.confidence, dc.is_locked, 
                   d.last_seen, d.mac
            FROM device_classifications dc
            JOIN devices d ON dc.device_id = d.id
            WHERE dc.is_locked = 0 OR dc.is_locked IS NULL
        """)
        
        decayed = 0
        unchanged = 0
        
        for row in cursor.fetchall():
            device_id = row['device_id']
            current_conf = row['confidence'] or 0.5
            last_seen_str = row['last_seen']
            
            if not last_seen_str:
                continue
            
            # Parse last_seen (always naive, strip timezone)
            try:
                # Remove timezone info for comparison
                clean_str = last_seen_str.replace('Z', '').split('+')[0].split('-06:00')[0]
                if 'T' in clean_str:
                    last_seen = datetime.fromisoformat(clean_str)
                else:
                    last_seen = datetime.strptime(clean_str[:19], '%Y-%m-%d %H:%M:%S')
            except (ValueError, AttributeError) as e:
                continue

            # Calculate days since last seen
            days_absent = (now - last_seen).days
            
            if days_absent <= 0:
                unchanged += 1
                continue
            
            # Calculate decay
            decay_amount = days_absent * self.decay_rate
            new_conf = max(self.min_confidence, current_conf - decay_amount)
            
            if new_conf < current_conf:
                conn.execute("""
                    UPDATE device_classifications
                    SET confidence = ?, classified_at = CURRENT_TIMESTAMP
                    WHERE device_id = ?
                """, (new_conf, device_id))
                decayed += 1
            else:
                unchanged += 1
        
        conn.commit()
        conn.close()
        
        return {'decayed': decayed, 'unchanged': unchanged}
    
    def apply_anomaly_penalty(self, device_id: int, reason: str = None) -> bool:
        """Apply confidence penalty for anomalous behavior"""
        conn = self._get_conn()
        
        cursor = conn.execute("""
            SELECT confidence, is_locked FROM device_classifications
            WHERE device_id = ?
        """, (device_id,))
        row = cursor.fetchone()
        
        if not row or row['is_locked']:
            conn.close()
            return False
        
        current_conf = row['confidence'] or 0.5
        new_conf = max(self.min_confidence, current_conf - self.anomaly_penalty)
        
        conn.execute("""
            UPDATE device_classifications 
            SET confidence = ?, notes = COALESCE(notes, '') || '\n[ANOMALY] ' || ?
            WHERE device_id = ?
        """, (new_conf, reason or 'Unknown anomaly', device_id))
        
        conn.commit()
        conn.close()
        return True
    
    def boost_confidence(self, device_id: int, amount: float = 0.02) -> float:
        """Boost confidence when device is seen (called by scanners)"""
        conn = self._get_conn()
        
        cursor = conn.execute("""
            SELECT confidence, is_locked FROM device_classifications
            WHERE device_id = ?
        """, (device_id,))
        row = cursor.fetchone()
        
        if not row:
            conn.close()
            return 0.0
        
        # Locked devices stay at 1.0
        if row['is_locked']:
            conn.close()
            return 1.0
        
        current_conf = row['confidence'] or 0.5
        new_conf = min(self.max_confidence, current_conf + amount)
        
        conn.execute("""
            UPDATE device_classifications SET confidence = ?
            WHERE device_id = ?
        """, (new_conf, device_id))
        
        conn.commit()
        conn.close()
        return new_conf

