#!/usr/bin/env python3
"""
/category command - Manage learned device categories

Commands:
  /category              - List all categories
  /category <name>       - Show category details and patterns
  /category add <name>   - Create new user category
  /category rm <name>    - Remove user category (not builtins)
"""

import sqlite3
import logging
from typing import List, Callable

logger = logging.getLogger(__name__)

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_category_command(args: List[str], send_msg: Callable, get_db: Callable = None):
    """Handle /category command"""
    
    if not args:
        _list_categories(send_msg)
        return
    
    cmd = args[0].lower()
    
    if cmd == 'add' and len(args) > 1:
        _add_category(args[1], send_msg)
    elif cmd == 'rm' and len(args) > 1:
        _remove_category(args[1], send_msg)
    else:
        # Show category details
        _show_category(cmd, send_msg)


def _list_categories(send_msg: Callable):
    """List all categories with sample counts"""
    try:
        from core.category_learner import get_all_categories

        conn = sqlite3.connect(DB_PATH)
        cats = get_all_categories(conn, include_inactive=True)  # Show all including inactive
        conn.close()
        
        if not cats:
            send_msg("📂 <b>No categories yet</b>\n\nClassify devices to create patterns.")
            return
        
        msg = "📂 <b>Device Categories</b>\n\n"
        
        # Separate builtin and user categories
        builtins = [c for c in cats if c['is_builtin']]
        user_cats = [c for c in cats if not c['is_builtin']]
        
        if builtins:
            msg += "<b>Builtin:</b>\n"
            for cat in builtins:
                dn = cat['display_name']
                sc = cat['sample_count']
                msg += f"  {dn} ({sc} samples)\n"
        
        if user_cats:
            msg += "\n<b>Learned:</b>\n"
            for cat in user_cats:
                dn = cat['display_name']
                sc = cat['sample_count']
                ms = cat['min_samples']
                active = "✓" if sc >= ms else f"{sc}/{ms}"
                msg += f"  {dn} [{active}]\n"
        
        msg += "\n<code>/category &lt;name&gt;</code> for details"
        send_msg(msg)
        
    except Exception as e:
        logger.error(f"Error listing categories: {e}")
        send_msg(f"❌ Error: {e}")


def _show_category(name: str, send_msg: Callable):
    """Show category details and patterns"""
    try:
        from core.category_learner import get_category_by_name, get_category_patterns
        
        conn = sqlite3.connect(DB_PATH)
        cat = get_category_by_name(conn, name)
        
        if not cat:
            send_msg(f"❌ Category '{name}' not found")
            conn.close()
            return
        
        patterns = get_category_patterns(conn, cat['id'])
        conn.close()
        
        msg = f"{cat['display_name']}\n\n"
        msg += f"<b>Samples:</b> {cat['sample_count']}\n"
        msg += f"<b>Type:</b> {'Builtin' if cat['is_builtin'] else 'User-created'}\n"
        
        if patterns:
            msg += f"\n<b>Patterns ({len(patterns)}):</b>\n"
            for p in patterns[:10]:
                ptype = p['pattern_type']
                pval = p['pattern_value']
                conf = p['confidence']
                hits = p['hit_count']
                msg += f"  • {ptype}: <code>{pval}</code> ({conf:.0%}, {hits} hits)\n"
            
            if len(patterns) > 10:
                msg += f"  ... and {len(patterns) - 10} more\n"
        else:
            msg += "\n<i>No patterns yet - classify devices to learn</i>"
        
        msg += f"\n\n<code>/devices {name}</code> - Find matches\n"
        msg += f"<code>/target {name} find</code> - Hunt mode"
        
        send_msg(msg)
        
    except Exception as e:
        logger.error(f"Error showing category: {e}")
        send_msg(f"❌ Error: {e}")


def _add_category(name: str, send_msg: Callable):
    """Create a new user category"""
    try:
        from core.category_learner import create_user_category
        
        conn = sqlite3.connect(DB_PATH)
        result = create_user_category(conn, name)
        conn.close()
        
        if result:
            send_msg(f"✅ Created category: <b>{name}</b>\n\nClassify 3+ devices to activate pattern detection.")
        else:
            send_msg(f"❌ Category '{name}' already exists")
            
    except Exception as e:
        logger.error(f"Error creating category: {e}")
        send_msg(f"❌ Error: {e}")


def _remove_category(name: str, send_msg: Callable):
    """Remove a user category (not builtins)"""
    try:
        from core.category_learner import delete_user_category
        
        conn = sqlite3.connect(DB_PATH)
        result = delete_user_category(conn, name)
        conn.close()
        
        if result == 'deleted':
            send_msg(f"🗑️ Removed category: <b>{name}</b>")
        elif result == 'builtin':
            send_msg(f"❌ Cannot remove builtin category: {name}")
        else:
            send_msg(f"❌ Category '{name}' not found")
            
    except Exception as e:
        logger.error(f"Error removing category: {e}")
        send_msg(f"❌ Error: {e}")

