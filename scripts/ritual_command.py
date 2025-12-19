#!/usr/bin/env python3
"""
NetPet Ritual Command Handler
Browse and display ceremonial rituals from the Grimoire

Usage:
    /ritual - List all rituals
    /ritual <slug> - Show ritual details
    /ritual <slug> -full - Show with visualizations
    /ritual categories - List categories
    /ritual search <query> - Search rituals
"""
import os
import sys
from typing import List, Callable

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_ritual_command(args: List[str], send_message: Callable, get_db: Callable) -> None:
    """Handle /ritual <subcommand> [args]"""
    try:
        sys.path.insert(0, '/opt/netpet/core')
        from core.rituals import RitualManager
    except ImportError as e:
        send_message(f"❌ Ritual module not available: {e}")
        return

    rm = RitualManager(DB_PATH)

    if not args:
        # List all rituals
        rituals = rm.list_rituals()
        if not rituals:
            send_message("📜 No rituals in the Grimoire yet.\n\n<i>Run seed_rituals.py to add LBRP, LBRH, etc.</i>")
            return
        send_message(rm.format_ritual_list(rituals))
        return

    subcommand = args[0].lower()

    if subcommand == 'categories':
        categories = rm.get_categories()
        if not categories:
            send_message("📂 No categories found")
            return
        
        text = "📂 <b>Ritual Categories</b>\n\n"
        for cat in categories:
            count = len(rm.list_rituals(category=cat))
            text += f"• {cat.title()} ({count})\n"
        text += "\n<i>Use /ritual list &lt;category&gt; to filter</i>"
        send_message(text)

    elif subcommand == 'traditions':
        traditions = rm.get_traditions()
        if not traditions:
            send_message("📜 No traditions found")
            return
        
        text = "📜 <b>Ritual Traditions</b>\n\n"
        for trad in traditions:
            count = len(rm.list_rituals(tradition=trad))
            name = trad.replace('_', ' ').title()
            text += f"• {name} ({count})\n"
        send_message(text)

    elif subcommand == 'list':
        # Filter by category or tradition
        category = None
        tradition = None
        
        if len(args) > 1:
            filter_val = args[1].lower()
            # Check if it's a category
            if filter_val in [c.lower() for c in rm.get_categories()]:
                category = filter_val
            # Check if it's a tradition
            elif filter_val in [t.lower() for t in rm.get_traditions()]:
                tradition = filter_val
        
        rituals = rm.list_rituals(category=category, tradition=tradition)
        if not rituals:
            send_message(f"📜 No rituals found for filter: {args[1] if len(args) > 1 else 'all'}")
            return
        send_message(rm.format_ritual_list(rituals))

    elif subcommand == 'search':
        if len(args) < 2:
            send_message("❌ Usage: /ritual search &lt;query&gt;")
            return
        
        query = " ".join(args[1:])
        rituals = rm.search_rituals(query)
        
        if not rituals:
            send_message(f"🔍 No rituals found for: {query}")
            return
        
        send_message(f"🔍 <b>Search: '{query}'</b>\n\n" + rm.format_ritual_list(rituals))

    else:
        # Treat as ritual slug - show details
        slug = subcommand
        full = '-full' in args or '-f' in args
        
        ritual = rm.get_ritual(slug)
        if not ritual:
            send_message(f"❌ Ritual not found: {slug}\n\n<i>Use /ritual to list available rituals</i>")
            return
        
        send_message(rm.format_ritual_detail(ritual, full=full))


# For testing from command line
if __name__ == "__main__":
    def mock_send(msg):
        # Strip HTML tags for CLI
        import re
        clean = re.sub(r'<[^>]+>', '', msg)
        print(clean)

    def mock_db():
        return None

    test_args = sys.argv[1:] if len(sys.argv) > 1 else []
    handle_ritual_command(test_args, mock_send, mock_db)

