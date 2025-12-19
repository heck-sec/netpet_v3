#!/usr/bin/env python3
"""
NetPet Stance Engine
Contextual security postures that adapt to time, threat level, and activity
"""

import sqlite3
import json
from datetime import datetime, time, timedelta
from typing import Dict, Optional, List
from pathlib import Path

DB_PATH = Path("/opt/netpet/db/grimoire.db")


class StanceEngine:
    """Evaluates and manages NetPet's security stance"""
    
    def __init__(self, device_hostname: str = "lepotato"):
        self.device_hostname = device_hostname
        self.db_path = DB_PATH
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_current_stance(self) -> Dict:
        """Get current stance state for this device"""
        conn = self.get_connection()
        try:
            cursor = conn.execute("""
                SELECT ss.*, s.display_name, s.emoji, s.scan_interval, 
                       s.alert_threshold, s.ai_behavior
                FROM stance_state ss
                JOIN stances s ON ss.current_stance = s.name
                WHERE ss.device_hostname = ?
            """, (self.device_hostname,))
            
            row = cursor.fetchone()
            if row:
                return dict(row)
            
            # Initialize if not exists
            return self._initialize_stance()
        finally:
            conn.close()
    
    def _check_presence(self, device_mac: str) -> bool:
        """
        Check if a specific device is present (seen recently)

        DEPRECATED: Use _check_device_presence() instead
        This method only checks a single MAC, doesn't handle linked MACs
        """
        conn = self.get_connection()
        try:
            # Get configurable timeout (default 30 minutes) - devices table still has last_seen
            cursor = conn.execute("""
                SELECT COUNT(*) as count
                FROM devices
                WHERE UPPER(mac) = UPPER(?)
                AND datetime(last_seen) > datetime('now', '-' ||
                    COALESCE((SELECT value FROM settings WHERE key='presence_timeout_minutes'), '30') ||
                    ' minutes')
            """, (device_mac,))

            row = cursor.fetchone()
            return row and row[0] > 0
        finally:
            conn.close()

    def _check_device_presence(self, device_id: int) -> bool:
        """
        Check if ANY identifier for a device was seen recently
        Handles multiple MACs (iOS Private Address rotation, etc.)
        """
        conn = self.get_connection()
        try:
            # Get configurable timeout (default 30 minutes)
            timeout_query = conn.execute("""
                SELECT value FROM settings WHERE key='presence_timeout_minutes'
            """)
            timeout_row = timeout_query.fetchone()
            timeout_minutes = int(timeout_row[0]) if timeout_row else 30

            # Check if ANY MAC linked to this device was seen recently
            cursor = conn.execute("""
                SELECT COUNT(*) as count
                FROM device_identifiers di
                WHERE di.device_id = ?
                AND di.identifier_type = 'mac'
                AND datetime(di.last_seen) > datetime('now', '-' || ? || ' minutes')
            """, (device_id, timeout_minutes))

            row = cursor.fetchone()
            return row and row[0] > 0
        finally:
            conn.close()

    def _is_user_home(self) -> bool:
        """
        Check if user's presence indicator devices are present
        Supports multiple MACs per device (iOS Private Address rotation)
        """
        conn = self.get_connection()
        try:
            # Get all devices marked as presence indicators
            cursor = conn.execute("""
                SELECT id FROM devices
                WHERE is_presence_indicator = 1
            """)

            presence_devices = cursor.fetchall()

            if not presence_devices:
                # Fallback: Check old settings-based method
                cursor = conn.execute("""
                    SELECT value FROM settings
                    WHERE key = 'user_phone_mac'
                """)
                row = cursor.fetchone()

                if not row:
                    return None  # Not configured

                phone_mac = row[0]
                return self._check_presence(phone_mac)

            # Check if ANY presence device is present
            for device in presence_devices:
                if self._check_device_presence(device['id']):
                    return True  # User is home!

            return False  # User is away

        finally:
            conn.close()

    def determine_stance(self, profile_id: Optional[int] = None) -> str:
        """
        Evaluate context and determine appropriate stance
        
        Returns:
            stance name (dormant, ambient, attentive, vigilant, guardian)
        """
        conn = self.get_connection()
        
        try:
            # Get current state
            current_state = self.get_current_stance()
            
            # If manual override is active, respect it
            if not current_state.get('auto_mode'):
                override_until = current_state.get('manual_override_until')
                if override_until:
                    # Check if override expired
                    override_time = datetime.fromisoformat(override_until)
                    if datetime.now() < override_time:
                        return current_state['current_stance']
                    else:
                        # Override expired, resume auto mode
                        self._set_auto_mode(True)
                else:
                    # Indefinite override
                    return current_state['current_stance']
            
            # Check for active threats (highest priority)
            if self._check_threats():
                return 'guardian'
            
            # Get profile-specific stance configs
            if profile_id:
                profile_stance = self._evaluate_profile_triggers(profile_id)
                if profile_stance:
                    return profile_stance
            
            # Time-based evaluation with presence awareness
            current_hour = datetime.now().hour
            current_day = datetime.now().weekday()  # 0=Monday, 6=Sunday

            # Check if user is home (presence detection)
            user_home = self._is_user_home()

            # Weekend mode (slower scanning on Sat/Sun if user is home)
            is_weekend = current_day in (5, 6)  # Saturday, Sunday

            # Dormant: 11pm - 6am (23-6)
            if current_hour >= 23 or current_hour < 6:
                return 'dormant'

            # Check recent activity level
            activity_level = self._get_activity_level()

            # PRESENCE-BASED LOGIC
            # Delivery hours (10am-8pm): Vigilant if user is away
            if 10 <= current_hour < 20:
                if user_home is False:  # User explicitly away (phone not seen)
                    return 'vigilant'  # Package theft detection mode
                elif user_home is None:  # Presence not configured
                    # Fall back to activity-based
                    if activity_level == 'high':
                        return 'vigilant'
                    elif activity_level == 'medium':
                        return 'attentive'
                else:  # User is home
                    # Relaxed monitoring when home
                    if activity_level == 'high':
                        return 'attentive'

            # Weekend + user home → Ambient (relaxed monitoring)
            if is_weekend and user_home is True:
                return 'ambient'

            # Attentive: Normal working hours with some activity
            if 6 <= current_hour < 23 and activity_level in ['medium', 'high']:
                return 'attentive'

            # Default: Ambient
            return 'ambient'
            
        finally:
            conn.close()
    
    def _check_threats(self) -> bool:
        """Check for active threats that warrant Guardian stance (NORMALIZED SCHEMA)"""
        conn = self.get_connection()
        try:
            # Check for recent unknown devices (ownership in device_classifications)
            cursor = conn.execute("""
                SELECT COUNT(*) as count
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                WHERE (dc.ownership IS NULL OR dc.ownership = 'unknown')
                AND datetime(d.last_seen) > datetime('now', '-5 minutes')
            """)
            
            row = cursor.fetchone()
            if row and row[0] > 3:  # More than 3 unknown devices in 5 min
                return True
            
            # Check for active investigations with high risk
            cursor = conn.execute("""
                SELECT COUNT(*) as count
                FROM investigations
                WHERE status IN ('pending', 'in_progress')
                AND risk_score >= 70
            """)
            
            row = cursor.fetchone()
            if row and row[0] > 0:
                return True
            
            return False
        finally:
            conn.close()

    def _get_activity_level(self) -> str:
        """Determine recent activity level (low, medium, high)"""
        conn = self.get_connection()
        try:
            # Count sightings in last 10 minutes
            cursor = conn.execute("""
                SELECT COUNT(*) as count
                FROM sightings
                WHERE datetime(seen_at) > datetime('now', '-10 minutes')
            """)

            row = cursor.fetchone()
            count = row[0] if row else 0

            if count > 50:
                return 'high'
            elif count > 20:
                return 'medium'
            else:
                return 'low'
        finally:
            conn.close()

    def _evaluate_profile_triggers(self, profile_id: int) -> Optional[str]:
        """Check if profile has specific stance triggers active"""
        conn = self.get_connection()
        try:
            cursor = conn.execute("""
                SELECT stance_name, auto_triggers
                FROM profile_stance_configs
                WHERE profile_id = ?
                ORDER BY (SELECT priority FROM stances WHERE name = stance_name) DESC
            """, (profile_id,))

            current_time = datetime.now().time()

            for row in cursor:
                stance_name = row[0]
                triggers_json = row[1]

                if not triggers_json:
                    continue

                try:
                    triggers = json.loads(triggers_json)

                    # Check time windows
                    if 'time_windows' in triggers:
                        for window in triggers['time_windows']:
                            start = time.fromisoformat(window['start'])
                            end = time.fromisoformat(window['end'])

                            if start <= current_time <= end:
                                return stance_name

                except json.JSONDecodeError:
                    continue

            return None
        finally:
            conn.close()

    def set_stance(self, stance_name: str, reason: str = 'manual', duration_minutes: Optional[int] = None):
        """Manually set stance"""
        conn = self.get_connection()
        try:
            current = self.get_current_stance()

            # Calculate override expiration
            override_until = None
            if duration_minutes:
                override_until = (datetime.now() + timedelta(minutes=duration_minutes)).isoformat()

            # Update stance state
            conn.execute("""
                UPDATE stance_state
                SET current_stance = ?,
                    previous_stance = ?,
                    auto_mode = 0,
                    manual_override_until = ?,
                    trigger_reason = ?,
                    trigger_timestamp = CURRENT_TIMESTAMP,
                    stance_changes_today = stance_changes_today + 1,
                    scans_in_current_stance = 0,
                    updated_at = CURRENT_TIMESTAMP
                WHERE device_hostname = ?
            """, (stance_name, current['current_stance'], override_until, reason, self.device_hostname))

            # Log to history
            conn.execute("""
                INSERT INTO stance_history (device_hostname, profile_id, from_stance, to_stance, trigger_reason, auto_mode)
                VALUES (?, ?, ?, ?, ?, 0)
            """, (self.device_hostname, current.get('profile_id'), current['current_stance'], stance_name, reason))

            conn.commit()
        finally:
            conn.close()

    def _set_auto_mode(self, enabled: bool):
        """Enable/disable auto mode"""
        conn = self.get_connection()
        try:
            conn.execute("""
                UPDATE stance_state
                SET auto_mode = ?,
                    manual_override_until = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE device_hostname = ?
            """, (1 if enabled else 0, self.device_hostname))
            conn.commit()
        finally:
            conn.close()

    def resume_auto(self):
        """Resume automatic stance evaluation"""
        self._set_auto_mode(True)

        # Immediately re-evaluate
        new_stance = self.determine_stance()
        self._update_stance(new_stance, 'auto_resume')

    def _update_stance(self, new_stance: str, reason: str):
        """Update to new stance (internal)"""
        conn = self.get_connection()
        try:
            current = self.get_current_stance()

            if current['current_stance'] == new_stance:
                return  # No change needed

            conn.execute("""
                UPDATE stance_state
                SET current_stance = ?,
                    previous_stance = ?,
                    trigger_reason = ?,
                    trigger_timestamp = CURRENT_TIMESTAMP,
                    stance_changes_today = stance_changes_today + 1,
                    scans_in_current_stance = 0,
                    updated_at = CURRENT_TIMESTAMP
                WHERE device_hostname = ?
            """, (new_stance, current['current_stance'], reason, self.device_hostname))

            # Log to history
            conn.execute("""
                INSERT INTO stance_history (device_hostname, profile_id, from_stance, to_stance, trigger_reason, auto_mode)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (self.device_hostname, current.get('profile_id'), current['current_stance'], new_stance, reason, current['auto_mode']))

            conn.commit()
        finally:
            conn.close()

    def _initialize_stance(self) -> Dict:
        """Initialize stance state if not exists"""
        conn = self.get_connection()
        try:
            conn.execute("""
                INSERT OR IGNORE INTO stance_state (device_hostname, current_stance, auto_mode)
                VALUES (?, 'ambient', 1)
            """, (self.device_hostname,))
            conn.commit()

            return self.get_current_stance()
        finally:
            conn.close()

