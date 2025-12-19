#!/usr/bin/env python3
"""
NetPet Credential Proxy
Secure credential handling - AI never sees raw passwords.

Architecture:
- AI works with reference tokens like CRED_gmail_001
- This proxy resolves references to actual credentials
- Credentials fetched from HeckSec vault or grimoire.db accounts table
- All operations happen in isolated sandbox
- Credentials NEVER appear in logs, responses, or AI context
"""
import os
import sqlite3
import logging
import secrets
import hashlib
from typing import Dict, Optional, List
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

DB_PATH = os.environ.get('DB_PATH', '/opt/netpet/db/grimoire.db')

# Credential reference format: CRED_{service}_{id}
# Example: CRED_gmail_001, CRED_netflix_002


class CredentialProxy:
    """
    Secure proxy for credential operations.
    
    AI agents request credentials by reference token.
    This proxy resolves tokens to actual values in a sandboxed context.
    Actual credentials are NEVER returned to AI or logged.
    """
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
        self._temp_tokens = {}  # ref -> {token, expires, used}
        
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def list_credentials(self, profile_id: int = None) -> List[Dict]:
        """
        List available credentials (references only, NO actual passwords).
        Safe to return to AI.
        """
        conn = self._get_conn()
        cursor = conn.cursor()
        
        query = """
            SELECT id, service, service_category, username, email,
                   has_password, has_totp, risk_level, migration_status
            FROM accounts
        """
        params = []
        
        if profile_id:
            query += " WHERE profile_id = ?"
            params.append(profile_id)
        
        cursor.execute(query, params)
        
        credentials = []
        for row in cursor.fetchall():
            # Generate reference token (safe to share with AI)
            ref = f"CRED_{row['service'].lower().replace(' ', '_')}_{row['id'][-3:]}"
            credentials.append({
                'ref': ref,
                'service': row['service'],
                'category': row['service_category'],
                'username': row['username'],
                'email': row['email'],
                'has_password': bool(row['has_password']),
                'has_totp': bool(row['has_totp']),
                'risk_level': row['risk_level'],
            })
        
        conn.close()
        return credentials
    
    def create_temp_token(self, cred_ref: str, ttl_seconds: int = 300) -> Optional[str]:
        """
        Create a one-time-use token for credential access.
        Token expires after ttl_seconds or first use.
        Returns token string (NOT the actual credential).
        """
        # Validate reference exists
        if not self._validate_ref(cred_ref):
            logger.warning(f"Invalid credential reference: {cred_ref}")
            return None
        
        # Generate secure token
        token = secrets.token_urlsafe(32)
        
        self._temp_tokens[token] = {
            'ref': cred_ref,
            'expires': datetime.now() + timedelta(seconds=ttl_seconds),
            'used': False,
        }
        
        logger.info(f"Created temp token for {cred_ref} (TTL: {ttl_seconds}s)")
        return token
    
    def _validate_ref(self, cred_ref: str) -> bool:
        """Validate a credential reference exists"""
        if not cred_ref.startswith('CRED_'):
            return False
        
        # Extract account ID from reference
        parts = cred_ref.split('_')
        if len(parts) < 3:
            return False
        
        account_suffix = parts[-1]
        
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM accounts WHERE id LIKE ?", (f'%{account_suffix}',))
        exists = cursor.fetchone() is not None
        conn.close()
        
        return exists
    
    def resolve_for_action(self, token: str) -> Optional[Dict]:
        """
        Resolve a temp token to actual credentials.
        INTERNAL USE ONLY - for browser worker sandbox.
        Returns credentials dict or None if invalid/expired.
        
        WARNING: This returns actual credentials.
        NEVER expose this to AI or external callers.
        """
        if token not in self._temp_tokens:
            logger.warning("Invalid token attempted")
            return None
        
        token_data = self._temp_tokens[token]
        
        # Check expiry
        if datetime.now() > token_data['expires']:
            del self._temp_tokens[token]
            logger.warning("Expired token attempted")
            return None
        
        # Check if already used (one-time tokens)
        if token_data['used']:
            logger.warning("Reused token attempted")
            return None
        
        # Mark as used
        token_data['used'] = True
        
        # Fetch actual credential
        cred_ref = token_data['ref']
        account_suffix = cred_ref.split('_')[-1]
        
        conn = self._get_conn()
        cursor = conn.cursor()
        
        # Get credential (including vault_entry_id for HeckSec lookup)
        cursor.execute("""
            SELECT service, username, email, vault_entry_id
            FROM accounts WHERE id LIKE ?
        """, (f'%{account_suffix}',))
        
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return None
        
        # If vault_entry_id exists, fetch from HeckSec
        # Otherwise return what we have (password stored elsewhere)
        result = {
            'service': row['service'],
            'username': row['username'],
            'email': row['email'],
            'vault_entry_id': row['vault_entry_id'],
            # Password fetched from HeckSec vault by browser_worker
        }
        
        # Clean up token after successful resolution
        del self._temp_tokens[token]
        
        return result
    
    def cleanup_expired(self):
        """Remove expired tokens"""
        now = datetime.now()
        expired = [k for k, v in self._temp_tokens.items() if now > v['expires']]
        for k in expired:
            del self._temp_tokens[k]
        if expired:
            logger.info(f"Cleaned up {len(expired)} expired tokens")

