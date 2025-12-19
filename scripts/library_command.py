#!/usr/bin/env python3
"""
/library command - View document knowledge library (READ ONLY)

⚠️ PDF PROCESSING HAPPENS ON MAC - NOT HERE!
This command only VIEWS chunks that were synced from Mac.

Run on Mac: python3 ~/Projects/_SYNC/netpet_v3/mac/pdf_processor.py
"""

import os
import sys
import sqlite3
import json
from typing import Callable

sys.path.insert(0, '/opt/netpet')

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')

HELP_TEXT = """📚 Library Commands

/library - Show stats
/library search <query> - Search chunks
/library files - List indexed files
/library random - Random wisdom

⚠️ PDFs processed on Mac, not here!
Run: python3 ~/Projects/_SYNC/netpet_v3/mac/pdf_processor.py"""


def handle_library(send_msg: Callable, args: str):
    """Handle /library command - READ ONLY viewer"""
    args = args.strip().lower() if args else ''
    parts = args.split()

    if not args or args == 'help':
        show_stats(send_msg)
        return

    if args == 'stats':
        show_stats(send_msg)
        return

    if args == 'files' or args == 'list':
        show_files(send_msg)
        return

    if args == 'random':
        show_random(send_msg)
        return

    if parts[0] == 'search' and len(parts) > 1:
        query = ' '.join(parts[1:])
        search_chunks(send_msg, query)
        return

    # Show help for anything else
    send_msg(HELP_TEXT)


def show_stats(send_msg: Callable):
    """Show library statistics"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        # Check if library_chunks table exists
        c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='library_chunks'")
        if not c.fetchone():
            conn.close()
            send_msg("📚 Library empty\n\n⚠️ Run on Mac to process PDFs:\npython3 ~/Projects/_SYNC/netpet_v3/mac/pdf_processor.py")
            return

        c.execute('SELECT COUNT(*) FROM library_chunks')
        total_chunks = c.fetchone()[0]

        c.execute('SELECT COUNT(DISTINCT file_hash) FROM library_chunks')
        total_files = c.fetchone()[0]

        conn.close()

        if total_chunks == 0:
            send_msg("📚 Library empty\n\n⚠️ Run on Mac:\npython3 ~/Projects/_SYNC/netpet_v3/mac/pdf_processor.py")
            return

        lines = ["📚 Library Stats\n"]
        lines.append(f"📄 {total_files} documents")
        lines.append(f"🧩 {total_chunks:,} chunks")
        lines.append(f"\n🔍 /library search <query>")
        lines.append(f"📜 /library files")
        lines.append(f"🎲 /library random")

        send_msg('\n'.join(lines))

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def show_files(send_msg: Callable):
    """List indexed files"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        c.execute('''SELECT file_hash, metadata FROM library_chunks
                     GROUP BY file_hash LIMIT 30''')
        rows = c.fetchall()
        conn.close()

        if not rows:
            send_msg("📚 No files indexed yet")
            return

        lines = ["📚 Indexed Files\n"]
        seen = set()
        for file_hash, metadata in rows:
            try:
                meta = json.loads(metadata) if metadata else {}
                filename = meta.get('filename', file_hash[:8])
                if filename not in seen:
                    seen.add(filename)
                    lines.append(f"📄 {filename}")
            except:
                pass

        send_msg('\n'.join(lines))

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def search_chunks(send_msg: Callable, query: str):
    """Search library chunks"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        # Simple LIKE search
        c.execute('''SELECT content, metadata FROM library_chunks
                     WHERE content LIKE ? LIMIT 5''', (f'%{query}%',))
        rows = c.fetchall()
        conn.close()

        if not rows:
            send_msg(f"🔍 No results for: {query}")
            return

        lines = [f"🔍 Results for '{query}'\n"]
        for content, metadata in rows:
            try:
                meta = json.loads(metadata) if metadata else {}
                filename = meta.get('filename', 'Unknown')
            except:
                filename = 'Unknown'

            # Show snippet
            snippet = content[:200].replace('\n', ' ')
            lines.append(f"📄 {filename}")
            lines.append(f"   {snippet}...\n")

        send_msg('\n'.join(lines))

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def show_random(send_msg: Callable):
    """Show random wisdom from library"""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        c.execute('''SELECT content, metadata FROM library_chunks
                     WHERE length(content) > 100
                     ORDER BY RANDOM() LIMIT 1''')
        row = c.fetchone()
        conn.close()

        if not row:
            send_msg("📚 Library empty")
            return

        content, metadata = row
        try:
            meta = json.loads(metadata) if metadata else {}
            filename = meta.get('filename', 'Unknown')
        except:
            filename = 'Unknown'

        # Clean up the content
        snippet = content[:500].strip()

        lines = ["🎲 Random Wisdom\n"]
        lines.append(f"📄 {filename}\n")
        lines.append(f"_{snippet}_")

        send_msg('\n'.join(lines))

    except Exception as e:
        send_msg(f"❌ Error: {e}")
