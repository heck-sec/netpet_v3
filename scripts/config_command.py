"""
Config Command Handler - System API keys and configuration

Usage:
    /config                         - View all configured keys
    /config set <key> <value>       - Set an API key or config value
    /config get <key>               - Get a specific value
    /config rm <key>                - Remove a key
    /config test <key>              - Test if an API key works

Supported Keys:
    SHODAN_API_KEY       - Shodan.io API key for device/IP lookup
    VIRUSTOTAL_API_KEY   - VirusTotal for malware/hash scanning
    CENSYS_API_ID        - Censys API ID
    CENSYS_API_SECRET    - Censys API Secret
    HUNTER_API_KEY       - Hunter.io for email OSINT
    HIBP_API_KEY         - Have I Been Pwned API
    OPENAI_API_KEY       - OpenAI for AI features
    ANTHROPIC_API_KEY    - Anthropic Claude API

Note: For user preferences use /prefs, for display settings use /settings
"""
import sqlite3
import os
import sys
from typing import List, Callable, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = "/opt/netpet/db/grimoire.db"

# Known API keys and their descriptions
KNOWN_KEYS = {
    'SHODAN_API_KEY': 'Shodan.io - Device/IP reconnaissance',
    'VIRUSTOTAL_API_KEY': 'VirusTotal - Malware/hash scanning',
    'CENSYS_API_ID': 'Censys - Internet device search (ID)',
    'CENSYS_API_SECRET': 'Censys - Internet device search (Secret)',
    'HUNTER_API_KEY': 'Hunter.io - Email OSINT',
    'HIBP_API_KEY': 'Have I Been Pwned - Breach checking',
    'OPENAI_API_KEY': 'OpenAI - AI features',
    'ANTHROPIC_API_KEY': 'Anthropic Claude - AI features',
}


def handle_config_command(args: List[str], send_message: Callable, get_db: Callable) -> None:
    """Handle /config command"""

    if not args:
        _show_config(send_message)
        return

    subcommand = args[0].lower()
    sub_args = args[1:]

    if subcommand == 'set':
        _set_config(sub_args, send_message)
    elif subcommand == 'get':
        _get_config(sub_args, send_message)
    elif subcommand in ['rm', 'remove', 'delete']:
        _remove_config(sub_args, send_message)
    elif subcommand == 'test':
        _test_config(sub_args, send_message)
    elif subcommand == 'keys':
        _show_available_keys(send_message)
    else:
        send_message(f"❌ Unknown subcommand: {subcommand}\n\nUse: /config set|get|rm|test|keys")


def _show_config(send_message: Callable) -> None:
    """Show all configured API keys (masked)"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Check if config table exists
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='system_config'")
    if not cur.fetchone():
        _create_config_table(conn)

    cur.execute("SELECT key, value FROM system_config ORDER BY key")
    rows = cur.fetchall()
    conn.close()

    message = "⚙️ <b>System Configuration</b>\n\n"

    if not rows:
        message += "<i>No API keys configured yet.</i>\n\n"
        message += "Use <code>/config set KEY value</code>\n"
        message += "Use <code>/config keys</code> to see available keys"
    else:
        for key, value in rows:
            # Mask API keys for security
            masked = _mask_value(value)
            desc = KNOWN_KEYS.get(key, 'Custom')
            message += f"🔑 <b>{key}</b>\n"
            message += f"   {masked}\n"
            message += f"   <i>{desc}</i>\n\n"

    send_message(message)


def _mask_value(value: str) -> str:
    """Mask API key for display"""
    if len(value) <= 8:
        return '*' * len(value)
    return value[:4] + '*' * (len(value) - 8) + value[-4:]


def _set_config(args: List[str], send_message: Callable) -> None:
    """Set a config value"""
    if len(args) < 2:
        send_message("❌ Usage: /config set <KEY> <value>")
        return

    key = args[0].upper()
    value = ' '.join(args[1:])  # Allow spaces in value

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    _create_config_table(conn)

    # Upsert
    cur.execute("""
        INSERT INTO system_config (key, value, updated_at) VALUES (?, ?, datetime('now'))
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = datetime('now')
    """, (key, value))

    conn.commit()
    conn.close()

    masked = _mask_value(value)
    send_message(f"✅ Set <b>{key}</b> = {masked}")


def _get_config(args: List[str], send_message: Callable) -> None:
    """Get a config value"""
    if not args:
        send_message("❌ Usage: /config get <KEY>")
        return

    key = args[0].upper()
    value = get_config_value(key)

    if value:
        masked = _mask_value(value)
        send_message(f"🔑 <b>{key}</b> = {masked}")
    else:
        send_message(f"❌ {key} not configured")


def _remove_config(args: List[str], send_message: Callable) -> None:
    """Remove a config value"""
    if not args:
        send_message("❌ Usage: /config rm <KEY>")
        return

    key = args[0].upper()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM system_config WHERE key = ?", (key,))
    deleted = cur.rowcount
    conn.commit()
    conn.close()

    if deleted:
        send_message(f"✅ Removed <b>{key}</b>")
    else:
        send_message(f"❌ {key} not found")


def _test_config(args: List[str], send_message: Callable) -> None:
    """Test if an API key works"""
    if not args:
        send_message("❌ Usage: /config test <KEY>")
        return

    key = args[0].upper()
    value = get_config_value(key)

    if not value:
        send_message(f"❌ {key} not configured")
        return

    send_message(f"🔄 Testing {key}...")

    if key == 'SHODAN_API_KEY':
        _test_shodan(value, send_message)
    elif key == 'VIRUSTOTAL_API_KEY':
        _test_virustotal(value, send_message)
    else:
        send_message(f"⚠️ No test available for {key}")


def _test_shodan(api_key: str, send_message: Callable) -> None:
    """Test Shodan API key"""
    try:
        import requests
        resp = requests.get(f"https://api.shodan.io/api-info?key={api_key}", timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            credits = data.get('query_credits', 0)
            send_message(f"✅ Shodan API key valid!\n   Query credits: {credits}")
        else:
            send_message(f"❌ Shodan API key invalid: {resp.status_code}")
    except Exception as e:
        send_message(f"❌ Error testing Shodan: {e}")


def _test_virustotal(api_key: str, send_message: Callable) -> None:
    """Test VirusTotal API key"""
    try:
        import requests
        headers = {"x-apikey": api_key}
        resp = requests.get("https://www.virustotal.com/api/v3/users/current", headers=headers, timeout=10)
        if resp.status_code == 200:
            send_message("✅ VirusTotal API key valid!")
        else:
            send_message(f"❌ VirusTotal API key invalid: {resp.status_code}")
    except Exception as e:
        send_message(f"❌ Error testing VirusTotal: {e}")


def _show_available_keys(send_message: Callable) -> None:
    """Show available API key types"""
    message = "🔑 <b>Available API Keys</b>\n\n"
    for key, desc in KNOWN_KEYS.items():
        message += f"• <code>{key}</code>\n  <i>{desc}</i>\n\n"
    message += "Set with: <code>/config set KEY value</code>"
    send_message(message)


def _create_config_table(conn: sqlite3.Connection) -> None:
    """Create config table if not exists"""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS system_config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()


def get_config_value(key: str) -> Optional[str]:
    """Get a config value - can be imported by other modules"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT value FROM system_config WHERE key = ?", (key.upper(),))
        row = cur.fetchone()
        conn.close()
        return row[0] if row else None
    except:
        return None
