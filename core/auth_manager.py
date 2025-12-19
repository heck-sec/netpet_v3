"""
NetPet Authentication Manager
Handles TOTP setup, verification, and session management
"""

import sqlite3
import pyotp
import base64
import os
from datetime import datetime, timedelta
from typing import Optional, Dict, Tuple


class AuthManager:
    """Manages profile authentication and sessions"""
    
    def __init__(self, db_path: str = '/opt/netpet/db/grimoire.db'):
        self.db_path = db_path
    
    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # =========================================================================
    # TOTP SETUP
    # =========================================================================

    def setup_totp(self, profile_id: int, issuer: str = "NetPet") -> Tuple[str, str]:
        """
        Generate TOTP secret for a profile.
        Returns (secret, provisioning_uri for QR code)
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Get username for the URI
        cursor.execute("SELECT username FROM user_profiles WHERE id = ?", (profile_id,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return None, None
        
        username = row['username']
        
        # Generate new secret
        secret = pyotp.random_base32()
        
        # Store it (not enabled yet)
        cursor.execute("""
            UPDATE user_profiles 
            SET totp_secret = ?, updated_at = ?
            WHERE id = ?
        """, (secret, datetime.now().isoformat(), profile_id))
        
        conn.commit()
        conn.close()
        
        # Generate provisioning URI for QR code
        totp = pyotp.TOTP(secret)
        uri = totp.provisioning_uri(name=username, issuer_name=issuer)
        
        return secret, uri

    def enable_totp(self, profile_id: int, code: str) -> bool:
        """Enable TOTP after verifying a code works"""
        if not self.verify_totp(profile_id, code):
            return False
        
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE user_profiles 
            SET totp_enabled = 1, updated_at = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), profile_id))
        conn.commit()
        conn.close()
        return True

    def verify_totp(self, profile_id: int, code: str) -> bool:
        """Verify a TOTP code"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT totp_secret FROM user_profiles WHERE id = ?", 
            (profile_id,)
        )
        row = cursor.fetchone()
        conn.close()
        
        if not row or not row['totp_secret']:
            return False
        
        totp = pyotp.TOTP(row['totp_secret'])
        return totp.verify(code, valid_window=1)  # Allow 1 window tolerance

    def get_current_totp(self, profile_id: int) -> Optional[str]:
        """Get current TOTP code (for testing/display)"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT totp_secret FROM user_profiles WHERE id = ?", 
            (profile_id,)
        )
        row = cursor.fetchone()
        conn.close()
        
        if not row or not row['totp_secret']:
            return None
        
        totp = pyotp.TOTP(row['totp_secret'])
        return totp.now()

    # =========================================================================
    # SESSION MANAGEMENT
    # =========================================================================

    def create_session(self, profile_id: int, telegram_id: int, 
                      auth_method: str = 'totp', 
                      duration_minutes: int = 30) -> int:
        """Create authenticated session"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        now = datetime.now()
        expires = now + timedelta(minutes=duration_minutes)
        
        # Deactivate old sessions for this telegram user
        cursor.execute("""
            UPDATE auth_sessions SET is_active = 0 
            WHERE telegram_id = ? AND is_active = 1
        """, (telegram_id,))
        
        # Create new session
        cursor.execute("""
            INSERT INTO auth_sessions 
            (profile_id, telegram_id, authenticated_at, expires_at, auth_method)
            VALUES (?, ?, ?, ?, ?)
        """, (profile_id, telegram_id, now.isoformat(), expires.isoformat(), auth_method))
        
        session_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return session_id

    def check_session(self, telegram_id: int) -> Optional[Dict]:
        """Check if user has valid session. Returns session dict or None."""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT s.*, p.username, p.totp_enabled
            FROM auth_sessions s
            JOIN user_profiles p ON s.profile_id = p.id
            WHERE s.telegram_id = ? 
              AND s.is_active = 1 
              AND s.expires_at > ?
            ORDER BY s.authenticated_at DESC
            LIMIT 1
        """, (telegram_id, datetime.now().isoformat()))
        
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None

    def end_session(self, telegram_id: int) -> bool:
        """End all active sessions for a telegram user"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE auth_sessions SET is_active = 0
            WHERE telegram_id = ? AND is_active = 1
        """, (telegram_id,))
        success = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return success

    def is_authenticated(self, telegram_id: int) -> bool:
        """Quick check if user is authenticated"""
        return self.check_session(telegram_id) is not None

    # =========================================================================
    # PREFERENCES
    # =========================================================================

    def get_preference(self, profile_id: int, key: str, default=None):
        """Get a preference value"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT pref_value, pref_type FROM profile_preferences
            WHERE profile_id = ? AND pref_key = ?
        """, (profile_id, key))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return default

        # Cast based on type
        value = row['pref_value']
        ptype = row['pref_type']

        if ptype == 'int':
            return int(value)
        elif ptype == 'bool':
            return value.lower() in ('true', '1', 'yes')
        elif ptype == 'json':
            import json
            return json.loads(value)
        return value

    def set_preference(self, profile_id: int, key: str, value,
                      pref_type: str = 'string') -> bool:
        """Set a preference value"""
        if pref_type == 'json':
            import json
            value = json.dumps(value)
        elif pref_type == 'bool':
            value = 'true' if value else 'false'
        else:
            value = str(value)

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO profile_preferences (profile_id, pref_key, pref_value, pref_type, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(profile_id, pref_key) DO UPDATE SET
                pref_value = excluded.pref_value,
                pref_type = excluded.pref_type,
                updated_at = excluded.updated_at
        """, (profile_id, key, value, pref_type, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        return True

    def get_all_preferences(self, profile_id: int) -> Dict:
        """Get all preferences for a profile"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT pref_key, pref_value, pref_type FROM profile_preferences
            WHERE profile_id = ?
        """, (profile_id,))
        rows = cursor.fetchall()
        conn.close()

        prefs = {}
        for row in rows:
            value = row['pref_value']
            ptype = row['pref_type']

            if ptype == 'int':
                value = int(value)
            elif ptype == 'bool':
                value = value.lower() in ('true', '1', 'yes')
            elif ptype == 'json':
                import json
                value = json.loads(value)

            prefs[row['pref_key']] = value

        return prefs

    # =========================================================================
    # AUTH REQUIREMENT CHECKS
    # =========================================================================

    def requires_auth(self, profile_id: int, action: str) -> bool:
        """Check if an action requires authentication"""
        # Actions that might require auth
        action_prefs = {
            'view_passwords': 'require_auth_for_passwords',
            'view_accounts': 'require_auth_for_accounts',
            'delete': 'require_auth_for_delete',
            'export': 'require_auth_for_passwords',
        }

        pref_key = action_prefs.get(action)
        if not pref_key:
            return False

        return self.get_preference(profile_id, pref_key, default=True)

    def format_session_status(self, telegram_id: int) -> str:
        """Format session status for display"""
        session = self.check_session(telegram_id)

        if not session:
            return "🔒 Not authenticated"

        expires = datetime.fromisoformat(session['expires_at'])
        remaining = expires - datetime.now()
        minutes = int(remaining.total_seconds() / 60)

        return f"🔓 Authenticated as {session['username']} ({minutes}m remaining)"

