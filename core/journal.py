#!/usr/bin/env python3
"""
NetPet Journal System
Track daily work progress and project updates
With lunar context auto-stamping and profile linking
"""

import sqlite3
import json
import math
from typing import Dict, List, Optional
from datetime import datetime, timedelta


# =====================================================
#  LUNAR UTILS (inline to avoid import issues)
# =====================================================

PLANET_SYMBOLS = {
    "Sun": "☉", "Moon": "☾", "Mars": "♂", "Mercury": "☿",
    "Jupiter": "♃", "Venus": "♀", "Saturn": "♄",
}

ZODIAC_SYMBOLS = {
    "Aries": "♈", "Taurus": "♉", "Gemini": "♊", "Cancer": "♋",
    "Leo": "♌", "Virgo": "♍", "Libra": "♎", "Scorpio": "♏",
    "Sagittarius": "♐", "Capricorn": "♑", "Aquarius": "♒", "Pisces": "♓",
}


def get_moon_phase(date: Optional[datetime] = None) -> Dict:
    """Calculate current moon phase"""
    if date is None:
        date = datetime.now()

    year, month, day = date.year, date.month, date.day
    a = math.floor((14 - month) / 12)
    y = year + 4800 - a
    m = month + 12 * a - 3
    jd = (day + math.floor((153 * m + 2) / 5) + 365 * y +
          math.floor(y / 4) - math.floor(y / 100) + math.floor(y / 400) - 32045)

    phase = ((jd - 2451550.1) / 29.530588853) % 1
    illumination = (1 - math.cos(phase * 2 * math.pi)) / 2

    phases = [
        (0.0625, "New Moon", "🌑"), (0.1875, "Waxing Crescent", "🌒"),
        (0.3125, "First Quarter", "🌓"), (0.4375, "Waxing Gibbous", "🌔"),
        (0.5625, "Full Moon", "🌕"), (0.6875, "Waning Gibbous", "🌖"),
        (0.8125, "Last Quarter", "🌗"), (0.9375, "Waning Crescent", "🌘"),
    ]

    name, emoji = "New Moon", "🌑"
    for threshold, n, e in phases:
        if phase < threshold:
            name, emoji = n, e
            break

    return {'name': name, 'emoji': emoji, 'percentage': round(illumination * 100), 'phase': phase}


def get_planetary_hour(date: Optional[datetime] = None) -> Dict:
    """Get current planetary hour using Chaldean order"""
    if date is None:
        date = datetime.utcnow()

    hour = date.hour
    day_of_week = (date.weekday() + 1) % 7  # Sunday = 0

    chaldean = ["Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon"]
    day_rulers = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]

    day_start = chaldean.index(day_rulers[day_of_week])
    planet = chaldean[(day_start + hour) % 7]

    return {'planet': planet, 'symbol': PLANET_SYMBOLS[planet]}


def get_zodiac_sign(date: Optional[datetime] = None) -> Dict:
    """Get current zodiac sign (sun sign)"""
    if date is None:
        date = datetime.now()

    month, day = date.month, date.day
    signs = [
        ((3, 21), (4, 19), "Aries"), ((4, 20), (5, 20), "Taurus"),
        ((5, 21), (6, 20), "Gemini"), ((6, 21), (7, 22), "Cancer"),
        ((7, 23), (8, 22), "Leo"), ((8, 23), (9, 22), "Virgo"),
        ((9, 23), (10, 22), "Libra"), ((10, 23), (11, 21), "Scorpio"),
        ((11, 22), (12, 21), "Sagittarius"), ((12, 22), (1, 19), "Capricorn"),
        ((1, 20), (2, 18), "Aquarius"), ((2, 19), (3, 20), "Pisces"),
    ]

    for (sm, sd), (em, ed), sign in signs:
        if sm <= em:  # Normal range
            if (month == sm and day >= sd) or (month == em and day <= ed):
                return {'sign': sign, 'symbol': ZODIAC_SYMBOLS[sign]}
        else:  # Wraps around year (Capricorn)
            if (month == sm and day >= sd) or (month == em and day <= ed):
                return {'sign': sign, 'symbol': ZODIAC_SYMBOLS[sign]}

    return {'sign': 'Pisces', 'symbol': ZODIAC_SYMBOLS['Pisces']}


def get_lunar_context(date: Optional[datetime] = None) -> Dict:
    """Get complete lunar and astrological context"""
    if date is None:
        date = datetime.now()

    return {
        'timestamp': date.isoformat(),
        'moon_phase': get_moon_phase(date),
        'planetary_hour': get_planetary_hour(date),
        'zodiac': get_zodiac_sign(date)
    }


# =====================================================
#  JOURNAL CLASS
# =====================================================

class Journal:
    """Manages daily journal entries and project logs"""

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path

    @staticmethod
    def parse_projects(project_str: str) -> List[str]:
        """
        Parse project string into list of projects

        Supports formats:
        - "netpet" → ["NETPET"]
        - "[netpet]" → ["NETPET"]
        - "netpet,lumino" → ["NETPET", "LUMINO"]
        - "[netpet, lumino]" → ["NETPET", "LUMINO"]

        Args:
            project_str: Project string to parse

        Returns:
            List of uppercase project names
        """
        if not project_str:
            return []

        # Remove brackets if present
        project_str = project_str.strip()
        if project_str.startswith('[') and project_str.endswith(']'):
            project_str = project_str[1:-1]

        # Split by comma and clean up
        projects = [p.strip().upper() for p in project_str.split(',') if p.strip()]
        return projects
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_default_profile_id(self) -> Optional[int]:
        """Get the default profile ID (phenomenaut)"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM user_profiles LIMIT 1")
        row = cursor.fetchone()
        conn.close()
        return row['id'] if row else None

    def add_entry(self, content: str, project: Optional[str] = None,
                    tags: Optional[List[str]] = None, entry_type: str = "note",
                    device: str = "potato", profile_id: Optional[int] = None,
                    auto_lunar: bool = True) -> int:
        """
        Add a journal entry with lunar context auto-stamping

        Args:
            content: Entry content
            project: Optional project name (stored as UPPERCASE)
            tags: Optional list of tags
            entry_type: Type of entry (note, task, achievement, issue)
            device: Device identifier
            profile_id: User profile ID (default: first profile)
            auto_lunar: Auto-stamp lunar context (default: True)

        Returns:
            Entry ID
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        # Normalize project to UPPERCASE
        if project:
            project = project.upper()

        # Get default profile if not specified
        if profile_id is None:
            profile_id = self.get_default_profile_id()

        # Auto-stamp lunar context
        lunar_context = None
        if auto_lunar:
            lunar_context = json.dumps(get_lunar_context())

        cursor.execute("""
            INSERT INTO journal_entries (
                content, project, tags, entry_type, device, created_at,
                profile_id, lunar_context
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            content,
            project,
            json.dumps(tags or []),
            entry_type,
            device,
            datetime.now().isoformat(),
            profile_id,
            lunar_context
        ))

        entry_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return entry_id
    
    def get_entries(self, date: Optional[datetime] = None,
                    project: Optional[str] = None,
                    tags: Optional[List[str]] = None,
                    limit: int = 50) -> List[Dict]:
        """
        Get journal entries

        Args:
            date: Filter by date (default: today)
            project: Filter by project
            tags: Filter by tags (entries must have at least one matching tag)
            limit: Maximum entries to return

        Returns:
            List of entries
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        query = "SELECT * FROM journal_entries WHERE 1=1"
        params = []

        if date:
            start = date.replace(hour=0, minute=0, second=0, microsecond=0)
            end = start + timedelta(days=1)
            query += " AND created_at >= ? AND created_at < ?"
            params.extend([start.isoformat(), end.isoformat()])
        
        if project:
            query += " AND project = ?"
            params.append(project)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        cursor.execute(query, params)
        entries = [dict(row) for row in cursor.fetchall()]
        conn.close()

        # Parse JSON fields and filter by tags if needed
        for entry in entries:
            entry['tags'] = json.loads(entry['tags']) if entry['tags'] else []

        # Filter by tags (if any match)
        if tags:
            tags_lower = [t.lower() for t in tags]
            entries = [e for e in entries if any(t.lower() in tags_lower for t in e['tags'])]

        return entries
    
    def get_daily_summary(self, date: Optional[datetime] = None) -> Dict:
        """
        Get summary of entries for a day
        
        Args:
            date: Date to summarize (default: today)
        
        Returns:
            Summary dictionary
        """
        if date is None:
            date = datetime.now()
        
        entries = self.get_entries(date=date, limit=1000)
        
        # Group by type
        by_type = {}
        by_project = {}
        
        for entry in entries:
            entry_type = entry['entry_type']
            project = entry['project'] or 'general'
            
            if entry_type not in by_type:
                by_type[entry_type] = []
            by_type[entry_type].append(entry)
            
            if project not in by_project:
                by_project[project] = []
            by_project[project].append(entry)
        
        return {
            'date': date.date().isoformat(),
            'total_entries': len(entries),
            'by_type': {k: len(v) for k, v in by_type.items()},
            'by_project': {k: len(v) for k, v in by_project.items()},
            'entries': entries
        }
    
    def get_project_progress(self, project: str, days: int = 7) -> Dict:
        """
        Get progress for a project over time
        
        Args:
            project: Project name
            days: Number of days to look back
        
        Returns:
            Progress summary
        """
        start_date = datetime.now() - timedelta(days=days)
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM journal_entries
            WHERE project = ? AND created_at >= ?
            ORDER BY created_at DESC
        """, (project, start_date.isoformat()))
        
        entries = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        # Parse JSON fields
        for entry in entries:
            entry['tags'] = json.loads(entry['tags']) if entry['tags'] else []
        
        # Count by type
        by_type = {}
        for entry in entries:
            entry_type = entry['entry_type']
            by_type[entry_type] = by_type.get(entry_type, 0) + 1
        
        return {
            'project': project,
            'days': days,
            'total_entries': len(entries),
            'by_type': by_type,
            'recent_entries': entries[:10]
        }
    
    def search_entries(self, query: str, limit: int = 50) -> List[Dict]:
        """
        Search journal entries
        
        Args:
            query: Search query
            limit: Maximum results
        
        Returns:
            Matching entries
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM journal_entries
            WHERE content LIKE ? OR project LIKE ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (f'%{query}%', f'%{query}%', limit))
        
        entries = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        # Parse JSON fields
        for entry in entries:
            entry['tags'] = json.loads(entry['tags']) if entry['tags'] else []
        
        return entries
    
    def format_daily_summary(self, summary: Dict) -> str:
        """
        Format daily summary for display
        
        Args:
            summary: Summary dictionary
        
        Returns:
            Formatted string
        """
        text = f"📔 <b>Daily Journal Summary</b>\n"
        text += f"📅 {summary['date']}\n\n"
        
        text += f"📊 <b>Total Entries:</b> {summary['total_entries']}\n\n"
        
        if summary['by_type']:
            text += "<b>By Type:</b>\n"
            for entry_type, count in summary['by_type'].items():
                emoji = {
                    'note': '📝',
                    'task': '✅',
                    'achievement': '🏆',
                    'issue': '⚠️'
                }.get(entry_type, '•')
                text += f"{emoji} {entry_type.title()}: {count}\n"
            text += "\n"
        
        if summary['by_project']:
            text += "<b>By Project:</b>\n"
            for project, count in summary['by_project'].items():
                text += f"• {project}: {count} entries\n"
            text += "\n"
        
        # Show recent entries
        if summary['entries']:
            text += "<b>Recent Entries:</b>\n"
            for entry in summary['entries'][:5]:
                content = entry['content'][:100]
                if len(entry['content']) > 100:
                    content += "..."
                text += f"• {content}\n"
        
        return text


# =====================================================
#  CLI INTERFACE
# =====================================================
if __name__ == "__main__":
    import sys
    import argparse
    
    parser = argparse.ArgumentParser(description='NetPet Journal')
    parser.add_argument('action', choices=['add', 'list', 'summary', 'search'], help='Action')
    parser.add_argument('--content', help='Entry content')
    parser.add_argument('--project', help='Project name')
    parser.add_argument('--type', default='note', help='Entry type')
    parser.add_argument('--query', help='Search query')
    parser.add_argument('--db', default='/opt/netpet/db/grimoire.db', help='Database path')
    
    args = parser.parse_args()
    
    journal = Journal(args.db)
    
    if args.action == 'add':
        if not args.content:
            print("Error: --content required")
            sys.exit(1)
        entry_id = journal.add_entry(args.content, args.project, entry_type=args.type)
        print(f"Added entry {entry_id}")
    
    elif args.action == 'list':
        entries = journal.get_entries(project=args.project)
        for entry in entries:
            print(f"[{entry['created_at']}] {entry['content']}")
    
    elif args.action == 'summary':
        summary = journal.get_daily_summary()
        print(journal.format_daily_summary(summary))
    
    elif args.action == 'search':
        if not args.query:
            print("Error: --query required")
            sys.exit(1)
        entries = journal.search_entries(args.query)
        for entry in entries:
            print(f"[{entry['created_at']}] {entry['content']}")
