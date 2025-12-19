#!/usr/bin/env python3
"""
NetPet Symbol Manager
Handles symbol lookups, {{slug}} resolution, and symbol pools by level.

Usage:
    from core.symbol_manager import SymbolManager
    sm = SymbolManager()
    
    # Get symbol by slug
    symbol = sm.get('sun')  # Returns '☉'
    
    # Parse text with {{slug}} syntax
    text = sm.parse("Today felt like {{fire}} energy with {{moon}} vibes")
    # Returns: "Today felt like 🜂 energy with ☽ vibes"
    
    # Get random symbols for NetPet speech
    symbols = sm.get_speech_symbols(level=1, count=3)
"""

import sqlite3
import random
import re
import os
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')

@dataclass
class Symbol:
    """A single symbol entry"""
    id: int
    symbol: str
    unicode: str
    name: str
    slug: str
    category: str
    type: str
    element: str
    planet: str
    meaning: str
    definition: str
    game_use: str
    netpet_speech_level: int
    related_symbols: str


class SymbolManager:
    """Manages symbol lookups and {{slug}} resolution"""
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._cache: Dict[str, Symbol] = {}
        
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get(self, slug: str) -> Optional[str]:
        """Get symbol character by slug"""
        if slug in self._cache:
            return self._cache[slug].symbol
        
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT symbol FROM symbols WHERE slug = ?", (slug.lower(),))
        row = cursor.fetchone()
        conn.close()
        
        return row['symbol'] if row else None
    
    def get_full(self, slug: str) -> Optional[Symbol]:
        """Get full symbol data by slug"""
        if slug in self._cache:
            return self._cache[slug]
            
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM symbols WHERE slug = ?", (slug.lower(),))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            symbol = Symbol(**dict(row))
            self._cache[slug] = symbol
            return symbol
        return None
    
    def parse(self, text: str) -> str:
        """Replace {{slug}} or {{slug:field}} with actual symbols"""
        def replacer(match):
            inner = match.group(1)
            if ':' in inner:
                slug, field = inner.split(':', 1)
                sym = self.get_full(slug)
                if sym:
                    return getattr(sym, field, match.group(0))
            else:
                result = self.get(inner)
                if result:
                    return result
            return match.group(0)  # Return original if not found
        
        return re.sub(r'\{\{(\w+(?::\w+)?)\}\}', replacer, text)
    
    def get_by_level(self, max_level: int) -> List[str]:
        """Get all symbols available at or below a speech level"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT symbol FROM symbols WHERE netpet_speech_level <= ? ORDER BY netpet_speech_level",
            (max_level,)
        )
        symbols = [row['symbol'] for row in cursor.fetchall()]
        conn.close()
        return symbols
    
    def get_by_category(self, category: str) -> List[str]:
        """Get all symbols in a category"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT symbol FROM symbols WHERE category = ?", (category.lower(),))
        symbols = [row['symbol'] for row in cursor.fetchall()]
        conn.close()
        return symbols
    
    def get_speech_symbols(self, level: int, count: int = 3, 
                           element: str = None, category: str = None) -> List[str]:
        """Get random symbols appropriate for NetPet speech at given level"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        query = "SELECT symbol FROM symbols WHERE netpet_speech_level <= ?"
        params = [level]
        
        if element:
            query += " AND element = ?"
            params.append(element)
        if category:
            query += " AND category = ?"
            params.append(category)
        
        cursor.execute(query, params)
        all_symbols = [row['symbol'] for row in cursor.fetchall()]
        conn.close()
        
        if len(all_symbols) <= count:
            return all_symbols
        return random.sample(all_symbols, count)
    
    def get_related(self, slug: str, relationship_type: str = None) -> List[Tuple[str, str]]:
        """Get related symbols by relationship type"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if relationship_type:
            cursor.execute("""
                SELECT s.symbol, sr.relationship_type 
                FROM symbol_relationships sr
                JOIN symbols s ON s.slug = sr.target_slug
                WHERE sr.source_slug = ? AND sr.relationship_type = ?
            """, (slug.lower(), relationship_type))
        else:
            cursor.execute("""
                SELECT s.symbol, sr.relationship_type 
                FROM symbol_relationships sr
                JOIN symbols s ON s.slug = sr.target_slug
                WHERE sr.source_slug = ?
            """, (slug.lower(),))
        
        results = [(row['symbol'], row['relationship_type']) for row in cursor.fetchall()]
        conn.close()
        return results

    def import_from_tsv(self, symbols_tsv: str, relationships_tsv: str = None):
        """Import symbols from TSV files (for initial database population)"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Import symbols
        with open(symbols_tsv, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            headers = lines[0].strip().split('\t')

            for line in lines[1:]:
                values = line.strip().split('\t')
                if len(values) < len(headers):
                    values.extend([''] * (len(headers) - len(values)))

                row_dict = dict(zip(headers, values))
                cursor.execute("""
                    INSERT OR REPLACE INTO symbols
                    (id, symbol, unicode, name, slug, category, type, element, planet,
                     meaning, definition, game_use, netpet_speech_level, related_symbols)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    int(row_dict.get('id', 0)),
                    row_dict.get('symbol', ''),
                    row_dict.get('unicode', ''),
                    row_dict.get('name', ''),
                    row_dict.get('slug', ''),
                    row_dict.get('category', ''),
                    row_dict.get('type', ''),
                    row_dict.get('element', ''),
                    row_dict.get('planet', ''),
                    row_dict.get('meaning', ''),
                    row_dict.get('definition', ''),
                    row_dict.get('game_use', ''),
                    int(row_dict.get('netpet_speech_level', 1)) if row_dict.get('netpet_speech_level') else 1,
                    row_dict.get('related_symbols', '')
                ))

        # Import relationships if provided
        if relationships_tsv:
            with open(relationships_tsv, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                headers = lines[0].strip().split('\t')

                for line in lines[1:]:
                    values = line.strip().split('\t')
                    if len(values) < 2:
                        continue
                    if len(values) < len(headers):
                        values.extend([''] * (len(headers) - len(values)))

                    row_dict = dict(zip(headers, values))
                    cursor.execute("""
                        INSERT OR IGNORE INTO symbol_relationships
                        (source_slug, target_slug, relationship_type, weight, description)
                        VALUES (?, ?, ?, ?, ?)
                    """, (
                        row_dict.get('source_slug', ''),
                        row_dict.get('target_slug', ''),
                        row_dict.get('relationship_type', 'correspondence'),
                        int(row_dict.get('weight', 3)) if row_dict.get('weight') else 3,
                        row_dict.get('description', '')
                    ))

        conn.commit()
        conn.close()
        print(f"✓ Imported symbols from {symbols_tsv}")

    def count(self) -> int:
        """Count total symbols in database"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as c FROM symbols")
        count = cursor.fetchone()['c']
        conn.close()
        return count


# Hardcoded fallback symbols for when database isn't available
FALLBACK_SYMBOLS = {
    # Level 1 - Basic
    'sun': '☉', 'moon': '☽', 'star': '★', 'fire': '🜂', 'water': '🜄',
    'air': '🜁', 'earth': '🜃', 'check': '✓', 'x': '✗', 'warning': '⚠︎',
    'up': '↑', 'down': '↓', 'left': '←', 'right': '→', 'heart': '♡',
    'triangle-up': '△', 'triangle-down': '▽', 'circle': '○', 'square': '□',
    # Level 2 - Planets + Tools
    'mercury': '☿', 'venus': '♀', 'mars': '♂', 'jupiter': '♃', 'saturn': '♄',
    'pentagram': '⛤', 'ankh': '☥', 'eye': '𓁹', 'key': '⚿', 'lightning': '⚡︎',
    # Level 3 - Zodiac + Egyptian
    'aries': '♈', 'taurus': '♉', 'gemini': '♊', 'cancer': '♋', 'leo': '♌',
    'virgo': '♍', 'libra': '♎', 'scorpio': '♏', 'snake': '𓆙', 'scarab': '𓆣',
    # Level 4+ - Advanced
    'infinity': '∞', 'yinyang': '☯︎', 'om': 'ॐ', 'quintessence': '🜀',
    'skull': '☠︎', 'caduceus': '☤', 'psi': '𝚿', 'alpha': 'α', 'omega': 'Ω',
}

