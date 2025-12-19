#!/usr/bin/env python3
"""
Updated handle_journal_command with project support
Replace the existing function in telegram_bot.py with this
"""

def handle_journal_command_NEW(args: List[str]):
    """Handle /journal <subcommand> [args]"""
    if not CORE_MODULES_AVAILABLE:
        send_telegram_message("❌ Journal features not available")
        return

    if not args:
        send_telegram_message(
            "📔 <b>Journal Commands</b>\n\n"
            "/journal add &lt;text&gt; - Add entry\n"
            "/journal add -p &lt;project&gt; &lt;text&gt; - Add to project\n"
            "/journal list [project] - List entries\n"
            "/journal summary - Daily summary\n"
            "/journal search &lt;query&gt; - Search entries\n\n"
            "<i>Project formats:</i>\n"
            "• <code>-p netpet</code>\n"
            "• <code>-p [netpet]</code>\n"
            "• <code>-p netpet,lumino</code>\n"
            "• <code>-p [netpet, lumino]</code>"
        )
        return

    subcommand = args[0].lower()
    journal = Journal(DB_PATH)

    if subcommand == 'add':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /journal add [-p project] &lt;text&gt;")
            return

        # Parse project flag
        projects = []
        content_start_idx = 1
        
        if len(args) >= 3 and args[1] == '-p':
            # Format: /journal add -p netpet text here
            project_str = args[2]
            projects = Journal.parse_projects(project_str)
            content_start_idx = 3
        
        if content_start_idx >= len(args):
            send_telegram_message("❌ No content provided after project flag")
            return
        
        content = " ".join(args[content_start_idx:])
        
        # Add entries (one per project, or one general entry)
        if projects:
            entry_ids = []
            for project in projects:
                entry_id = journal.add_entry(content, project=project)
                entry_ids.append(f"{project}:{entry_id}")
            
            projects_str = ", ".join(projects)
            ids_str = ", ".join(entry_ids)
            send_telegram_message(
                f"✅ Journal entry added to projects: {projects_str}\n"
                f"<i>IDs: {ids_str}</i>"
            )
        else:
            entry_id = journal.add_entry(content)
            send_telegram_message(f"✅ Journal entry added (ID: {entry_id})")

    elif subcommand == 'list':
        project = args[1].upper() if len(args) > 1 else None
        entries = journal.get_entries(project=project, limit=10)

        if not entries:
            send_telegram_message("No journal entries found")
            return

        message = f"📔 <b>Journal Entries</b>\n"
        if project:
            message += f"Project: {project}\n"
        message += "\n"

        for entry in entries:
            proj = entry.get('project', 'GENERAL') or 'GENERAL'
            content = entry.get('content', '')[:100]
            if len(entry.get('content', '')) > 100:
                content += "..."
            message += f"[{proj}] {content}\n"

        send_telegram_message(message)

    elif subcommand == 'summary':
        summary = journal.get_daily_summary()
        message = journal.format_daily_summary(summary)
        send_telegram_message(message)

    elif subcommand == 'search':
        if len(args) < 2:
            send_telegram_message("❌ Usage: /journal search &lt;query&gt;")
            return

        query = " ".join(args[1:])
        entries = journal.search_entries(query, limit=10)

        if not entries:
            send_telegram_message(f"No entries found for: {query}")
            return

        message = f"🔍 <b>Search Results for '{query}'</b>\n\n"
        for entry in entries:
            proj = entry.get('project', 'GENERAL') or 'GENERAL'
            content = entry.get('content', '')[:100]
            if len(entry.get('content', '')) > 100:
                content += "..."
            message += f"[{proj}] {content}\n"

        send_telegram_message(message)

    else:
        send_telegram_message(f"❌ Unknown journal subcommand: {subcommand}")

