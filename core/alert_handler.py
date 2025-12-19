#!/usr/bin/env python3
"""
NetPet Alert Handler
Integrates location, presence, and alert modes for intelligent alerting
"""

import sqlite3
import json
from typing import Dict, Optional, List
from datetime import datetime
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

try:
    from core.alert_modes import AlertManager
    from core.location import LocationManager
    from core.registry import DeviceRegistry
    MODULES_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Alert handler modules not available: {e}")
    MODULES_AVAILABLE = False


class AlertHandler:
    """Handles intelligent alerting based on location, presence, and mode"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        
        if MODULES_AVAILABLE:
            self.alert_manager = AlertManager(db_path)
            self.location_manager = LocationManager(db_path)
            self.registry = DeviceRegistry(db_path)
        else:
            self.alert_manager = None
            self.location_manager = None
            self.registry = None
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def check_new_device(self, mac: str, location: str = 'home') -> Dict:
        """
        Check if a new device should trigger an alert
        
        Args:
            mac: Device MAC address
            location: Location where device was detected
        
        Returns:
            Alert decision with context
        """
        if not MODULES_AVAILABLE:
            return {
                'should_alert': False,
                'reason': 'Alert modules not available'
            }
        
        # Get device info
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT
                mac,
                hostname,
                vendor,
                device_type as classification,
                first_seen,
                last_seen,
                risk_level,
                tags
            FROM v_devices_full
            WHERE UPPER(mac) = UPPER(?)
        """, (mac,))
        
        device = cursor.fetchone()
        conn.close()
        
        if not device:
            return {
                'should_alert': False,
                'reason': 'Device not found in database'
            }
        
        # Check if device is new (first seen recently)
        first_seen = datetime.fromisoformat(device['first_seen'])
        is_new = (datetime.now() - first_seen).total_seconds() < 300  # 5 minutes
        
        # Check if device is expected at this location
        is_expected = self._is_device_expected(mac, location)
        
        # Get current alert mode
        mode = self.alert_manager.get_current_mode()
        
        # Check presence
        user_present = self.registry.is_user_present(location)
        
        # Determine if we should alert
        should_alert = False
        reason = ""
        severity = "info"
        
        # Silent mode - never alert
        if mode == 'silent':
            should_alert = False
            reason = "Silent mode enabled"
        
        # Always mode - alert on all new devices
        elif mode == 'always':
            if is_new and not is_expected:
                should_alert = True
                reason = "New unexpected device (always mode)"
                severity = "medium"
        
        # Away mode - alert on any activity when away
        elif mode == 'away':
            if not user_present:
                should_alert = True
                reason = "Device detected while in away mode"
                severity = "high"
            elif is_new and not is_expected:
                should_alert = True
                reason = "New unexpected device"
                severity = "medium"
        
        # Presence mode - alert only when user not present
        elif mode == 'presence':
            if not user_present and (is_new or not is_expected):
                should_alert = True
                reason = "Device detected while you're away"
                severity = "high"
        
        # Check risk level override
        risk_level = device['risk_level']
        if risk_level in ['investigate', 'block']:
            should_alert = True
            reason = f"High-risk device detected (risk: {risk_level})"
            severity = "high"
        
        # Build alert context
        alert_context = {
            'should_alert': should_alert,
            'reason': reason,
            'severity': severity,
            'device': {
                'mac': mac,
                'hostname': device['hostname'],
                'vendor': device['vendor'],
                'classification': device['classification'],
                'risk_level': risk_level,
                'tags': json.loads(device['tags']) if device['tags'] else []
            },
            'context': {
                'location': location,
                'mode': mode,
                'user_present': user_present,
                'is_new': is_new,
                'is_expected': is_expected
            }
        }
        
        # Log alert decision
        if should_alert:
            self._log_alert(alert_context)
        
        return alert_context
    
    def _is_device_expected(self, mac: str, location: str) -> bool:
        """Check if device is expected at this location"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT expected FROM device_locations
            WHERE mac = ? AND location = ?
        """, (mac, location))
        
        row = cursor.fetchone()
        conn.close()
        
        return bool(row and row['expected'])
    
    def _log_alert(self, alert_context: Dict):
        """Log alert to alert_history table"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT INTO alert_history (
                    device_mac,
                    alert_type,
                    severity,
                    reason,
                    location,
                    mode,
                    user_present,
                    context,
                    sent_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                alert_context['device']['mac'],
                'new_device',
                alert_context['severity'],
                alert_context['reason'],
                alert_context['context']['location'],
                alert_context['context']['mode'],
                alert_context['context']['user_present'],
                json.dumps(alert_context),
                datetime.now().isoformat()
            ))
            
            conn.commit()
        except Exception as e:
            print(f"Error logging alert: {e}")
        finally:
            conn.close()
    
    def get_alert_history(self, limit: int = 50) -> List[Dict]:
        """Get recent alert history"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM alert_history
            ORDER BY sent_at DESC
            LIMIT ?
        """, (limit,))
        
        alerts = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        return alerts
    
    def format_alert_message(self, alert_context: Dict) -> str:
        """Format alert context into Telegram message"""
        device = alert_context['device']
        context = alert_context['context']
        
        severity_emoji = {
            'info': 'ℹ️',
            'low': '🟢',
            'medium': '🟡',
            'high': '🔴'
        }
        
        emoji = severity_emoji.get(alert_context['severity'], '⚠️')
        
        message = f"{emoji} <b>Security Alert</b>\n\n"
        message += f"📍 Location: {context['location']}\n"
        message += f"🔔 Mode: {context['mode']}\n"
        message += f"👤 You are: {'home' if context['user_present'] else 'away'}\n\n"
        
        message += f"<b>Device Detected:</b>\n"
        message += f"• MAC: <code>{device['mac']}</code>\n"
        message += f"• Vendor: {device['vendor']}\n"
        
        if device['hostname'] and device['hostname'] != 'unknown':
            message += f"• Hostname: {device['hostname']}\n"
        
        if device['classification']:
            message += f"• Type: {device['classification']}\n"
        
        if device['risk_level']:
            message += f"• Risk: {device['risk_level']}\n"
        
        if device['tags']:
            message += f"• Tags: {', '.join(device['tags'])}\n"
        
        message += f"\n<b>Reason:</b> {alert_context['reason']}\n"
        
        if context['is_new']:
            message += "\n🆕 This is a new device (first seen < 5 min ago)"
        
        if not context['is_expected']:
            message += "\n⚠️ This device is not expected at this location"
        
        return message


# =====================================================
#  CLI TESTING
# =====================================================
if __name__ == "__main__":
    import sys
    
    handler = AlertHandler()
    
    if len(sys.argv) < 2:
        print("Usage: python alert_handler.py <mac> [location]")
        sys.exit(1)
    
    mac = sys.argv[1]
    location = sys.argv[2] if len(sys.argv) > 2 else 'home'
    
    print(f"Checking alert for {mac} at {location}...")
    
    result = handler.check_new_device(mac, location)
    
    print(f"\nShould alert: {result['should_alert']}")
    print(f"Reason: {result['reason']}")
    print(f"Severity: {result['severity']}")
    
    if result['should_alert']:
        print("\nFormatted message:")
        print(handler.format_alert_message(result))

