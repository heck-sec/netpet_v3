"""
NetPet Document Ingestion Command - Feed documents to AI via n8n
/ingest <url> - Ingest webpage
/ingest file <path> - Ingest local file
/ingest <text> - Ingest raw text
/ingest list - Show ingested docs
"""
import os
import re
import json
import sqlite3
import hashlib
import requests
from datetime import datetime
from typing import List, Callable, Optional

# n8n webhook for document processing
N8N_WEBHOOK = os.environ.get('N8N_WEBHOOK_URL', 'http://100.72.32.3:5678/webhook/netpet_ingest')
DB_PATH = '/opt/netpet/db/grimoire.db'
INGEST_DIR = '/opt/netpet/data/ingest'  # Easy drop folder


def handle_ingest_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Main handler for /ingest command"""
    if not args:
        return _show_help(send_msg)

    subcommand = args[0].lower()

    if subcommand == 'list':
        return _list_documents(send_msg, get_db)
    elif subcommand == 'dir' or subcommand == 'folder':
        # Ingest all files in the ingest folder
        return _ingest_folder(send_msg, get_db)
    elif subcommand == 'file':
        if len(args) < 2:
            send_msg("❌ Usage: /ingest file <path>")
            return
        # Support short names from /data/ingest/
        path = args[1]
        if not path.startswith('/'):
            path = os.path.join(INGEST_DIR, path)
        return _ingest_file(send_msg, get_db, path)
    elif subcommand.startswith('http'):
        return _ingest_url(send_msg, get_db, args[0])
    elif subcommand == 'help':
        return _show_help(send_msg)
    else:
        # Check if it's a filename in ingest folder
        potential_file = os.path.join(INGEST_DIR, args[0])
        if os.path.exists(potential_file):
            return _ingest_file(send_msg, get_db, potential_file)
        # Treat as raw text
        return _ingest_text(send_msg, get_db, ' '.join(args))


def _show_help(send_msg: Callable):
    """Show help"""
    send_msg(
        "📄 <b>Document Ingestion</b>\n\n"
        "/ingest &lt;url&gt; - Ingest webpage\n"
        "/ingest &lt;filename&gt; - Ingest from /data/ingest/\n"
        "/ingest file &lt;path&gt; - Ingest local file\n"
        "/ingest dir - Ingest all files in folder\n"
        "/ingest &lt;text&gt; - Ingest raw text\n"
        "/ingest list - Show ingested docs\n\n"
        f"<b>Drop folder:</b> {INGEST_DIR}\n"
        "<i>Documents are sent to AI for analysis and context</i>"
    )


def _ingest_folder(send_msg: Callable, get_db: Callable):
    """Ingest all files from the ingest folder"""
    if not os.path.exists(INGEST_DIR):
        try:
            os.makedirs(INGEST_DIR, exist_ok=True)
            send_msg(f"📁 Created ingest folder: {INGEST_DIR}\n\nDrop files there and run /ingest dir")
            return
        except Exception as e:
            send_msg(f"❌ Cannot create ingest folder: {e}")
            return

    files = [f for f in os.listdir(INGEST_DIR) if os.path.isfile(os.path.join(INGEST_DIR, f))]

    if not files:
        send_msg(f"📁 Ingest folder is empty: {INGEST_DIR}\n\nDrop files there first")
        return

    send_msg(f"📥 <b>Ingesting {len(files)} files...</b>")

    success = 0
    for filename in files:
        filepath = os.path.join(INGEST_DIR, filename)
        try:
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()

            if len(content) > 100:  # Skip tiny files
                _save_and_send(send_msg, get_db, 'file', filepath, filename, content)
                success += 1
        except Exception as e:
            send_msg(f"⚠️ Skipped {filename}: {e}")

    send_msg(f"✅ Ingested {success}/{len(files)} files")


def _ensure_table(get_db: Callable):
    """Ensure documents table exists"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ingested_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_type TEXT NOT NULL,
            source TEXT NOT NULL,
            title TEXT,
            content_hash TEXT UNIQUE,
            content_preview TEXT,
            word_count INTEGER,
            ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            n8n_response TEXT,
            tags TEXT
        )
    """)
    conn.commit()
    conn.close()


def _ingest_url(send_msg: Callable, get_db: Callable, url: str):
    """Ingest content from URL"""
    send_msg(f"📥 <b>Fetching</b> {url[:50]}...")

    try:
        # Fetch content
        headers = {'User-Agent': 'NetPet/1.0'}
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()

        content = response.text

        # Extract title from HTML
        title_match = re.search(r'<title[^>]*>([^<]+)</title>', content, re.IGNORECASE)
        title = title_match.group(1).strip() if title_match else url[:50]

        # Strip HTML tags for preview
        text_content = re.sub(r'<[^>]+>', ' ', content)
        text_content = re.sub(r'\s+', ' ', text_content).strip()

        # Save and send to n8n
        return _save_and_send(send_msg, get_db, 'url', url, title, text_content)

    except requests.RequestException as e:
        send_msg(f"❌ Failed to fetch URL: {e}")
    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _ingest_file(send_msg: Callable, get_db: Callable, path: str):
    """Ingest content from local file"""
    send_msg(f"📥 <b>Reading</b> {path}...")

    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        title = os.path.basename(path)
        return _save_and_send(send_msg, get_db, 'file', path, title, content)

    except FileNotFoundError:
        send_msg(f"❌ File not found: {path}")
    except Exception as e:
        send_msg(f"❌ Error reading file: {e}")


def _ingest_text(send_msg: Callable, get_db: Callable, text: str):
    """Ingest raw text"""
    if len(text) < 10:
        send_msg("❌ Text too short. Provide more content.")
        return

    title = text[:30] + "..." if len(text) > 30 else text
    return _save_and_send(send_msg, get_db, 'text', 'manual', title, text)


def _save_and_send(send_msg: Callable, get_db: Callable, doc_type: str,
                   source: str, title: str, content: str):
    """Save to DB and send to n8n"""
    _ensure_table(get_db)

    # Create hash for dedup
    content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
    word_count = len(content.split())
    preview = content[:200] + "..." if len(content) > 200 else content

    # Check if already ingested
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM ingested_documents WHERE content_hash = ?", (content_hash,))
    existing = cursor.fetchone()

    if existing:
        conn.close()
        send_msg(f"⚠️ Document already ingested (ID: {existing[0]})")
        return

    # Send to n8n
    n8n_response = None
    try:
        payload = {
            'command': 'ingest',
            'doc_type': doc_type,
            'source': source,
            'title': title,
            'content': content[:50000],  # Limit content size
            'word_count': word_count
        }
        resp = requests.post(N8N_WEBHOOK, json=payload, timeout=30)
        n8n_response = resp.text[:500] if resp.ok else f"Error: {resp.status_code}"
    except Exception as e:
        n8n_response = f"n8n error: {e}"

    # Save to database
    cursor.execute("""
        INSERT INTO ingested_documents
        (doc_type, source, title, content_hash, content_preview, word_count, n8n_response)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (doc_type, source, title, content_hash, preview, word_count, n8n_response))

    doc_id = cursor.lastrowid
    conn.commit()
    conn.close()

    send_msg(
        f"✅ <b>Document Ingested</b>\n\n"
        f"ID: {doc_id}\n"
        f"Type: {doc_type}\n"
        f"Title: {title[:40]}\n"
        f"Words: {word_count:,}\n\n"
        f"<i>Sent to AI for processing</i>"
    )


def _list_documents(send_msg: Callable, get_db: Callable):
    """List ingested documents"""
    _ensure_table(get_db)

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, doc_type, title, word_count, ingested_at
        FROM ingested_documents
        ORDER BY ingested_at DESC
        LIMIT 15
    """)
    docs = cursor.fetchall()
    conn.close()

    if not docs:
        send_msg("📄 No documents ingested yet.\n\nUse /ingest <url> or /ingest <text>")
        return

    msg = f"📄 <b>Ingested Documents</b> ({len(docs)})\n\n"

    for doc in docs:
        doc_id, doc_type, title, word_count, ingested_at = doc
        emoji = "🌐" if doc_type == 'url' else "📁" if doc_type == 'file' else "📝"
        msg += f"{emoji} [{doc_id}] {title[:30]}\n"
        msg += f"    {word_count:,} words\n"

    send_msg(msg)
