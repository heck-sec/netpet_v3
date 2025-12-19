#!/usr/bin/env python3
"""
NetPet Grimoire - Central Registry System

THE source of truth for:
- Services (Whisper, Vosk, OpenWakeWord, etc.)
- Engines (transcription, tts, wake_word, ai_chat)
- Engine Profiles (jarvis, local_only, stealth)
- API Keys (with fallback chain when missing)
- Knowledge entries with synchronicity linking

Usage:
    from core.grimoire import Grimoire
    g = Grimoire()
    
    # Get best available service for a capability
    svc = g.get_best_service('transcription')  # Returns Vosk if no OpenAI key
    
    # Use an engine (auto-routes to best service)
    result = g.use_engine('transcription', audio_path='/tmp/audio.wav')
    
    # Switch profiles
    g.set_profile('local_only')  # All local services, no API keys needed
    
    # API keys
    g.set_api_key('OPENAI_API_KEY', 'sk-...')
    if g.has_api_key('OPENAI_API_KEY'):
        ...
"""

import os
import json
import sqlite3
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger('netpet.grimoire')

DB_PATH = os.getenv('NETPET_DB', '/opt/netpet/db/grimoire.db')


@dataclass
class Service:
    """Represents a registered service"""
    id: str
    name: str
    category: str
    tier: str
    requires_api_key: Optional[str]
    fallback_service: Optional[str]
    is_local: bool
    is_enabled: bool
    priority: int
    config: Dict[str, Any]
    package_name: Optional[str]


@dataclass  
class Engine:
    """Represents a capability engine"""
    id: str
    name: str
    description: str
    default_service: Optional[str]
    fallback_chain: List[str]
    current_service: Optional[str]


class Grimoire:
    """Central registry for NetPet services, engines, and knowledge"""
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
        self._ensure_tables()
    
    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _ensure_tables(self) -> None:
        """Create tables if they don't exist (idempotent)"""
        conn = self._get_conn()
        try:
            # Ensure system_config exists (may already be there from existing DB)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS system_config (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Run grimoire schema
            schema_path = Path(__file__).parent.parent / 'db' / 'schema' / '002_grimoire_registry.sql'
            if schema_path.exists():
                with open(schema_path) as f:
                    conn.executescript(f.read())
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to create tables: {e}")
        finally:
            conn.close()
    
    # =========================================================
    #  SERVICE METHODS
    # =========================================================
    
    def get_service(self, service_id: str) -> Optional[Service]:
        """Get a specific service by ID"""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM service_registry WHERE id = ?", (service_id,)
        ).fetchone()
        conn.close()
        
        if not row:
            return None
        return self._row_to_service(row)
    
    def get_services_by_category(self, category: str) -> List[Service]:
        """Get all services for a category, ordered by priority"""
        conn = self._get_conn()
        rows = conn.execute("""
            SELECT * FROM service_registry 
            WHERE category = ? AND is_enabled = 1
            ORDER BY priority DESC
        """, (category,)).fetchall()
        conn.close()
        return [self._row_to_service(r) for r in rows]
    
    def get_best_service(self, category: str) -> Optional[Service]:
        """
        Get the best available service for a category.
        Respects: priority > API key availability > fallback chain
        """
        services = self.get_services_by_category(category)
        
        for svc in services:
            # If service needs API key, check if we have it
            if svc.requires_api_key:
                if self.has_api_key(svc.requires_api_key):
                    return svc
                # No key, try fallback
                continue
            # No key required, use it
            return svc
        
        # Nothing found, try fallback chain from engine
        engine = self.get_engine(category)
        if engine and engine.fallback_chain:
            for fallback_id in engine.fallback_chain:
                svc = self.get_service(fallback_id)
                if svc and svc.is_enabled:
                    if not svc.requires_api_key or self.has_api_key(svc.requires_api_key):
                        return svc

        return None

    def _row_to_service(self, row: sqlite3.Row) -> Service:
        """Convert DB row to Service dataclass"""
        config = {}
        if row['config_json']:
            try:
                config = json.loads(row['config_json'])
            except json.JSONDecodeError:
                pass

        return Service(
            id=row['id'],
            name=row['name'],
            category=row['category'],
            tier=row['tier'],
            requires_api_key=row['requires_api_key'],
            fallback_service=row['fallback_service'],
            is_local=bool(row['is_local']),
            is_enabled=bool(row['is_enabled']),
            priority=row['priority'],
            config=config,
            package_name=row['package_name']
        )

    # =========================================================
    #  ENGINE METHODS
    # =========================================================

    def get_engine(self, engine_id: str) -> Optional[Engine]:
        """Get engine by ID"""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM engine_registry WHERE id = ?", (engine_id,)
        ).fetchone()
        conn.close()

        if not row:
            return None

        fallback_chain = []
        if row['fallback_chain']:
            try:
                fallback_chain = json.loads(row['fallback_chain'])
            except json.JSONDecodeError:
                pass

        return Engine(
            id=row['id'],
            name=row['name'],
            description=row['description'] or '',
            default_service=row['default_service'],
            fallback_chain=fallback_chain,
            current_service=row['current_service']
        )

    def use_engine(self, engine_id: str) -> Service:
        """
        Use an engine - routes to best available service.
        Returns the service to use, caller handles the actual call.
        """
        service = self.get_best_service(engine_id)
        if not service:
            raise RuntimeError(f"No available service for engine: {engine_id}")

        # Update usage stats
        conn = self._get_conn()
        conn.execute("""
            UPDATE engine_registry
            SET current_service = ?, last_used = datetime('now'), usage_count = usage_count + 1
            WHERE id = ?
        """, (service.id, engine_id))
        conn.commit()
        conn.close()

        logger.info(f"Engine '{engine_id}' using service '{service.id}'")
        return service

    # =========================================================
    #  PROFILE METHODS
    # =========================================================

    def get_active_profile(self) -> Optional[Dict]:
        """Get the currently active engine profile"""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM engine_profiles WHERE is_active = 1"
        ).fetchone()
        conn.close()

        if not row:
            return None

        return {
            'id': row['id'],
            'name': row['name'],
            'description': row['description'],
            'config': json.loads(row['config_json']) if row['config_json'] else {},
            'requires_internet': bool(row['requires_internet']),
            'requires_api_keys': json.loads(row['requires_api_keys']) if row['requires_api_keys'] else []
        }

    def set_profile(self, profile_id: str) -> bool:
        """Activate an engine profile"""
        conn = self._get_conn()
        conn.execute("UPDATE engine_profiles SET is_active = 0")
        result = conn.execute(
            "UPDATE engine_profiles SET is_active = 1 WHERE id = ?", (profile_id,)
        )
        conn.commit()
        success = result.rowcount > 0
        conn.close()

        if success:
            logger.info(f"Activated profile: {profile_id}")
        return success

    def list_profiles(self) -> List[Dict]:
        """List all available profiles"""
        conn = self._get_conn()
        rows = conn.execute("SELECT * FROM engine_profiles ORDER BY name").fetchall()
        conn.close()

        return [{
            'id': r['id'],
            'name': r['name'],
            'is_active': bool(r['is_active']),
            'requires_internet': bool(r['requires_internet'])
        } for r in rows]

    # =========================================================
    #  API KEY METHODS
    # =========================================================

    def get_api_key(self, key_name: str) -> Optional[str]:
        """Get an API key from system_config"""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT value FROM system_config WHERE key = ?", (key_name.upper(),)
        ).fetchone()
        conn.close()
        return row['value'] if row else None

    def has_api_key(self, key_name: str) -> bool:
        """Check if an API key exists and is non-empty"""
        key = self.get_api_key(key_name)
        return bool(key and key.strip())

    def set_api_key(self, key_name: str, value: str) -> None:
        """Set an API key in system_config"""
        conn = self._get_conn()
        conn.execute("""
            INSERT INTO system_config (key, value, updated_at)
            VALUES (?, ?, datetime('now'))
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = datetime('now')
        """, (key_name.upper(), value))
        conn.commit()
        conn.close()
        logger.info(f"Set API key: {key_name}")

    def list_api_keys(self) -> List[Dict]:
        """List all configured API keys (masked)"""
        conn = self._get_conn()
        rows = conn.execute("SELECT key, value, updated_at FROM system_config ORDER BY key").fetchall()
        conn.close()

        def mask(v):
            if len(v) <= 8:
                return '*' * len(v)
            return v[:4] + '*' * (len(v) - 8) + v[-4:]

        return [{'key': r['key'], 'value_masked': mask(r['value']), 'updated_at': r['updated_at']} for r in rows]

    # =========================================================
    #  GRIMOIRE ENTRY METHODS (Notes/Knowledge)
    # =========================================================

    def add_entry(self, title: str, content: str, entry_type: str = 'note', **kwargs) -> str:
        """Add a grimoire entry"""
        import uuid
        entry_id = f"ge_{uuid.uuid4().hex[:8]}"

        tags = kwargs.get('tags', [])
        if isinstance(tags, list):
            tags = json.dumps(tags)

        syncs = kwargs.get('synchronicities', [])
        if isinstance(syncs, list):
            syncs = json.dumps(syncs)

        conn = self._get_conn()
        conn.execute("""
            INSERT INTO grimoire_entries
            (id, title, content, entry_type, parent_id, linked_hardware, linked_service,
             linked_device_id, tags, synchronicities, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            entry_id, title, content, entry_type,
            kwargs.get('parent_id'), kwargs.get('linked_hardware'),
            kwargs.get('linked_service'), kwargs.get('linked_device_id'),
            tags, syncs, kwargs.get('created_by')
        ))
        conn.commit()
        conn.close()

        logger.info(f"Added grimoire entry: {entry_id} - {title}")
        return entry_id

    def search_entries(self, query: str, tags: List[str] = None, entry_type: str = None) -> List[Dict]:
        """Search grimoire entries"""
        conn = self._get_conn()

        sql = "SELECT * FROM grimoire_entries WHERE 1=1"
        params = []

        if query:
            sql += " AND (title LIKE ? OR content LIKE ?)"
            params.extend([f'%{query}%', f'%{query}%'])

        if entry_type:
            sql += " AND entry_type = ?"
            params.append(entry_type)

        if tags:
            for tag in tags:
                sql += " AND tags LIKE ?"
                params.append(f'%"{tag}"%')

        sql += " ORDER BY updated_at DESC LIMIT 50"

        rows = conn.execute(sql, params).fetchall()
        conn.close()

        return [dict(r) for r in rows]

    def link_entries(self, entry_id: str, linked_ids: List[str]) -> bool:
        """Add synchronicities between entries"""
        conn = self._get_conn()
        row = conn.execute(
            "SELECT synchronicities FROM grimoire_entries WHERE id = ?", (entry_id,)
        ).fetchone()

        if not row:
            conn.close()
            return False

        existing = json.loads(row['synchronicities'] or '[]')
        updated = list(set(existing + linked_ids))

        conn.execute("""
            UPDATE grimoire_entries
            SET synchronicities = ?, updated_at = datetime('now')
            WHERE id = ?
        """, (json.dumps(updated), entry_id))
        conn.commit()
        conn.close()
        return True


# =========================================================
#  MODULE-LEVEL SINGLETON
# =========================================================

_grimoire_instance: Optional[Grimoire] = None

def get_grimoire(db_path: str = None) -> Grimoire:
    """Get or create the Grimoire singleton"""
    global _grimoire_instance
    if _grimoire_instance is None:
        _grimoire_instance = Grimoire(db_path)
    return _grimoire_instance
