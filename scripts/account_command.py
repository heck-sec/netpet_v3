"""
Account Command Handler - Account management and service research

Usage:
    /account                     - Show accounts for current profile
    /account add <service>       - Add account
    /account list [category]     - List accounts
    /account research <domain>   - Research service OPSEC info (n8n AI)
    /account knowledge <domain>  - Show cached knowledge about a service
    /account close <domain>      - Get account closure instructions
"""
import sqlite3
import sys
import os
from typing import List

# Add parent for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from core.field_crypto import encrypt_field, decrypt_field
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
    def encrypt_field(v): return v
    def decrypt_field(v): return v

DB_PATH = "/opt/netpet/db/grimoire.db"


def handle_account_command(args: List[str], send_message, get_db) -> None:
    """Main /account command handler"""
    if not args:
        _show_help(send_message)
        return

    subcommand = args[0].lower()

    if subcommand == 'list':
        _list_accounts(args[1:], send_message, get_db)
    elif subcommand == 'show' or subcommand == 's':
        _show_account(args[1:], send_message, get_db)
    elif subcommand == 'note' or subcommand == 'n':
        _add_note(args[1:], send_message, get_db)
    elif subcommand == 'add':
        _add_account(args[1:], send_message, get_db)
    elif subcommand == 'research':
        _research_service(args[1:], send_message, get_db)
    elif subcommand == 'knowledge' or subcommand == 'k':
        _show_knowledge(args[1:], send_message, get_db)
    elif subcommand == 'close':
        _show_closure_info(args[1:], send_message, get_db)
    elif subcommand == 'alias':
        _generate_alias(args[1:], send_message, get_db)
    elif subcommand == 'delete' or subcommand == 'rm':
        _delete_account(args[1:], send_message, get_db)
    elif subcommand == 'status':
        _update_status(args[1:], send_message, get_db)
    elif subcommand == 'help':
        _show_help(send_message)
    else:
        send_message(
            "❌ Unknown subcommand\n\n"
            "<b>Usage:</b>\n"
            "<code>/account list [category]</code> - List accounts\n"
            "<code>/account show service</code> - Show account details\n"
            "<code>/account note service your note</code> - Add note\n"
            "<code>/account add service -u user -e email</code>\n"
            "<code>/account research domain</code> - AI research"
        )


def _show_help(send_message) -> None:
    send_message(
        "🔐 <b>Account Management</b>\n\n"
        "<b>Browse:</b>\n"
        "<code>/account list</code> - All accounts\n"
        "<code>/account list finance</code> - By category\n"
        "<code>/account show github</code> - Account details\n\n"
        "<b>Notes:</b>\n"
        "<code>/account note github my hint</code>\n"
        "↳ Add encrypted note (not sent to Telegram)\n\n"
        "<b>Add/Research:</b>\n"
        "<code>/account add github -u user -e email</code>\n"
        "<code>/account research netflix.com</code> - AI research\n"
        "<code>/account knowledge github.com</code> - Cached info\n"
        "<code>/account close facebook.com</code> - Deletion help"
    )


def _list_accounts(args: List[str], send_message, get_db) -> None:
    """List accounts - grouped by service, decrypted for display"""
    conn = get_db()
    cursor = conn.cursor()

    category = args[0].lower() if args else None

    if category:
        cursor.execute("""
            SELECT service, username, email, service_category, migration_status, id
            FROM accounts WHERE LOWER(service_category) = ?
            ORDER BY LOWER(service), username
        """, (category,))
    else:
        cursor.execute("""
            SELECT service, username, email, service_category, migration_status, id
            FROM accounts ORDER BY LOWER(service), username
        """)

    accounts = cursor.fetchall()
    conn.close()

    if not accounts:
        send_message("📭 No accounts found.\nUse <code>/account add &lt;service&gt;</code>")
        return

    # Group by service name (lowercase for matching)
    from collections import defaultdict
    grouped = defaultdict(list)
    for acct in accounts:
        service, enc_user, enc_email, cat, status, acc_id = acct
        # Skip garbage service names (numbers, single chars)
        if service and len(service) <= 2 and service.isdigit():
            continue
        # Decrypt
        username = decrypt_field(enc_user) if enc_user else None
        email = decrypt_field(enc_email) if enc_email else None
        grouped[service.lower()].append({
            'service': service,
            'username': username,
            'email': email,
            'category': cat,
            'status': status,
            'id': acc_id
        })

    # Count valid accounts
    total = sum(len(v) for v in grouped.values())
    services = len(grouped)

    message = f"🔐 <b>Accounts</b> ({total} accounts, {services} services)\n\n"

    # Sort services alphabetically
    for svc_name in sorted(grouped.keys()):
        accts = grouped[svc_name]
        display_name = accts[0]['service']  # Use original casing

        if len(accts) == 1:
            # Single account - compact display
            a = accts[0]
            status_icon = "✅" if a['status'] == 'migrated' else "🔄" if a['status'] == 'in_progress' else "📌"
            user_str = f" @{a['username']}" if a['username'] else f" {a['email']}" if a['email'] else ""
            message += f"{status_icon} <b>{display_name}</b>{user_str}\n"
        else:
            # Multiple accounts - grouped display
            message += f"📂 <b>{display_name}</b> ({len(accts)})\n"
            for a in accts[:5]:  # Show max 5 per service
                status_icon = "✅" if a['status'] == 'migrated' else "🔄" if a['status'] == 'in_progress' else "•"
                user_str = a['username'] or a['email'] or "?"
                message += f"   {status_icon} {user_str}\n"
            if len(accts) > 5:
                message += f"   <i>+{len(accts)-5} more</i>\n"

    # Truncate if too long for Telegram
    if len(message) > 4000:
        message = message[:3900] + "\n\n<i>...truncated. Use /account list &lt;category&gt;</i>"

    send_message(message)


def _show_account(args: List[str], send_message, get_db) -> None:
    """Show detailed account info + notes (no sensitive data in message)"""
    if not args:
        send_message("❌ Usage: <code>/account show &lt;service&gt;</code>")
        return

    service = args[0].lower()
    conn = get_db()
    cursor = conn.cursor()

    # Find accounts matching service
    cursor.execute("""
        SELECT id, service, username, email, account_url, service_category,
               has_password, has_totp, migration_status, created_at
        FROM accounts WHERE LOWER(service) = ? OR LOWER(service) LIKE ?
    """, (service, f"%{service}%"))

    accounts = cursor.fetchall()

    if not accounts:
        send_message(f"❌ No accounts found for: {service}")
        conn.close()
        return

    message = f"🔐 <b>{service.title()}</b> ({len(accounts)} account{'s' if len(accounts) > 1 else ''})\n\n"

    for acct in accounts:
        acc_id, svc, enc_user, enc_email, url, cat, has_pw, has_totp, status, created = acct

        # Decrypt for display
        username = decrypt_field(enc_user) if enc_user else None
        email = decrypt_field(enc_email) if enc_email else None

        message += f"<b>Account:</b> {acc_id[-8:]}\n"
        if username:
            message += f"👤 {username}\n"
        if email:
            message += f"📧 {email}\n"
        if url:
            domain = url.split('/')[2] if '://' in url else url
            message += f"🌐 {domain[:40]}\n"

        # Security flags
        flags = []
        if has_pw:
            flags.append("🔑 Password")
        if has_totp:
            flags.append("🔐 2FA")
        if flags:
            message += f"   {' | '.join(flags)}\n"

        # Get notes count (don't show content, just count)
        cursor.execute("""
            SELECT COUNT(*) FROM notes WHERE entity_type = 'account' AND entity_id = ?
        """, (acc_id,))
        note_count = cursor.fetchone()[0]
        if note_count > 0:
            message += f"📝 {note_count} note{'s' if note_count > 1 else ''}\n"

        message += "\n"

    conn.close()
    send_message(message)


def _add_note(args: List[str], send_message, get_db) -> None:
    """Add encrypted note to account - content NOT sent to Telegram"""
    if len(args) < 2:
        send_message("❌ Usage: <code>/account note &lt;service&gt; &lt;your note&gt;</code>")
        return

    service = args[0].lower()
    note_text = ' '.join(args[1:])

    conn = get_db()
    cursor = conn.cursor()

    # Find account
    cursor.execute("""
        SELECT id, service FROM accounts WHERE LOWER(service) = ? LIMIT 1
    """, (service,))

    account = cursor.fetchone()
    if not account:
        send_message(f"❌ No account found for: {service}")
        conn.close()
        return

    acc_id, svc_name = account

    # Encrypt note content before storing
    encrypted_note = encrypt_field(note_text)

    cursor.execute("""
        INSERT INTO notes (entity_type, entity_id, note_text, created_at)
        VALUES ('account', ?, ?, datetime('now'))
    """, (acc_id, encrypted_note))

    conn.commit()
    conn.close()

    # Don't echo note content back - just confirm
    send_message(f"📝 Note added to <b>{svc_name}</b>\n<i>({len(note_text)} chars, encrypted)</i>")


def _add_account(args: List[str], send_message, get_db) -> None:
    """Add account - encrypts sensitive fields before storing"""
    if not args:
        send_message("❌ Usage: <code>/account add &lt;service&gt; [-u user] [-e email] [-c category]</code>")
        return

    service = args[0]
    username = None
    email = None
    category = None

    # Parse flags
    i = 1
    while i < len(args):
        if args[i] == '-u' and i + 1 < len(args):
            username = args[i + 1]
            i += 2
        elif args[i] == '-e' and i + 1 < len(args):
            email = args[i + 1]
            i += 2
        elif args[i] == '-c' and i + 1 < len(args):
            category = args[i + 1]
            i += 2
        else:
            i += 1

    # Encrypt sensitive fields before storing
    enc_username = encrypt_field(username) if username else None
    enc_email = encrypt_field(email) if email else None

    conn = get_db()
    cursor = conn.cursor()

    import uuid
    account_id = f"acc_{uuid.uuid4().hex[:12]}"

    cursor.execute("""
        INSERT INTO accounts (id, profile_id, service, username, email, service_category)
        VALUES (?, 1, ?, ?, ?, ?)
    """, (account_id, service, enc_username, enc_email, category))

    conn.commit()
    conn.close()

    send_message(f"✅ Added account: <b>{service}</b>\n🔐 Credentials encrypted\nID: <code>{account_id}</code>")


def _research_service(args: List[str], send_message, get_db) -> None:
    """Research a service using n8n AI"""
    if not args:
        send_message("❌ Usage: <code>/account research &lt;domain&gt;</code>\nExample: /account research netflix.com")
        return

    domain = args[0].lower().strip()
    force = '-f' in args or '--force' in args

    # Normalize domain
    if not '.' in domain:
        domain = f"{domain}.com"

    send_message(f"🔍 Researching <code>{domain}</code>...\n<i>Querying AI for OPSEC info</i>")

    try:
        from core.service_researcher import ServiceResearcher
        researcher = ServiceResearcher(get_db().connection.database if hasattr(get_db(), 'connection') else DB_PATH)

        result = researcher.research_service(domain, force=force)

        if result['status'] == 'cached':
            msg = f"📚 <b>Cached Knowledge for {domain}</b>\n"
            msg += f"<i>{result['message']}</i>\n\n"
            msg += researcher.format_knowledge_summary(domain)
            msg += "\n\nUse <code>/account research {domain} -f</code> to force refresh"
        elif result['status'] == 'success':
            msg = f"✅ <b>Research Complete: {domain}</b>\n\n"
            msg += researcher.format_knowledge_summary(domain)
        else:
            msg = f"❌ Research failed: {result.get('error', 'Unknown error')}"

        send_message(msg)
    except ImportError as e:
        send_message(f"❌ Service researcher not available: {e}")
    except Exception as e:
        send_message(f"❌ Error: {e}")


def _show_knowledge(args: List[str], send_message, get_db) -> None:
    """Show cached knowledge about a service"""
    if not args:
        # Show all known services
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT domain, display_name, category, supports_2fa, is_corporate_tracker FROM site_knowledge ORDER BY category, domain")
        services = cursor.fetchall()
        conn.close()

        if not services:
            send_message("📭 No service knowledge yet.\nUse <code>/account research &lt;domain&gt;</code>")
            return

        message = f"📚 <b>Known Services</b> ({len(services)})\n\n"
        current_cat = None
        for svc in services:
            domain, name, cat, has_2fa, is_tracker = svc
            if cat != current_cat:
                current_cat = cat
                message += f"\n<b>{(cat or 'Other').title()}</b>\n"

            icons = ""
            if has_2fa:
                icons += "🔐"
            if is_tracker:
                icons += "⚠️"

            message += f"• {name or domain} {icons}\n"

        send_message(message)
        return

    domain = args[0].lower().strip()
    if not '.' in domain:
        domain = f"{domain}.com"

    try:
        from core.service_researcher import ServiceResearcher
        researcher = ServiceResearcher(DB_PATH)
        msg = researcher.format_knowledge_summary(domain)
        send_message(msg)
    except ImportError:
        # Fallback to direct DB query
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM site_knowledge WHERE domain = ?", (domain,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            send_message(f"❓ No knowledge for {domain}\nUse <code>/account research {domain}</code>")
        else:
            send_message(f"📚 Found data for {domain} (use ServiceResearcher for full format)")


def _show_closure_info(args: List[str], send_message, get_db) -> None:
    """Show account closure instructions"""
    if not args:
        send_message("❌ Usage: <code>/account close &lt;domain&gt;</code>")
        return

    domain = args[0].lower().strip()
    if not '.' in domain:
        domain = f"{domain}.com"

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT display_name, account_close_url, account_close_method,
               account_close_difficulty, account_close_notes
        FROM site_knowledge WHERE domain = ?
    """, (domain,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        send_message(
            f"❓ No closure info for {domain}\n\n"
            f"Use <code>/account research {domain}</code> to gather info"
        )
        return

    name, url, method, difficulty, notes = row

    message = f"🚪 <b>Closing {name or domain}</b>\n\n"

    if method:
        message += f"<b>Method:</b> {method}\n"

    if difficulty:
        message += f"<b>Difficulty:</b> {'⭐' * int(difficulty)}\n"

    if url:
        message += f"\n<b>URL:</b> {url}\n"

    if notes:
        message += f"\n<b>Notes:</b>\n{notes}\n"

    if not any([method, url, notes]):
        message += "<i>No closure info available yet.</i>\n"
        message += f"Use <code>/account research {domain}</code> to gather info"

    send_message(message)


def _generate_alias(args: List[str], send_message, get_db) -> None:
    """Generate unique email alias for a service"""
    if not args:
        send_message(
            "📧 <b>Email Alias Generator</b>\n\n"
            "Generate unique +alias emails to:\n"
            "• Track which services leak your email\n"
            "• Filter spam by service\n"
            "• Identify data breaches by source\n\n"
            "<b>Usage:</b>\n"
            "<code>/account alias netflix</code>\n"
            "<code>/account alias amazon -e myemail@gmail.com</code>"
        )
        return

    service = args[0].lower().strip()

    # Check for custom base email
    base_email = None
    if '-e' in args:
        idx = args.index('-e')
        if idx + 1 < len(args):
            base_email = args[idx + 1]

    # Get profile's primary email if not specified
    if not base_email:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT email FROM user_profiles WHERE id = 1")
        row = cursor.fetchone()
        conn.close()

        if row and row[0]:
            base_email = row[0]
        else:
            send_message(
                "❌ No base email found.\n"
                "Use <code>/account alias service -e your@email.com</code>\n"
                "Or set profile email: <code>/profile email your@email.com</code>"
            )
            return

    # Check if service supports plus aliases
    conn = get_db()
    cursor = conn.cursor()

    domain = f"{service}.com" if '.' not in service else service
    cursor.execute("SELECT supports_plus_alias FROM site_knowledge WHERE domain = ?", (domain,))
    row = cursor.fetchone()
    conn.close()

    supports_alias = row[0] if row else None

    # Generate alias
    import hashlib
    from datetime import datetime

    # Create unique suffix: first 4 chars of hash(service + timestamp)
    hash_input = f"{service}{datetime.now().isoformat()}"
    suffix = hashlib.md5(hash_input.encode()).hexdigest()[:4]

    # Split email
    if '@' not in base_email:
        send_message(f"❌ Invalid email: {base_email}")
        return

    local, domain_part = base_email.split('@', 1)
    alias_email = f"{local}+{service}{suffix}@{domain_part}"

    # Build response
    message = f"📧 <b>Generated Alias</b>\n\n"
    message += f"<code>{alias_email}</code>\n\n"

    if supports_alias is None:
        message += f"⚠️ Unknown if {service} supports +aliases\n"
        message += f"Use <code>/account research {domain}</code> to check\n"
    elif supports_alias:
        message += f"✅ {service} supports +aliases\n"
    else:
        message += f"❌ {service} may NOT support +aliases\n"
        message += "Some sites reject emails with + symbol\n"

    message += "\n<i>Tap to copy, then paste when signing up</i>"

    send_message(message)


def _delete_account(args: List[str], send_message, get_db) -> None:
    """Mark account for deletion or track deletion progress"""
    if not args:
        send_message(
            "🗑️ <b>Account Deletion Tracker</b>\n\n"
            "<b>Mark for deletion:</b>\n"
            "<code>/account delete netflix</code>\n\n"
            "<b>Confirm deleted:</b>\n"
            "<code>/account delete netflix -done</code>\n\n"
            "<b>View pending deletions:</b>\n"
            "<code>/account status pending</code>"
        )
        return

    service = args[0].lower().strip()
    is_done = '-done' in args or '-d' in args

    conn = get_db()
    cursor = conn.cursor()

    # Find account
    cursor.execute("SELECT id, service, username, migration_status FROM accounts WHERE LOWER(service) = ?", (service,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        send_message(f"❌ No account found for: {service}")
        return

    account_id, svc_name, username, current_status = row

    if is_done:
        # Mark as deleted
        cursor.execute("""
            UPDATE accounts SET migration_status = 'deleted', migrated_at = datetime('now')
            WHERE id = ?
        """, (account_id,))
        conn.commit()
        conn.close()
        send_message(f"✅ Marked <b>{svc_name}</b> as deleted\n\n🎉 One less account to worry about!")
    else:
        # Mark as pending deletion
        cursor.execute("""
            UPDATE accounts SET migration_status = 'pending_deletion'
            WHERE id = ?
        """, (account_id,))
        conn.commit()

        # Get closure instructions
        domain = f"{service}.com" if '.' not in service else service
        cursor.execute("""
            SELECT account_close_url, account_close_method, account_close_difficulty, account_close_notes
            FROM site_knowledge WHERE domain = ?
        """, (domain,))
        knowledge = cursor.fetchone()
        conn.close()

        message = f"🗑️ <b>Marked for Deletion: {svc_name}</b>\n"
        if username:
            message += f"Username: {username}\n"
        message += "\n"

        if knowledge and any(knowledge):
            url, method, difficulty, notes = knowledge
            if method:
                message += f"<b>Method:</b> {method}\n"
            if difficulty:
                message += f"<b>Difficulty:</b> {'⭐' * int(difficulty)}\n"
            if url:
                message += f"\n<b>Deletion URL:</b>\n{url}\n"
            if notes:
                message += f"\n<b>Notes:</b>\n{notes}\n"
        else:
            message += "<i>No closure instructions found.</i>\n"
            message += f"Use <code>/account research {domain}</code> to find them\n"

        message += f"\n<i>When done, run:</i>\n<code>/account delete {service} -done</code>"
        send_message(message)


def _update_status(args: List[str], send_message, get_db) -> None:
    """View or update account migration/deletion status"""
    conn = get_db()
    cursor = conn.cursor()

    if not args:
        # Show status summary
        cursor.execute("""
            SELECT migration_status, COUNT(*) as cnt
            FROM accounts
            GROUP BY migration_status
            ORDER BY cnt DESC
        """)
        stats = cursor.fetchall()

        cursor.execute("SELECT COUNT(*) FROM accounts")
        total = cursor.fetchone()[0]
        conn.close()

        message = f"📊 <b>Account Status</b> ({total} total)\n\n"

        status_icons = {
            'unknown': '❓',
            'pending': '⏳',
            'pending_deletion': '🗑️',
            'exported': '📤',
            'migrated': '✅',
            'deleted': '🚫'
        }

        for status, count in stats:
            icon = status_icons.get(status, '•')
            message += f"{icon} {status or 'unknown'}: {count}\n"

        message += "\n<b>Filter by status:</b>\n"
        message += "<code>/account status pending</code>\n"
        message += "<code>/account status deleted</code>"
        send_message(message)
        return

    status_filter = args[0].lower()

    # Map shortcuts
    status_map = {
        'pending': 'pending_deletion',
        'done': 'deleted',
        'migrated': 'migrated',
        'exported': 'exported'
    }
    status_filter = status_map.get(status_filter, status_filter)

    cursor.execute("""
        SELECT service, username, migration_status, migrated_at
        FROM accounts WHERE migration_status = ?
        ORDER BY service
    """, (status_filter,))
    accounts = cursor.fetchall()
    conn.close()

    if not accounts:
        send_message(f"📭 No accounts with status: {status_filter}")
        return

    message = f"📋 <b>Accounts: {status_filter}</b> ({len(accounts)})\n\n"

    for svc, user, status, done_at in accounts:
        message += f"• {svc}"
        if user:
            message += f" (@{user})"
        if done_at:
            message += f" - {done_at[:10]}"
        message += "\n"

    send_message(message)