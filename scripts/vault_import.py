#!/usr/bin/env python3
"""
Vault Import - Import HeckSec vault entries into NetPet accounts table.
Only imports METADATA, never passwords.

Usage:
    python3 vault_import.py /path/to/vault.json

Can be run locally or copied to Potato.
"""

import json
import sys
import os
import sqlite3
import uuid
from urllib.parse import urlparse
from datetime import datetime

# Add parent for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from core.field_crypto import encrypt_field
    CRYPTO = True
except ImportError:
    CRYPTO = False
    def encrypt_field(v): return v

DB_PATH = "/opt/netpet/db/grimoire.db"


def extract_service(url: str) -> str:
    """Extract service name from URL"""
    try:
        hostname = urlparse(url).hostname or url
        # Remove www. and get base domain
        hostname = hostname.replace('www.', '')
        parts = hostname.split('.')
        if len(parts) >= 2:
            return parts[-2]  # e.g., 'github' from 'github.com'
        return hostname
    except:
        return url[:30] if url else 'unknown'


def categorize_service(service: str, url: str) -> str:
    """Guess category from service name"""
    service_lower = service.lower()
    url_lower = url.lower()
    
    categories = {
        'email': ['gmail', 'outlook', 'yahoo', 'proton', 'mail', 'icloud'],
        'social': ['twitter', 'facebook', 'instagram', 'linkedin', 'tiktok', 'reddit', 'discord'],
        'finance': ['bank', 'chase', 'wells', 'paypal', 'venmo', 'stripe', 'square'],
        'shopping': ['amazon', 'ebay', 'etsy', 'shopify', 'walmart', 'target'],
        'development': ['github', 'gitlab', 'bitbucket', 'vercel', 'netlify', 'aws', 'azure', 'digitalocean'],
        'cloud': ['dropbox', 'drive', 'onedrive', 'icloud', 'box'],
        'entertainment': ['netflix', 'spotify', 'youtube', 'hulu', 'disney', 'twitch'],
        'gaming': ['steam', 'epic', 'playstation', 'xbox', 'nintendo', 'riot'],
        'productivity': ['notion', 'slack', 'trello', 'asana', 'monday', 'zoom'],
    }
    
    for category, keywords in categories.items():
        if any(kw in service_lower or kw in url_lower for kw in keywords):
            return category
    return 'other'


def import_vault(vault_path: str, dry_run: bool = False):
    """Import vault entries into NetPet accounts"""
    
    # Load vault
    with open(vault_path, 'r') as f:
        vault = json.load(f)
    
    entries = vault.get('entries', [])
    print(f"📦 Found {len(entries)} vault entries")
    
    if dry_run:
        print("🔍 DRY RUN - no changes will be made\n")
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    imported = 0
    updated = 0
    skipped = 0
    
    for entry in entries:
        origin = entry.get('origin', '') or entry.get('url', '')
        username = entry.get('username', '')
        
        if not origin:
            skipped += 1
            continue
        
        service = extract_service(origin)
        category = categorize_service(service, origin)
        
        # Encrypt sensitive fields
        enc_username = encrypt_field(username) if username else None
        
        # Check if exists
        cursor.execute("""
            SELECT id FROM accounts WHERE service = ? AND (username = ? OR username = ?)
        """, (service, username, enc_username))
        existing = cursor.fetchone()
        
        if existing:
            if not dry_run:
                cursor.execute("""
                    UPDATE accounts SET 
                        account_url = ?,
                        has_password = ?,
                        has_totp = ?,
                        updated_at = ?
                    WHERE id = ?
                """, (origin, 1 if entry.get('encrypted') else 0, 
                      1 if entry.get('totp') else 0, datetime.now(), existing[0]))
            updated += 1
        else:
            account_id = f"acc_{uuid.uuid4().hex[:12]}"
            if not dry_run:
                cursor.execute("""
                    INSERT INTO accounts (id, profile_id, service, username, account_url, 
                                         service_category, has_password, has_totp, created_at)
                    VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?)
                """, (account_id, service, enc_username, origin, category,
                      1 if entry.get('encrypted') else 0, 
                      1 if entry.get('totp') else 0, datetime.now()))
            imported += 1
            
            if imported <= 10:  # Show first 10
                print(f"  ➕ {service} ({username[:20] if username else 'no user'})")
    
    if not dry_run:
        conn.commit()
    conn.close()
    
    print(f"\n✅ Import complete:")
    print(f"   New: {imported}")
    print(f"   Updated: {updated}")
    print(f"   Skipped: {skipped}")
    
    return imported, updated, skipped


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 vault_import.py /path/to/vault.json [--dry-run]")
        sys.exit(1)
    
    vault_path = sys.argv[1]
    dry_run = '--dry-run' in sys.argv
    
    import_vault(vault_path, dry_run)

