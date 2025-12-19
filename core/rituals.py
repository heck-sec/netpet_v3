#!/usr/bin/env python3
"""
NetPet Rituals System
Manage ceremonial rituals, recipes, and procedural knowledge
"""

import sqlite3
import json
import uuid
from typing import Dict, List, Optional
from datetime import datetime


class RitualManager:
    """Manages rituals and their steps"""

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path

    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _generate_id(self, prefix: str = "rit") -> str:
        """Generate a unique ID like rit_abc12345"""
        return f"{prefix}_{uuid.uuid4().hex[:8]}"

    # =========================================================
    #  RITUAL CRUD
    # =========================================================

    def add_ritual(
        self,
        slug: str,
        name: str,
        category: str,
        tradition: Optional[str] = None,
        symbol: Optional[str] = None,
        pronunciation: Optional[str] = None,
        aliases: Optional[List[str]] = None,
        element: Optional[str] = None,
        planet: Optional[str] = None,
        purpose: Optional[str] = None,
        duration_minutes: Optional[int] = None,
        difficulty: int = 1,
        tags: Optional[List[str]] = None,
        notes: Optional[str] = None,
        profile_id: Optional[int] = None,
        is_system: bool = False,
    ) -> str:
        """
        Add a new ritual

        Returns:
            Ritual ID
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        ritual_id = self._generate_id("rit")

        cursor.execute("""
            INSERT INTO rituals (
                id, slug, symbol, name, pronunciation, aliases,
                category, tradition, element, planet, purpose,
                duration_minutes, difficulty, tags, notes,
                profile_id, is_system, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ritual_id, slug, symbol, name, pronunciation,
            json.dumps(aliases or []),
            category, tradition, element, planet, purpose,
            duration_minutes, difficulty,
            json.dumps(tags or []),
            notes, profile_id, is_system,
            datetime.now().isoformat(),
            datetime.now().isoformat()
        ))

        conn.commit()
        conn.close()
        return ritual_id

    def get_ritual(self, slug_or_id: str) -> Optional[Dict]:
        """Get a ritual by slug or ID with all its steps"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Try by slug first, then by ID
        cursor.execute(
            "SELECT * FROM rituals WHERE slug = ? OR id = ?",
            (slug_or_id, slug_or_id)
        )
        row = cursor.fetchone()

        if not row:
            conn.close()
            return None

        ritual = dict(row)
        ritual['aliases'] = json.loads(ritual['aliases']) if ritual['aliases'] else []
        ritual['tags'] = json.loads(ritual['tags']) if ritual['tags'] else []

        # Get steps
        cursor.execute("""
            SELECT * FROM ritual_steps
            WHERE ritual_id = ?
            ORDER BY step_order
        """, (ritual['id'],))

        ritual['steps'] = [dict(r) for r in cursor.fetchall()]
        conn.close()

        return ritual

    def list_rituals(
        self,
        category: Optional[str] = None,
        tradition: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict]:
        """List rituals with optional filtering"""
        conn = self.get_connection()
        cursor = conn.cursor()

        query = "SELECT * FROM rituals WHERE 1=1"
        params = []

        if category:
            query += " AND category = ?"
            params.append(category)

        if tradition:
            query += " AND tradition = ?"
            params.append(tradition)

        query += " ORDER BY name LIMIT ?"
        params.append(limit)

        cursor.execute(query, params)
        rituals = []

        for row in cursor.fetchall():
            r = dict(row)
            r['aliases'] = json.loads(r['aliases']) if r['aliases'] else []
            r['tags'] = json.loads(r['tags']) if r['tags'] else []
            rituals.append(r)

        conn.close()
        return rituals

    def add_step(
        self,
        ritual_id: str,
        step_order: int,
        action: str,
        direction: Optional[str] = None,
        vibration: Optional[str] = None,
        symbol_slug: Optional[str] = None,
        gesture: Optional[str] = None,
        visualization: Optional[str] = None,
        duration_seconds: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> int:
        """Add a step to a ritual"""
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO ritual_steps (
                ritual_id, step_order, direction, action, vibration,
                symbol_slug, gesture, visualization, duration_seconds, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            ritual_id, step_order, direction, action, vibration,
            symbol_slug, gesture, visualization, duration_seconds, notes
        ))

        step_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return step_id

    def search_rituals(self, query: str, limit: int = 20) -> List[Dict]:
        """Search rituals by name, purpose, or aliases"""
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM rituals
            WHERE name LIKE ? OR purpose LIKE ? OR aliases LIKE ? OR slug LIKE ?
            ORDER BY name LIMIT ?
        """, (f'%{query}%', f'%{query}%', f'%{query}%', f'%{query}%', limit))

        rituals = []
        for row in cursor.fetchall():
            r = dict(row)
            r['aliases'] = json.loads(r['aliases']) if r['aliases'] else []
            r['tags'] = json.loads(r['tags']) if r['tags'] else []
            rituals.append(r)

        conn.close()
        return rituals

    def get_categories(self) -> List[str]:
        """Get all ritual categories"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT category FROM rituals ORDER BY category")
        categories = [r[0] for r in cursor.fetchall()]
        conn.close()
        return categories

    def get_traditions(self) -> List[str]:
        """Get all ritual traditions"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT tradition FROM rituals WHERE tradition IS NOT NULL ORDER BY tradition")
        traditions = [r[0] for r in cursor.fetchall()]
        conn.close()
        return traditions

    # =========================================================
    #  DISPLAY FORMATTING
    # =========================================================

    def format_ritual_list(self, rituals: List[Dict]) -> str:
        """Format ritual list for Telegram display"""
        if not rituals:
            return "📜 No rituals found."

        text = "📜 <b>Rituals</b>\n\n"
        for r in rituals:
            symbol = r['symbol'] or '◇'
            difficulty = '⭐' * r['difficulty']
            duration = f" ({r['duration_minutes']}min)" if r['duration_minutes'] else ""
            text += f"{symbol} <b>{r['name']}</b>{duration}\n"
            text += f"   <code>/{r['slug']}</code> • {r['category']} {difficulty}\n"
            if r['purpose']:
                text += f"   <i>{r['purpose'][:60]}...</i>\n" if len(r['purpose']) > 60 else f"   <i>{r['purpose']}</i>\n"
            text += "\n"

        return text

    def format_ritual_detail(self, ritual: Dict, full: bool = False) -> str:
        """Format single ritual for Telegram display"""
        symbol = ritual['symbol'] or '◇'
        text = f"{symbol} <b>{ritual['name']}</b>\n"

        if ritual['aliases']:
            text += f"   <i>aka: {', '.join(ritual['aliases'])}</i>\n"

        text += f"\n📂 {ritual['category'].title()}"
        if ritual['tradition']:
            text += f" • {ritual['tradition'].replace('_', ' ').title()}"
        text += "\n"

        if ritual['element']:
            text += f"🜂 Element: {ritual['element'].title()}\n"
        if ritual['planet']:
            text += f"☉ Planet: {ritual['planet'].title()}\n"
        if ritual['duration_minutes']:
            text += f"⏱ Duration: ~{ritual['duration_minutes']} minutes\n"
        text += f"⭐ Difficulty: {'⭐' * ritual['difficulty']}\n"

        if ritual['purpose']:
            text += f"\n<b>Purpose:</b>\n{ritual['purpose']}\n"

        # Steps
        if ritual.get('steps'):
            text += f"\n<b>Steps ({len(ritual['steps'])}):</b>\n"
            for step in ritual['steps']:
                sym = f"[{step['symbol_slug']}] " if step['symbol_slug'] else ""
                dir_text = f"({step['direction']}) " if step['direction'] else ""
                text += f"{step['step_order']}. {dir_text}{sym}{step['action']}\n"

                if full:
                    if step['vibration']:
                        text += f"   🗣 Vibrate: <b>{step['vibration']}</b>\n"
                    if step['gesture']:
                        text += f"   🤚 Gesture: {step['gesture']}\n"
                    if step['visualization']:
                        text += f"   👁 Visualize: {step['visualization']}\n"

        if ritual['notes']:
            text += f"\n<b>Notes:</b>\n{ritual['notes']}\n"

        return text


# =====================================================
#  CLI INTERFACE
# =====================================================
if __name__ == "__main__":
    import sys

    rm = RitualManager()

    if len(sys.argv) < 2:
        print("Usage: python rituals.py [list|get <slug>|categories]")
        sys.exit(1)

    action = sys.argv[1]

    if action == "list":
        rituals = rm.list_rituals()
        print(rm.format_ritual_list(rituals))

    elif action == "get" and len(sys.argv) > 2:
        ritual = rm.get_ritual(sys.argv[2])
        if ritual:
            print(rm.format_ritual_detail(ritual, full=True))
        else:
            print(f"Ritual not found: {sys.argv[2]}")

    elif action == "categories":
        cats = rm.get_categories()
        print("Categories:", ", ".join(cats) if cats else "None")

    else:
        print("Unknown action")

