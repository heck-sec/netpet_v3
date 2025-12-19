#!/usr/bin/env python3
"""
NetPet Alert Modes System
Handles alert modes and presence-based security logic
"""

import sqlite3
from typing import Dict, Optional
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

try:
    from core.registry import DeviceRegistry
except ImportError:
    print("Warning: Could not import registry, presence detection disabled")
    DeviceRegistry = None

class AlertManager:
    """Manages alert modes and security rules"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.registry = DeviceRegistry(db_path) if DeviceRegistry else None
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_current_mode(self) -> str:
        """Get current alert mode"""
        conn = self.get_connection()
        cursor = conn.execute("""
            SELECT value FROM settings WHERE key = 'alert_mode'
        """)
        row = cursor.fetchone()
        conn.close()
        
        return row['value'] if row else 'silent'
    
    def set_mode(self, mode: str) -> bool:
        """
        Set alert mode
        
        Modes:
          - silent: No alerts, logging only
          - away: Alert on any new device
          - presence: Alert only when user not present
          - always: Alert on all new devices
          - custom: Rule-based (future)
        
        Args:
            mode: Mode to set
        
        Returns:
            Success boolean
        """
        valid_modes = ['silent', 'away', 'presence', 'always', 'custom']
        
        if mode not in valid_modes:
            raise ValueError(f"Invalid mode: {mode}. Must be one of {valid_modes}")
        
        conn = self.get_connection()
        
        try:
            conn.execute("""
                INSERT OR REPLACE INTO settings (key, value, updated_at)
                VALUES ('alert_mode', ?, strftime('%s', 'now'))
            """, (mode,))
            
            conn.commit()
            return True
        except Exception as e:
            print(f"Error setting mode: {e}")
            return False
        finally:
            conn.close()
    
    def should_alert(self, device_mac: str, location: str = 'home') -> bool:
        """
        Determine if we should alert based on current mode
        
        Args:
            device_mac: MAC address of new device
            location: Location where device detected
        
        Returns:
            True if should alert, False otherwise
        """
        mode = self.get_current_mode()
        
        # Silent mode - never alert
        if mode == 'silent':
            return False
        
        # Always mode - always alert on new devices
        if mode == 'always':
            return True
        
        # Away mode - always alert (assuming you want to know about activity)
        if mode == 'away':
            return True
        
        # Presence mode - alert only if user not present
        if mode == 'presence':
            if self.registry:
                return not self.registry.is_user_present(location)
            else:
                # If registry not available, default to alerting
                return True
        
        # Custom mode (not implemented yet)
        if mode == 'custom':
            # TODO: Implement custom rules
            return False
        
        return False
    
    def get_mode_description(self, mode: str = None) -> str:
        """Get human-readable description of mode"""
        if mode is None:
            mode = self.get_current_mode()
        
        descriptions = {
            'silent': '🔇 Silent - No alerts, logging only',
            'away': '🚨 Away - Alert on any new device',
            'presence': '👤 Presence - Alert when you\'re away',
            'always': '⚡ Always - Alert on all new devices',
            'custom': '⚙️ Custom - Rule-based alerts'
        }
        
        return descriptions.get(mode, f'Unknown mode: {mode}')
    
    def get_alert_settings(self) -> Dict:
        """Get all alert-related settings"""
        conn = self.get_connection()
        
        cursor = conn.execute("""
            SELECT key, value FROM settings
            WHERE key LIKE 'alert_%' OR key = 'presence_timeout_minutes'
        """)
        
        settings = {}
        for row in cursor.fetchall():
            settings[row['key']] = row['value']
        
        conn.close()
        
        # Add current presence status if available
        if self.registry:
            settings['user_present'] = self.registry.is_user_present()
        
        return settings
    
    def set_alert_setting(self, key: str, value: str) -> bool:
        """Set an alert-related setting"""
        conn = self.get_connection()
        
        try:
            conn.execute("""
                INSERT OR REPLACE INTO settings (key, value, updated_at)
                VALUES (?, ?, strftime('%s', 'now'))
            """, (key, value))
            
            conn.commit()
            return True
        except Exception as e:
            print(f"Error setting {key}: {e}")
            return False
        finally:
            conn.close()

# =====================================================
#  CLI TESTING
# =====================================================
if __name__ == "__main__":
    manager = AlertManager()
    
    print("🔔 NetPet Alert Manager\n")
    
    # Show current mode
    current_mode = manager.get_current_mode()
    print(f"Current mode: {manager.get_mode_description(current_mode)}")
    
    # Show all settings
    print("\n⚙️  Alert Settings:")
    settings = manager.get_alert_settings()
    for key, value in settings.items():
        print(f"  {key}: {value}")
    
    # Show all available modes
    print("\n📋 Available Modes:")
    for mode in ['silent', 'away', 'presence', 'always']:
        print(f"  {manager.get_mode_description(mode)}")
