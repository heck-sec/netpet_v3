#!/usr/bin/env python3
"""
NetPet Profile Manager
Manages user profiles for AI personalization, device sync, and OPSEC
"""

import sqlite3
import json
import hashlib
import secrets
from typing import Dict, Optional, List
from datetime import datetime


class ProfileManager:
    """Manages user profiles with zodiac, personalization, and security data"""

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self._ensure_security_fields()
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_security_fields(self):
        """Ensure security fields exist in user_profiles table"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Check if security_level column exists
        cursor.execute("PRAGMA table_info(user_profiles)")
        columns = [row['name'] for row in cursor.fetchall()]

        if 'security_level' not in columns:
            cursor.execute("ALTER TABLE user_profiles ADD COLUMN security_level TEXT DEFAULT 'self'")

        if 'password_hash' not in columns:
            cursor.execute("ALTER TABLE user_profiles ADD COLUMN password_hash TEXT")

        if 'salt' not in columns:
            cursor.execute("ALTER TABLE user_profiles ADD COLUMN salt TEXT")

        conn.commit()
        conn.close()

    def _hash_password(self, password: str, salt: str) -> str:
        """Hash password with salt using SHA-256"""
        return hashlib.sha256(f"{password}{salt}".encode()).hexdigest()

    def set_password(self, username: str, password: str) -> bool:
        """
        Set password for existing profile

        Args:
            username: Username
            password: Plain text password (will be hashed)

        Returns:
            Success status
        """
        profile = self.get_profile(username=username)
        if not profile:
            return False

        salt = secrets.token_hex(16)
        password_hash = self._hash_password(password, salt)

        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE user_profiles
            SET password_hash = ?, salt = ?
            WHERE username = ?
        """, (password_hash, salt, username))

        conn.commit()
        conn.close()

        return True

    def authenticate(self, username: str, password: str) -> Optional[Dict]:
        """
        Authenticate user with password

        Args:
            username: Username
            password: Plain text password

        Returns:
            Profile dict if authenticated, None otherwise
        """
        profile = self.get_profile(username=username)
        if not profile:
            return None

        # If no password set, allow access (backward compatibility)
        if not profile.get('password_hash') or not profile.get('salt'):
            return profile

        # Verify password
        password_hash = self._hash_password(password, profile['salt'])
        if password_hash != profile['password_hash']:
            return None

        return profile

    def set_security_level(self, username: str, level: str) -> bool:
        """
        Set security level for profile

        Args:
            username: Username
            level: Security level (self/friend/foe)

        Returns:
            Success status
        """
        if level not in ['self', 'friend', 'foe']:
            return False

        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE user_profiles
            SET security_level = ?
            WHERE username = ?
        """, (level, username))

        success = cursor.rowcount > 0
        conn.commit()
        conn.close()

        return success

    def delete_profile(self, username: str) -> bool:
        """
        Delete a user profile

        Args:
            username: Username to delete

        Returns:
            Success status
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM user_profiles
            WHERE username = ?
        """, (username,))

        success = cursor.rowcount > 0
        conn.commit()
        conn.close()

        return success
    
    def get_zodiac_sign(self, month: int, day: int) -> str:
        """
        Calculate zodiac sign from birth month and day
        
        Args:
            month: Birth month (1-12)
            day: Birth day (1-31)
        
        Returns:
            Zodiac sign name
        """
        zodiac_dates = [
            (1, 20, "Capricorn"), (2, 19, "Aquarius"), (3, 21, "Pisces"),
            (4, 20, "Aries"), (5, 21, "Taurus"), (6, 21, "Gemini"),
            (7, 23, "Cancer"), (8, 23, "Leo"), (9, 23, "Virgo"),
            (10, 23, "Libra"), (11, 22, "Scorpio"), (12, 22, "Sagittarius"),
            (12, 31, "Capricorn")
        ]
        
        for m, d, sign in zodiac_dates:
            if month < m or (month == m and day <= d):
                return sign
        return "Capricorn"
    
    def create_or_update_profile(self, username: str,
                                 birth_month: Optional[int] = None,
                                 birth_day: Optional[int] = None,
                                 birth_year: Optional[int] = None,
                                 telegram_id: Optional[str] = None,
                                 display_name: Optional[str] = None,
                                 device_id: str = "potato",
                                 timezone: str = "America/Chicago",
                                 preferences: Optional[Dict] = None) -> int:
        """
        Create or update user profile

        Args:
            username: Username (unique)
            birth_month: Birth month (1-12)
            birth_day: Birth day (1-31)
            birth_year: Birth year (optional)
            telegram_id: Telegram user ID
            display_name: Display name
            device_id: Device identifier (potato, pizero)
            timezone: IANA timezone (e.g., 'America/Chicago', 'America/New_York')
            preferences: User preferences dict

        Returns:
            User ID
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Calculate zodiac if birth date provided
        zodiac_sign = None
        if birth_month and birth_day:
            zodiac_sign = self.get_zodiac_sign(birth_month, birth_day)
        
        # Check if profile exists
        cursor.execute("SELECT id FROM user_profiles WHERE username = ?", (username,))
        existing = cursor.fetchone()
        
        if existing:
            # Update existing profile
            user_id = existing['id']
            update_fields = ["updated_at = ?"]
            params = [datetime.now().isoformat()]
            
            if birth_month is not None:
                update_fields.append("birth_month = ?")
                params.append(birth_month)
            if birth_day is not None:
                update_fields.append("birth_day = ?")
                params.append(birth_day)
            if birth_year is not None:
                update_fields.append("birth_year = ?")
                params.append(birth_year)
            if zodiac_sign:
                update_fields.append("zodiac_sign = ?")
                params.append(zodiac_sign)
            if telegram_id:
                update_fields.append("telegram_id = ?")
                params.append(telegram_id)
            if display_name:
                update_fields.append("display_name = ?")
                params.append(display_name)
            if device_id:
                update_fields.append("device_id = ?")
                params.append(device_id)
            if timezone:
                update_fields.append("timezone = ?")
                params.append(timezone)
            if preferences:
                update_fields.append("preferences = ?")
                params.append(json.dumps(preferences))

            params.append(user_id)
            query = f"UPDATE user_profiles SET {', '.join(update_fields)} WHERE id = ?"
            cursor.execute(query, params)
        else:
            # Create new profile
            cursor.execute("""
                INSERT INTO user_profiles (
                    username, birth_month, birth_day, birth_year, zodiac_sign,
                    telegram_id, display_name, device_id, timezone, preferences, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                username, birth_month, birth_day, birth_year, zodiac_sign,
                telegram_id, display_name, device_id, timezone,
                json.dumps(preferences or {}),
                datetime.now().isoformat()
            ))
            user_id = cursor.lastrowid
        
        conn.commit()
        conn.close()
        
        return user_id
    
    def get_profile(self, username: Optional[str] = None, 
                   user_id: Optional[int] = None,
                   device_id: Optional[str] = None) -> Optional[Dict]:
        """
        Get user profile
        
        Args:
            username: Username to lookup
            user_id: User ID to lookup
            device_id: Device ID to lookup
        
        Returns:
            Profile dict or None
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if user_id:
            cursor.execute("SELECT * FROM user_profiles WHERE id = ?", (user_id,))
        elif username:
            cursor.execute("SELECT * FROM user_profiles WHERE username = ?", (username,))
        elif device_id:
            cursor.execute("SELECT * FROM user_profiles WHERE device_id = ? LIMIT 1", (device_id,))
        else:
            # Get first profile (default)
            cursor.execute("SELECT * FROM user_profiles LIMIT 1")
        
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        profile = dict(row)
        if profile.get('preferences'):
            profile['preferences'] = json.loads(profile['preferences'])
        
        return profile
    
    def get_all_profiles(self) -> list:
        """Get all user profiles"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM user_profiles ORDER BY created_at DESC")
        profiles = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        for profile in profiles:
            if profile.get('preferences'):
                profile['preferences'] = json.loads(profile['preferences'])
        
        return profiles
    
    def sync_profile_to_device(self, username: str, target_device_id: str) -> bool:
        """
        Sync profile to another device
        
        Args:
            username: Username to sync
            target_device_id: Target device (potato, pizero)
        
        Returns:
            Success status
        """
        profile = self.get_profile(username=username)
        if not profile:
            return False
        
        # Create copy with new device_id
        self.create_or_update_profile(
            username=username,
            birth_month=profile.get('birth_month'),
            birth_day=profile.get('birth_day'),
            birth_year=profile.get('birth_year'),
            telegram_id=profile.get('telegram_id'),
            display_name=profile.get('display_name'),
            device_id=target_device_id,
            preferences=profile.get('preferences')
        )
        
        return True
    
    def format_profile(self, profile: Dict) -> str:
        """
        Format profile for display

        Args:
            profile: Profile dict

        Returns:
            Formatted string
        """
        text = f"👤 <b>Profile: {profile['username']}</b>\n\n"

        if profile.get('display_name'):
            text += f"📛 Display Name: {profile['display_name']}\n"

        # Security level
        if profile.get('security_level'):
            level_emoji = {
                'self': '🛡️',
                'friend': '🤝',
                'foe': '⚠️'
            }
            emoji = level_emoji.get(profile['security_level'], '🔒')
            text += f"{emoji} Security Level: {profile['security_level'].upper()}\n"

        # Password status
        has_password = bool(profile.get('password_hash'))
        text += f"🔐 Password: {'Set' if has_password else 'Not Set'}\n"

        if profile.get('birth_month') and profile.get('birth_day'):
            months = ['', 'January', 'February', 'March', 'April', 'May', 'June',
                     'July', 'August', 'September', 'October', 'November', 'December']
            month_name = months[profile['birth_month']]
            text += f"🎂 Birthday: {month_name} {profile['birth_day']}"
            if profile.get('birth_year'):
                text += f", {profile['birth_year']}"
            text += "\n"

        if profile.get('zodiac_sign'):
            zodiac_emoji = {
                'Aries': '♈', 'Taurus': '♉', 'Gemini': '♊', 'Cancer': '♋',
                'Leo': '♌', 'Virgo': '♍', 'Libra': '♎', 'Scorpio': '♏',
                'Sagittarius': '♐', 'Capricorn': '♑', 'Aquarius': '♒', 'Pisces': '♓'
            }
            emoji = zodiac_emoji.get(profile['zodiac_sign'], '⭐')
            text += f"{emoji} Zodiac: {profile['zodiac_sign']}\n"

        if profile.get('device_id'):
            text += f"🔧 Device: {profile['device_id']}\n"

        if profile.get('telegram_id'):
            text += f"💬 Telegram ID: {profile['telegram_id']}\n"

        # New profile fields
        if profile.get('avatar_emoji'):
            text += f"Avatar: {profile['avatar_emoji']}\n"

        if profile.get('opsec_score') is not None:
            score = profile['opsec_score']
            bar_filled = int(score / 10)
            bar_empty = 10 - bar_filled
            bar = '█' * bar_filled + '░' * bar_empty
            text += f"🛡️ OPSEC Score: [{bar}] {score:.0f}%\n"

        if profile.get('migration_progress') is not None:
            progress = profile['migration_progress']
            text += f"🦅 Liberation: {progress:.0f}%\n"

        return text

    def update_opsec_score(self, profile_id: int) -> float:
        """Recalculate and update OPSEC score based on account status"""
        from core.account_manager import AccountManager
        am = AccountManager(self.db_path)

        stats = am.get_liberation_stats(profile_id)
        total = stats.get('total', 0) or 1

        # Calculate score based on:
        # - MFA enabled (30%)
        # - Passwords in vault (20%)
        # - No breaches (30%)
        # - Migration progress (20%)
        mfa_score = (stats.get('mfa_enabled', 0) / total) * 30
        vault_score = (stats.get('passwords_stored', 0) / total) * 20
        breach_score = ((total - stats.get('breached', 0)) / total) * 30
        migration_score = stats.get('liberation_score', 0) * 0.2

        opsec_score = mfa_score + vault_score + breach_score + migration_score

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE user_profiles
            SET opsec_score = ?, migration_progress = ?, updated_at = ?
            WHERE id = ?
        """, (opsec_score, stats.get('liberation_score', 0),
              datetime.now().isoformat(), profile_id))
        conn.commit()
        conn.close()

        return opsec_score

    def get_profile_overview(self, profile_id: int) -> Optional[Dict]:
        """Get full profile overview including linked counts"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM v_profile_overview WHERE id = ?", (profile_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None


# =====================================================
#  CLI INTERFACE
# =====================================================
if __name__ == "__main__":
    import sys
    import argparse
    
    parser = argparse.ArgumentParser(description='NetPet Profile Manager')
    parser.add_argument('action', choices=['create', 'show', 'list', 'sync'], help='Action')
    parser.add_argument('--username', help='Username')
    parser.add_argument('--birth-month', type=int, help='Birth month (1-12)')
    parser.add_argument('--birth-day', type=int, help='Birth day (1-31)')
    parser.add_argument('--birth-year', type=int, help='Birth year')
    parser.add_argument('--device', default='potato', help='Device ID')
    parser.add_argument('--target-device', help='Target device for sync')
    parser.add_argument('--db', default='/opt/netpet/db/grimoire.db', help='Database path')
    
    args = parser.parse_args()
    
    manager = ProfileManager(args.db)
    
    if args.action == 'create':
        if not args.username:
            print("Error: --username required")
            sys.exit(1)
        user_id = manager.create_or_update_profile(
            username=args.username,
            birth_month=args.birth_month,
            birth_day=args.birth_day,
            birth_year=args.birth_year,
            device_id=args.device
        )
        print(f"Profile created/updated: user_id={user_id}")
        profile = manager.get_profile(user_id=user_id)
        print(manager.format_profile(profile))
    
    elif args.action == 'show':
        profile = manager.get_profile(username=args.username, device_id=args.device)
        if profile:
            print(manager.format_profile(profile))
        else:
            print("Profile not found")
    
    elif args.action == 'list':
        profiles = manager.get_all_profiles()
        for profile in profiles:
            print(manager.format_profile(profile))
            print("---")
    
    elif args.action == 'sync':
        if not args.username or not args.target_device:
            print("Error: --username and --target-device required")
            sys.exit(1)
        success = manager.sync_profile_to_device(args.username, args.target_device)
        if success:
            print(f"Profile synced to {args.target_device}")
        else:
            print("Sync failed")

