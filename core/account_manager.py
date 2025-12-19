#!/usr/bin/env python3
"""
NetPet Account Manager
Manages accounts linked to user profiles for OPSEC liberation tracking.
Secrets are NOT stored here - only metadata. Use HeckSec vault for passwords/keys.
"""

import sqlite3
import json
import uuid
from typing import Dict, Optional, List, Tuple
from datetime import datetime


class AccountManager:
    """Manages account metadata for OPSEC liberation"""

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path

    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _generate_id(self) -> str:
        """Generate account ID"""
        return f"acc_{uuid.uuid4().hex[:12]}"

    # =========================================================================
    # ACCOUNT CRUD
    # =========================================================================

    def create_account(
        self,
        profile_id: int,
        service: str,
        username: Optional[str] = None,
        email: Optional[str] = None,
        service_category: Optional[str] = None,
        account_url: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        importance: str = "medium",
        migration_from: Optional[str] = None,
        label: Optional[str] = None
    ) -> Optional[str]:
        """
        Create a new account entry (metadata only).
        
        Args:
            profile_id: Owner profile ID
            service: Service name (gmail, github, chase_bank, etc.)
            username: Username on the service
            email: Email used for this account
            service_category: Category (email, social, finance, etc.)
            account_url: Direct login URL
            notes: Any notes
            tags: List of tags
            importance: low, medium, high, critical
            migration_from: If migrating from another service (google, apple, etc.)
        
        Returns:
            Account ID or None on failure
        """
        account_id = self._generate_id()
        conn = self.get_connection()
        cursor = conn.cursor()

        # Auto-detect corporate tracker
        corporate_trackers = ['google', 'gmail', 'apple', 'icloud', 'meta', 'facebook', 
                             'instagram', 'whatsapp', 'microsoft', 'outlook', 'amazon']
        is_corporate = any(t in service.lower() for t in corporate_trackers)

        try:
            cursor.execute("""
                INSERT INTO accounts (
                    id, profile_id, service, username, email, service_category,
                    account_url, notes, tags, importance, migration_from,
                    is_corporate_tracker, label, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                account_id, profile_id, service, username, email, service_category,
                account_url, notes, json.dumps(tags or []), importance, migration_from,
                is_corporate, label, datetime.now().isoformat(), datetime.now().isoformat()
            ))
            
            # Log event
            self._log_event(cursor, account_id, 'created', {'service': service})
            
            conn.commit()
            return account_id
        except Exception as e:
            print(f"Error creating account: {e}")
            return None
        finally:
            conn.close()

    def get_account(self, account_id: str) -> Optional[Dict]:
        """Get account by ID"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM accounts WHERE id = ?", (account_id,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            account = dict(row)
            if account.get('tags'):
                account['tags'] = json.loads(account['tags'])
            return account
        return None

    def get_accounts_for_profile(self, profile_id: int, 
                                  category: Optional[str] = None,
                                  migration_status: Optional[str] = None) -> List[Dict]:
        """Get all accounts for a profile with optional filters"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        query = "SELECT * FROM accounts WHERE profile_id = ?"
        params = [profile_id]
        
        if category:
            query += " AND service_category = ?"
            params.append(category)
        if migration_status:
            query += " AND migration_status = ?"
            params.append(migration_status)
        
        query += " ORDER BY importance DESC, service"
        cursor.execute(query, params)
        
        accounts = []
        for row in cursor.fetchall():
            account = dict(row)
            if account.get('tags'):
                account['tags'] = json.loads(account['tags'])
            accounts.append(account)
        
        conn.close()
        return accounts

    def update_account(self, account_id: str, **kwargs) -> bool:
        """Update account fields"""
        if not kwargs:
            return False
            
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Handle tags JSON
        if 'tags' in kwargs and isinstance(kwargs['tags'], list):
            kwargs['tags'] = json.dumps(kwargs['tags'])
        
        kwargs['updated_at'] = datetime.now().isoformat()
        
        fields = ", ".join(f"{k} = ?" for k in kwargs.keys())
        values = list(kwargs.values()) + [account_id]

        cursor.execute(f"UPDATE accounts SET {fields} WHERE id = ?", values)
        success = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return success

    def delete_account(self, account_id: str) -> bool:
        """Delete an account"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        success = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return success

    # =========================================================================
    # MIGRATION TRACKING
    # =========================================================================

    def set_migration_status(self, account_id: str, status: str,
                            notes: Optional[str] = None) -> bool:
        """
        Update migration status for OPSEC liberation tracking.

        Statuses: unknown, pending, exported, migrated, deleted
        """
        valid_statuses = ['unknown', 'pending', 'exported', 'migrated', 'deleted']
        if status not in valid_statuses:
            return False

        update = {'migration_status': status}
        if notes:
            update['migration_notes'] = notes
        if status == 'migrated':
            update['migrated_at'] = datetime.now().isoformat()

        success = self.update_account(account_id, **update)

        if success:
            conn = self.get_connection()
            self._log_event(conn.cursor(), account_id, f'migration_{status}', {'notes': notes})
            conn.commit()
            conn.close()

        return success

    def set_security_status(self, account_id: str,
                           has_password: bool = False,
                           has_totp: bool = False,
                           mfa_enabled: bool = False,
                           mfa_type: Optional[str] = None,
                           password_strength: Optional[str] = None) -> bool:
        """Update security status for an account"""
        return self.update_account(
            account_id,
            has_password=has_password,
            has_totp=has_totp,
            mfa_enabled=mfa_enabled,
            mfa_type=mfa_type,
            password_strength=password_strength
        )

    def mark_breach(self, account_id: str, source: str) -> bool:
        """Mark account as breached"""
        success = self.update_account(
            account_id,
            breach_detected=True,
            breach_date=datetime.now().isoformat(),
            breach_source=source,
            risk_level='critical'
        )

        if success:
            conn = self.get_connection()
            self._log_event(conn.cursor(), account_id, 'breach_detected', {'source': source})
            conn.commit()
            conn.close()

        return success

    # =========================================================================
    # STATISTICS & REPORTS
    # =========================================================================

    def get_liberation_stats(self, profile_id: int) -> Dict:
        """Get OPSEC liberation statistics for a profile"""
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN migration_status = 'migrated' THEN 1 ELSE 0 END) as migrated,
                SUM(CASE WHEN migration_status = 'deleted' THEN 1 ELSE 0 END) as deleted,
                SUM(CASE WHEN migration_status = 'pending' THEN 1 ELSE 0 END) as pending,
                SUM(CASE WHEN is_corporate_tracker = 1 THEN 1 ELSE 0 END) as corporate,
                SUM(CASE WHEN breach_detected = 1 THEN 1 ELSE 0 END) as breached,
                SUM(CASE WHEN mfa_enabled = 1 THEN 1 ELSE 0 END) as mfa_enabled,
                SUM(CASE WHEN has_password = 1 THEN 1 ELSE 0 END) as passwords_stored
            FROM accounts WHERE profile_id = ?
        """, (profile_id,))

        row = cursor.fetchone()
        conn.close()

        stats = dict(row) if row else {}

        # Calculate liberation score
        total = stats.get('total', 0) or 0
        migrated = stats.get('migrated', 0) or 0
        deleted = stats.get('deleted', 0) or 0

        if total > 0:
            stats['liberation_score'] = round(((migrated + deleted) / total) * 100, 1)
        else:
            stats['liberation_score'] = 0

        return stats

    def get_corporate_trackers(self, profile_id: int) -> List[Dict]:
        """Get all accounts that are corporate trackers (Google, Apple, etc.)"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM accounts
            WHERE profile_id = ? AND is_corporate_tracker = 1
            ORDER BY risk_level DESC, service
        """, (profile_id,))

        accounts = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return accounts

    # =========================================================================
    # EVENT LOGGING
    # =========================================================================

    def _log_event(self, cursor, account_id: str, event_type: str,
                   event_data: Optional[Dict] = None):
        """Log an account event"""
        cursor.execute("""
            INSERT INTO account_events (account_id, event_type, event_data, created_at)
            VALUES (?, ?, ?, ?)
        """, (account_id, event_type, json.dumps(event_data or {}),
              datetime.now().isoformat()))

    # =========================================================================
    # FORMATTING
    # =========================================================================

    def format_account(self, account: Dict, verbose: bool = False) -> str:
        """Format account for Telegram display"""
        # Emoji based on category
        category_emoji = {
            'email': '📧', 'social': '📱', 'cloud': '☁️', 'finance': '💰',
            'shopping': '🛒', 'gaming': '🎮', 'dev': '💻', 'vpn': '🔒',
            'communication': '💬', 'auth': '🛡️', 'ai': '🤖'
        }
        emoji = category_emoji.get(account.get('service_category'), '🔗')

        # Risk indicator
        risk_emoji = {'low': '🟢', 'medium': '🟡', 'high': '🟠', 'critical': '🔴'}
        risk = risk_emoji.get(account.get('risk_level', 'medium'), '⚪')

        text = f"{emoji} <b>{account['service']}</b> {risk}\n"

        if account.get('username'):
            text += f"   👤 {account['username']}\n"
        if account.get('email'):
            text += f"   📧 {account['email']}\n"

        # Security status
        security = []
        if account.get('mfa_enabled'):
            security.append('🔐MFA')
        if account.get('has_password'):
            security.append('🔑Stored')
        if account.get('breach_detected'):
            security.append('⚠️BREACH')
        if security:
            text += f"   {' '.join(security)}\n"

        # Migration status
        migration_emoji = {
            'unknown': '❓', 'pending': '⏳', 'exported': '📤',
            'migrated': '✅', 'deleted': '🗑️'
        }
        mig_status = account.get('migration_status', 'unknown')
        mig_emoji = migration_emoji.get(mig_status, '❓')
        text += f"   {mig_emoji} {mig_status.upper()}\n"

        if verbose and account.get('notes'):
            text += f"   📝 {account['notes']}\n"

        return text

    def format_liberation_stats(self, stats: Dict) -> str:
        """Format liberation stats for display"""
        text = "🛡️ <b>OPSEC Liberation Status</b>\n\n"

        score = stats.get('liberation_score', 0)
        bar_filled = int(score / 10)
        bar_empty = 10 - bar_filled
        progress_bar = '█' * bar_filled + '░' * bar_empty

        text += f"Progress: [{progress_bar}] {score}%\n\n"

        text += f"📊 <b>Accounts:</b> {stats.get('total', 0)}\n"
        text += f"✅ Migrated: {stats.get('migrated', 0)}\n"
        text += f"🗑️ Deleted: {stats.get('deleted', 0)}\n"
        text += f"⏳ Pending: {stats.get('pending', 0)}\n\n"

        text += f"👁️ Corporate Trackers: {stats.get('corporate', 0)}\n"
        text += f"⚠️ Breached: {stats.get('breached', 0)}\n"
        text += f"🔐 MFA Enabled: {stats.get('mfa_enabled', 0)}\n"
        text += f"🔑 Passwords Stored: {stats.get('passwords_stored', 0)}\n"

        return text

    # =========================================================================
    # TOTP AUTHENTICATOR (NetPet AS your authenticator)
    # =========================================================================

    def set_totp_secret(self, account_id: str, secret: str,
                        algorithm: str = 'SHA1', digits: int = 6,
                        period: int = 30) -> bool:
        """Store TOTP secret for an account"""
        import pyotp

        # Validate secret
        try:
            totp = pyotp.TOTP(secret)
            totp.now()  # Test generation
        except Exception as e:
            print(f"Invalid TOTP secret: {e}")
            return False

        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE accounts
            SET totp_secret = ?, totp_algorithm = ?, totp_digits = ?,
                totp_period = ?, has_totp = 1, updated_at = ?
            WHERE id = ?
        """, (secret, algorithm, digits, period, datetime.now().isoformat(), account_id))

        success = cursor.rowcount > 0
        if success:
            self._log_event(cursor, account_id, 'totp_added', {})

        conn.commit()
        conn.close()
        return success

    def get_totp_code(self, account_id: str) -> Optional[Dict]:
        """Generate current TOTP code for an account"""
        import pyotp
        import time

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT service, label, username, totp_secret, totp_algorithm,
                   totp_digits, totp_period
            FROM accounts WHERE id = ? AND totp_secret IS NOT NULL
        """, (account_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        secret = row['totp_secret']
        period = row['totp_period'] or 30

        totp = pyotp.TOTP(secret, digits=row['totp_digits'] or 6, interval=period)
        code = totp.now()

        # Calculate time remaining
        time_remaining = period - (int(time.time()) % period)

        return {
            'service': row['service'],
            'label': row['label'],
            'username': row['username'],
            'code': code,
            'time_remaining': time_remaining,
            'period': period
        }

    def get_totp_codes_by_service(self, profile_id: int, service: str) -> List[Dict]:
        """Get TOTP codes for all accounts of a service"""
        import pyotp
        import time

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, service, label, username, totp_secret, totp_digits, totp_period
            FROM accounts
            WHERE profile_id = ? AND LOWER(service) = LOWER(?) AND totp_secret IS NOT NULL
        """, (profile_id, service))
        rows = cursor.fetchall()
        conn.close()

        codes = []
        for row in rows:
            period = row['totp_period'] or 30
            totp = pyotp.TOTP(row['totp_secret'], digits=row['totp_digits'] or 6, interval=period)
            time_remaining = period - (int(time.time()) % period)

            codes.append({
                'id': row['id'],
                'service': row['service'],
                'label': row['label'],
                'username': row['username'],
                'code': totp.now(),
                'time_remaining': time_remaining
            })

        return codes

    def get_all_totp_accounts(self, profile_id: int) -> List[Dict]:
        """Get all accounts with TOTP enabled"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, service, label, username, email
            FROM accounts
            WHERE profile_id = ? AND totp_secret IS NOT NULL
            ORDER BY service, label
        """, (profile_id,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def remove_totp_secret(self, account_id: str) -> bool:
        """Remove TOTP secret from an account"""
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE accounts
            SET totp_secret = NULL, has_totp = 0, updated_at = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), account_id))

        success = cursor.rowcount > 0
        if success:
            self._log_event(cursor, account_id, 'totp_removed', {})

        conn.commit()
        conn.close()
        return success

    def format_totp_code(self, totp_data: Dict) -> str:
        """Format a single TOTP code for display"""
        service = totp_data['service']
        label = totp_data.get('label', '')
        username = totp_data.get('username', '')
        code = totp_data['code']
        remaining = totp_data['time_remaining']

        # Visual time indicator
        if remaining > 20:
            time_emoji = '🟢'
        elif remaining > 10:
            time_emoji = '🟡'
        else:
            time_emoji = '🔴'

        # Build display
        display_name = service.title()
        if label:
            display_name += f" ({label})"
        elif username:
            display_name += f" ({username})"

        return f"{time_emoji} <b>{display_name}</b>\n   <code>{code}</code> ({remaining}s)"

