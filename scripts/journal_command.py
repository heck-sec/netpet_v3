#!/usr/bin/env python3
"""
NetPet Journal Command Handler
Extracted from telegram_bot.py for modularity

Usage:
    /journal - Show help
    /journal add <text> - Add entry
    /journal add -p <project> -t <tags> <text>
    /journal list [project] [-t tag] [page]
    /journal view <id> - View full entry
    /journal delete <id> - Delete entry
    /journal summary - Daily summary
    /journal search <query> - Search entries
"""
import os
import sys
from typing import List, Callable
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = '/opt/netpet/db/grimoire.db'

# Import Aether engine for XP
try:
    from core.aether import NarrativeEngine
    AETHER_AVAILABLE = True
except ImportError:
    AETHER_AVAILABLE = False

# XP award helper
def _award_journal_xp(send_message: Callable) -> None:
    """Award XP for journaling and get companion response"""
    if not AETHER_AVAILABLE:
        return
    try:
        engine = NarrativeEngine()
        engine.apply_event(1, {'type': 'journal'})
        companion = engine.generate_companion_response(1, {'last_event': 'journal'})
        if companion:
            send_message(f"\n{companion}")
    except Exception as e:
        print(f"Aether XP award failed: {e}")

# Symbol parser for {{slug}} syntax
def parse_symbols(text: str) -> str:
    """Resolve {{slug}} to actual symbols"""
    try:
        from core.symbol_manager import SymbolManager
        sm = SymbolManager()
        return sm.parse(text)
    except:
        return text  # Fallback if symbol manager unavailable


def handle_journal_command(args: List[str], send_message: Callable, get_db: Callable) -> None:
    """
    Handle /journal <subcommand> [args]

    NEW: Also accepts /journal <text> directly (no subcommand needed)
    """
    try:
        sys.path.insert(0, '/opt/netpet/core')
        from core.journal import Journal
    except ImportError:
        send_message("❌ Journal module not available")
        return

    if not args:
        send_message(
            "📔 <b>Journal Commands</b>\n\n"
            "/journal &lt;text&gt; - Quick add entry\n"
            "/journal -p &lt;project&gt; -t &lt;tags&gt; &lt;text&gt;\n"
            "/journal list [project] [-t tag] [page]\n"
            "/journal view &lt;id&gt; - View full entry\n"
            "/journal delete &lt;id&gt; - Delete entry\n"
            "/journal summary - Daily summary\n"
            "/journal search &lt;query&gt; - Search entries\n\n"
            "<i>Flags:</i>\n"
            "• <code>-p netpet</code> - Project\n"
            "• <code>-t bug,fix</code> - Tags (comma-separated)\n\n"
            "<i>Examples:</i>\n"
            "• <code>/journal Fixed the scanner bug</code> - Quick add\n"
            "• <code>/journal -p netpet -t bug Fixed scanner</code>\n"
            "• <code>/journal list netpet -t bug</code>\n"
            "• <code>/journal view 42</code>"
        )
        return

    subcommand = args[0].lower()
    journal = Journal(DB_PATH)

    # Known subcommands
    known_subcommands = ['add', 'list', 'view', 'summary', 'search', 'delete', 'rm', 'remove']

    if subcommand == 'add':
        _handle_add(args, journal, send_message)
    elif subcommand == 'list':
        _handle_list(args, journal, send_message)
    elif subcommand == 'view':
        _handle_view(args, journal, send_message)
    elif subcommand == 'summary':
        summary = journal.get_daily_summary()
        message = journal.format_daily_summary(summary)
        send_message(message)
    elif subcommand == 'search':
        _handle_search(args, journal, send_message)
    elif subcommand in ['delete', 'rm', 'remove']:
        _handle_delete(args, journal, send_message)
    elif subcommand not in known_subcommands:
        # NOT a known subcommand - treat entire args as quick add
        # This allows /journal <text> without "add"
        _handle_quick_add(args, journal, send_message)


def _handle_quick_add(args: List[str], journal, send_message: Callable) -> None:
    """
    Handle /journal <text> - quick add without 'add' subcommand

    Supports flags: -p project, -t tags
    """
    projects = []
    tags = []
    content_parts = []
    i = 0

    while i < len(args):
        if args[i] == '-p' and i + 1 < len(args):
            project_str = args[i + 1]
            projects = journal.parse_projects(project_str)
            i += 2
        elif args[i] == '-t' and i + 1 < len(args):
            tag_str = args[i + 1]
            tags = [t.strip() for t in tag_str.split(',') if t.strip()]
            i += 2
        else:
            content_parts.append(args[i])
            i += 1

    if not content_parts:
        send_message("❌ No content provided")
        return

    content = " ".join(content_parts)

    if projects:
        entry_ids = []
        for project in projects:
            entry_id = journal.add_entry(content, project=project, tags=tags)
            entry_ids.append(f"{project}:{entry_id}")

        projects_str = ", ".join(projects)
        ids_str = ", ".join(entry_ids)
        tags_str = f" [{', '.join(tags)}]" if tags else ""
        send_message(
            f"✅ Added to {projects_str}{tags_str}\n"
            f"<i>ID: {ids_str}</i>"
        )
        _award_journal_xp(send_message)
    else:
        entry_id = journal.add_entry(content, tags=tags)
        tags_str = f" [{', '.join(tags)}]" if tags else ""
        send_message(f"✅ Added (ID: {entry_id}){tags_str}")
        _award_journal_xp(send_message)


def _handle_add(args: List[str], journal, send_message: Callable) -> None:
    """Handle /journal add - delegates to quick_add after removing 'add'"""
    if len(args) < 2:
        send_message("❌ Usage: /journal add [-p project] [-t tag1,tag2] &lt;text&gt;")
        return
    # Remove 'add' from args and delegate to quick_add
    _handle_quick_add(args[1:], journal, send_message)


def _handle_list(args: List[str], journal, send_message: Callable) -> None:
    """Handle /journal list"""
    project = None
    tags = None
    page = 1
    i = 1

    while i < len(args):
        if args[i] == '-t' and i + 1 < len(args):
            tag_str = args[i + 1]
            tags = [t.strip() for t in tag_str.split(',') if t.strip()]
            i += 2
        elif args[i].isdigit():
            page = int(args[i])
            i += 1
        else:
            project = args[i].upper()
            i += 1

    per_page = 10
    all_entries = journal.get_entries(project=project, tags=tags, limit=1000)
    total_entries = len(all_entries)
    total_pages = (total_entries + per_page - 1) // per_page if total_entries > 0 else 1

    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    entries = all_entries[start_idx:end_idx]

    if not entries:
        send_message("No journal entries found")
        return

    message = f"📔 <b>Journal Entries</b>"
    if project:
        message += f" - {project}"
    if tags:
        message += f" [Tags: {', '.join(tags)}]"
    message += f"\n<i>Page {page} of {total_pages}</i>\n\n"

    for entry in entries:
        entry_id = entry.get('id', '?')
        proj = entry.get('project', 'GENERAL') or 'GENERAL'
        raw_content = entry.get('content', '')
        content = parse_symbols(raw_content[:80])  # Parse symbols in preview
        if len(raw_content) > 80:
            content += "..."
        message += f"<b>#{entry_id}</b> [{proj}] {content}\n"

    send_message(message)


def _handle_view(args: List[str], journal, send_message: Callable) -> None:
    """Handle /journal view <id>"""
    if len(args) < 2:
        send_message("❌ Usage: /journal view &lt;id&gt;")
        return

    try:
        entry_id = int(args[1])
    except ValueError:
        send_message("❌ Invalid entry ID")
        return

    conn = journal.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM journal_entries WHERE id = ?", (entry_id,))
    entry = cursor.fetchone()
    conn.close()

    if not entry:
        send_message(f"❌ Entry #{entry_id} not found")
        return

    entry_dict = dict(entry)
    proj = entry_dict.get('project', 'GENERAL') or 'GENERAL'
    content = parse_symbols(entry_dict.get('content', ''))  # Parse {{slug}} symbols
    created_str = entry_dict.get('created_at', '')

    try:
        created_dt = datetime.fromisoformat(created_str)
        day_name = created_dt.strftime('%A')
        date_part = created_dt.strftime('%m/%d/%Y')
        time_part = created_dt.strftime('%I:%M%p').lower()
        formatted_date = f"{day_name} - {date_part} at {time_part}"
    except:
        formatted_date = created_str

    message = f"📔 <b>Journal Entry #{entry_id}</b>\n\n"
    message += f"<b>Project:</b> {proj}\n"
    message += f"<b>Date:</b> {formatted_date}\n\n"
    message += f"{content}"
    send_message(message)


def _handle_search(args: List[str], journal, send_message: Callable) -> None:
    """Handle /journal search <query>"""
    if len(args) < 2:
        send_message("❌ Usage: /journal search &lt;query&gt;")
        return

    query = " ".join(args[1:])
    entries = journal.search_entries(query, limit=10)

    if not entries:
        send_message(f"No entries found for: {query}")
        return

    message = f"🔍 <b>Search Results for '{query}'</b>\n\n"
    for entry in entries:
        proj = entry.get('project', 'GENERAL') or 'GENERAL'
        raw_content = entry.get('content', '')
        content = parse_symbols(raw_content[:100])  # Parse symbols
        if len(raw_content) > 100:
            content += "..."
        message += f"[{proj}] {content}\n"
    send_message(message)


def _handle_delete(args: List[str], journal, send_message: Callable) -> None:
    """Handle /journal delete <id>"""
    if len(args) < 2:
        send_message("❌ Usage: /journal delete &lt;id&gt;")
        return

    try:
        entry_id = int(args[1])
    except ValueError:
        send_message("❌ Invalid entry ID")
        return

    conn = journal.get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM journal_entries WHERE id = ?", (entry_id,))
    entry = cursor.fetchone()

    if not entry:
        conn.close()
        send_message(f"❌ Entry #{entry_id} not found")
        return

    cursor.execute("DELETE FROM journal_entries WHERE id = ?", (entry_id,))
    conn.commit()
    conn.close()

    entry_dict = dict(entry)
    proj = entry_dict.get('project', 'GENERAL') or 'GENERAL'
    content = entry_dict.get('content', '')[:50]
    if len(entry_dict.get('content', '')) > 50:
        content += "..."

    send_message(
        f"🗑️ <b>Deleted Entry #{entry_id}</b>\n\n"
        f"<b>Project:</b> {proj}\n"
        f"<b>Content:</b> {content}"
    )

