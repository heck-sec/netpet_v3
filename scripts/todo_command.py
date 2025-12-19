#!/usr/bin/env python3
"""
NetPet TODO Command Handler
Extracted from telegram_bot.py for modularity

Usage:
    /todo - Show help
    /todo add <text> - Create task
    /todo list - Show all tasks
    /todo mark <id> - Mark complete
    /todo rm <id> - Delete task
"""
import os
import sys
from typing import List, Callable

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_todo_command(args: List[str], send_message: Callable, get_db: Callable) -> None:
    """Handle /todo command - Task management"""
    try:
        sys.path.insert(0, '/opt/netpet/core')
        from core.journal import Journal
    except ImportError:
        send_message("❌ TODO module not available")
        return

    journal = Journal(DB_PATH)

    if not args:
        send_message(
            "✅ <b>TODO Commands</b>\n\n"
            "/todo add &lt;text&gt; - Create task\n"
            "/todo list - Show all tasks\n"
            "/todo mark &lt;id&gt; - Mark complete\n"
            "/todo rm &lt;id&gt; - Delete task\n\n"
            "<i>Examples:</i>\n"
            "• <code>/todo add Fix vendor lookup</code>\n"
            "• <code>/todo mark 42</code>\n"
            "• <code>/todo rm 43</code>"
        )
        return

    subcommand = args[0].lower()

    if subcommand == 'add':
        if len(args) < 2:
            send_message("❌ Usage: /todo add &lt;text&gt;")
            return

        content = " ".join(args[1:])
        entry_id = journal.add_entry(content, entry_type='task')
        send_message(f"✅ Task added (ID: {entry_id})")

    elif subcommand == 'list':
        conn = journal.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, content, status, created_at
            FROM journal_entries
            WHERE entry_type = 'task'
            ORDER BY
                CASE status
                    WHEN 'pending' THEN 1
                    WHEN 'complete' THEN 2
                    WHEN 'cancelled' THEN 3
                END,
                created_at DESC
        """)

        tasks = cursor.fetchall()
        conn.close()

        if not tasks:
            send_message("No tasks found")
            return

        # Group by status
        pending = [t for t in tasks if t['status'] == 'pending']
        complete = [t for t in tasks if t['status'] == 'complete']

        message = "✅ <b>TODO List</b>\n\n"

        if pending:
            message += "<b>📋 Pending:</b>\n"
            for task in pending:
                message += f"  [{task['id']}] {task['content']}\n"
            message += "\n"

        if complete:
            message += "<b>✔️ Complete:</b>\n"
            for task in complete[:5]:  # Show last 5 completed
                message += f"  [{task['id']}] {task['content']}\n"
            if len(complete) > 5:
                message += f"  <i>... and {len(complete) - 5} more</i>\n"

        send_message(message)

    elif subcommand == 'mark':
        if len(args) < 2:
            send_message("❌ Usage: /todo mark &lt;id&gt;")
            return

        try:
            task_id = int(args[1])
        except ValueError:
            send_message("❌ Invalid task ID")
            return

        conn = journal.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE journal_entries
            SET status = 'complete'
            WHERE id = ? AND entry_type = 'task'
        """, (task_id,))

        if cursor.rowcount > 0:
            conn.commit()
            send_message(f"✅ Task {task_id} marked complete")
        else:
            send_message(f"❌ Task {task_id} not found")

        conn.close()

    elif subcommand == 'rm':
        if len(args) < 2:
            send_message("❌ Usage: /todo rm &lt;id&gt;")
            return

        try:
            task_id = int(args[1])
        except ValueError:
            send_message("❌ Invalid task ID")
            return

        conn = journal.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            DELETE FROM journal_entries
            WHERE id = ? AND entry_type = 'task'
        """, (task_id,))

        if cursor.rowcount > 0:
            conn.commit()
            send_message(f"✅ Task {task_id} deleted")
        else:
            send_message(f"❌ Task {task_id} not found")

        conn.close()

    else:
        send_message(f"❌ Unknown subcommand: {subcommand}")

