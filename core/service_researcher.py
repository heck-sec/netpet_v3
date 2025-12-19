#!/usr/bin/env python3
"""
NetPet Service Researcher
Uses n8n AI workflow to research service/website OPSEC information.
Populates site_knowledge table with password reset flows, 2FA support, closure methods, etc.
"""

import sqlite3
import json
import requests
import logging
from typing import Dict, Optional, List
from datetime import datetime

logger = logging.getLogger(__name__)

class ServiceResearcher:
    """Research services for OPSEC information"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.n8n_webhook_url = self._load_n8n_url()
    
    def _load_n8n_url(self) -> Optional[str]:
        """Load n8n webhook URL from config"""
        try:
            with open('/opt/netpet/data/n8n_webhook.txt', 'r') as f:
                return f.read().strip()
        except:
            return "http://100.72.32.3:5678/webhook/netpet_ai"
    
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_site_knowledge(self, domain: str) -> Optional[Dict]:
        """Get existing knowledge for a domain"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM site_knowledge WHERE domain = ?", (domain,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    def research_service(self, domain: str, force: bool = False) -> Dict:
        """
        Research a service using n8n AI workflow.
        
        Args:
            domain: Domain to research (e.g., 'github.com', 'netflix.com')
            force: Force re-research even if already in database
        
        Returns:
            Dict with research results
        """
        # Check existing knowledge
        existing = self.get_site_knowledge(domain)
        if existing and not force:
            age_days = self._get_age_days(existing.get('last_verified'))
            if age_days and age_days < 30:  # Use cached if < 30 days old
                return {
                    'status': 'cached',
                    'domain': domain,
                    'data': existing,
                    'message': f'Using cached knowledge ({age_days} days old)'
                }
        
        # Build research prompt for n8n
        prompt = self._build_research_prompt(domain)
        
        # Send to n8n
        try:
            response = requests.post(
                self.n8n_webhook_url,
                json={
                    'command': 'research_service',
                    'domain': domain,
                    'prompt': prompt,
                    'request_type': 'service_osint'
                },
                timeout=60
            )
            
            if response.status_code == 200:
                data = response.json()
                research = data.get('research', data.get('response', {}))
                
                # Save to database
                if research:
                    self._save_research(domain, research)
                
                return {
                    'status': 'success',
                    'domain': domain,
                    'data': research,
                    'message': 'Research complete'
                }
            else:
                return {
                    'status': 'error',
                    'domain': domain,
                    'error': f'n8n returned {response.status_code}'
                }
        except Exception as e:
            logger.error(f"Research failed: {e}")
            return {
                'status': 'error',
                'domain': domain,
                'error': str(e)
            }
    
    def _build_research_prompt(self, domain: str) -> str:
        """Build OSINT research prompt"""
        return f"""Research the service at {domain} for OPSEC purposes. Find:

1. **Security Features**:
   - Does it support 2FA? What methods? (TOTP, SMS, hardware key, passkey)
   - Password requirements (min/max length, complexity)
   - Does it support passkeys/WebAuthn?

2. **Email Features**:
   - Does it support plus-alias emails? (user+tag@gmail.com)
   - Can usernames be changed?

3. **Password Reset**:
   - URL for password reset
   - Method (email, SMS, security questions)
   - Any special notes

4. **Account Closure**:
   - URL to delete account (if self-service)
   - Method (self-service, email request, phone required, impossible)
   - Difficulty (1-5 scale)
   - Data retention after closure

5. **Data Export**:
   - Can you export your data?
   - What formats?
   - URL for data export

6. **Privacy/Tracking**:
   - Is this a corporate tracker? (Google, Meta, etc.)
   - Tracking level (none, minimal, moderate, extensive, invasive)
   - Data sharing partners

Return as structured JSON."""
    
    def _save_research(self, domain: str, research: Dict) -> bool:
        """Save research results to site_knowledge table"""
        conn = self.get_connection()
        cursor = conn.cursor()
        now = datetime.now().isoformat()

        try:
            # Map research to columns
            data = {
                'domain': domain,
                'display_name': research.get('display_name', domain.split('.')[0].title()),
                'category': research.get('category'),
                'supports_2fa': research.get('supports_2fa'),
                'twofa_methods': json.dumps(research.get('twofa_methods', [])) if research.get('twofa_methods') else None,
                'supports_passkeys': research.get('supports_passkeys'),
                'supports_plus_alias': research.get('supports_plus_alias'),
                'password_reset_url': research.get('password_reset_url'),
                'password_reset_method': research.get('password_reset_method'),
                'password_reset_notes': research.get('password_reset_notes'),
                'account_close_url': research.get('account_close_url'),
                'account_close_method': research.get('account_close_method'),
                'account_close_difficulty': research.get('account_close_difficulty'),
                'account_close_notes': research.get('account_close_notes'),
                'data_export_url': research.get('data_export_url'),
                'is_corporate_tracker': research.get('is_corporate_tracker', False),
                'tracking_level': research.get('tracking_level'),
                'learned_from': 'n8n_research',
                'confidence': research.get('confidence', 0.7),
                'last_verified': now,
                'updated_at': now
            }

            cursor.execute("""
                INSERT INTO site_knowledge (domain, display_name, category, supports_2fa, twofa_methods,
                    supports_passkeys, supports_plus_alias, password_reset_url, password_reset_method,
                    password_reset_notes, account_close_url, account_close_method, account_close_difficulty,
                    account_close_notes, data_export_url, is_corporate_tracker, tracking_level,
                    learned_from, confidence, last_verified, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(domain) DO UPDATE SET
                    display_name = COALESCE(excluded.display_name, site_knowledge.display_name),
                    category = COALESCE(excluded.category, site_knowledge.category),
                    supports_2fa = COALESCE(excluded.supports_2fa, site_knowledge.supports_2fa),
                    twofa_methods = COALESCE(excluded.twofa_methods, site_knowledge.twofa_methods),
                    supports_passkeys = COALESCE(excluded.supports_passkeys, site_knowledge.supports_passkeys),
                    supports_plus_alias = COALESCE(excluded.supports_plus_alias, site_knowledge.supports_plus_alias),
                    password_reset_url = COALESCE(excluded.password_reset_url, site_knowledge.password_reset_url),
                    password_reset_method = COALESCE(excluded.password_reset_method, site_knowledge.password_reset_method),
                    password_reset_notes = COALESCE(excluded.password_reset_notes, site_knowledge.password_reset_notes),
                    account_close_url = COALESCE(excluded.account_close_url, site_knowledge.account_close_url),
                    account_close_method = COALESCE(excluded.account_close_method, site_knowledge.account_close_method),
                    account_close_difficulty = COALESCE(excluded.account_close_difficulty, site_knowledge.account_close_difficulty),
                    account_close_notes = COALESCE(excluded.account_close_notes, site_knowledge.account_close_notes),
                    data_export_url = COALESCE(excluded.data_export_url, site_knowledge.data_export_url),
                    is_corporate_tracker = COALESCE(excluded.is_corporate_tracker, site_knowledge.is_corporate_tracker),
                    tracking_level = COALESCE(excluded.tracking_level, site_knowledge.tracking_level),
                    learned_from = excluded.learned_from,
                    confidence = excluded.confidence,
                    last_verified = excluded.last_verified,
                    updated_at = excluded.updated_at
            """, tuple(data.values()))

            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Failed to save research: {e}")
            return False
        finally:
            conn.close()

    def _get_age_days(self, timestamp_str: Optional[str]) -> Optional[int]:
        """Get age in days from timestamp"""
        if not timestamp_str:
            return None
        try:
            ts = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            return (datetime.now() - ts.replace(tzinfo=None)).days
        except:
            return None

    def get_all_knowledge(self, category: Optional[str] = None) -> List[Dict]:
        """Get all site knowledge, optionally filtered by category"""
        conn = self.get_connection()
        cursor = conn.cursor()

        if category:
            cursor.execute("SELECT * FROM site_knowledge WHERE category = ? ORDER BY domain", (category,))
        else:
            cursor.execute("SELECT * FROM site_knowledge ORDER BY domain")

        results = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return results

    def format_knowledge_summary(self, domain: str) -> str:
        """Format site knowledge as readable text"""
        data = self.get_site_knowledge(domain)
        if not data:
            return f"❓ No knowledge for {domain}"

        msg = f"📚 <b>{data.get('display_name', domain)}</b>\n\n"

        # Security
        if data.get('supports_2fa'):
            methods = json.loads(data['twofa_methods']) if data.get('twofa_methods') else []
            msg += f"🔐 2FA: ✅ ({', '.join(methods) if methods else 'supported'})\n"
        else:
            msg += "🔐 2FA: ❌\n"

        if data.get('supports_passkeys'):
            msg += "🔑 Passkeys: ✅\n"

        # Email
        if data.get('supports_plus_alias') is not None:
            msg += f"📧 Plus alias: {'✅' if data['supports_plus_alias'] else '❌'}\n"

        # Closure
        if data.get('account_close_method'):
            diff = data.get('account_close_difficulty', '?')
            msg += f"\n🚪 <b>Account Closure</b>\n"
            msg += f"Method: {data['account_close_method']}\n"
            msg += f"Difficulty: {'⭐' * int(diff) if str(diff).isdigit() else '?'}\n"
            if data.get('account_close_url'):
                msg += f"URL: {data['account_close_url']}\n"

        # Tracking
        if data.get('is_corporate_tracker'):
            msg += f"\n⚠️ Corporate tracker ({data.get('tracking_level', 'unknown')} tracking)\n"

        return msg

