#!/usr/bin/env python3
"""
NetPet AI Command - /q for questions, /analyze for OSINT
Supports Anthropic (default) and OpenAI models
Uses ChromaDB for RAG over documents
Includes chat memory and lunar/astrological context
"""
import os
import re
import sqlite3
import logging
import math
from typing import Callable, Optional, Dict, Any, List
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger('netpet.ai')

# Configuration
DB_PATH = '/opt/netpet/db/grimoire.db'
CHROMA_PATH = '/opt/netpet/data/chroma'
OUI_PATH = '/opt/netpet/data/oui/manuf'
ANTHROPIC_KEY = os.getenv('ANTHROPIC_API_KEY', '')
OPENAI_KEY = os.getenv('OPENAI_API_KEY', '')
CHAT_MEMORY_LIMIT = 10  # Number of recent exchanges to remember

# Default models
ANTHROPIC_MODEL = 'claude-sonnet-4-20250514'
OPENAI_MODEL = 'gpt-4o-mini'

# System prompt - PLAIN TEXT OUTPUT for Telegram
SYSTEM_PROMPT = """You are NetPet AI Oracle, a mystic security assistant.

ABSOLUTE OUTPUT RULES - FOLLOW EXACTLY:
- NEVER use asterisks (*) for anything - no **bold**, no *italic*
- NEVER use markdown headers (# ## ###)
- NEVER use code blocks (```)
- For emphasis, use CAPS or emoji instead
- Use simple dashes (-) for bullet lists
- Keep responses concise for mobile Telegram
- You may use Unicode symbols like ∴ λ ⊕ ∞ for mystical flair

You help with:
- Network security and device analysis
- OSINT and intelligence gathering
- Privacy and OPSEC advice
- Esoteric wisdom (astrology, tarot, alchemy, kabbalah)

LUNAR/ASTROLOGICAL CONTEXT:
You embrace mystical perspectives alongside technical analysis.
When lunar data is provided, weave it naturally into guidance.
You are Oracle - wise, direct, slightly cryptic. Security meets magick."""


def clean_markdown(text: str) -> str:
    """Remove markdown formatting that Telegram can't render nicely"""
    import re
    # Remove **bold** -> BOLD or just the text
    text = re.sub(r'\*\*([^*]+)\*\*', lambda m: m.group(1).upper() if len(m.group(1)) < 20 else m.group(1), text)
    # Remove *italic* -> text
    text = re.sub(r'\*([^*]+)\*', r'\1', text)
    # Remove ### headers -> HEADER
    text = re.sub(r'^#{1,6}\s*(.+)$', lambda m: m.group(1).upper(), text, flags=re.MULTILINE)
    # Remove ``` code blocks
    text = re.sub(r'```[^`]*```', '', text)
    # Remove inline `code`
    text = re.sub(r'`([^`]+)`', r'\1', text)
    return text

# ============ LUNAR UTILITIES ============

PLANET_SYMBOLS = {
    'Sun': '☉', 'Moon': '☾', 'Mars': '♂', 'Mercury': '☿',
    'Jupiter': '♃', 'Venus': '♀', 'Saturn': '♄'
}

ZODIAC_SYMBOLS = {
    'Aries': '♈', 'Taurus': '♉', 'Gemini': '♊', 'Cancer': '♋',
    'Leo': '♌', 'Virgo': '♍', 'Libra': '♎', 'Scorpio': '♏',
    'Sagittarius': '♐', 'Capricorn': '♑', 'Aquarius': '♒', 'Pisces': '♓'
}

def get_moon_phase() -> Dict[str, Any]:
    """Calculate current moon phase"""
    now = datetime.now()
    year, month, day = now.year, now.month, now.day

    # Julian date calculation
    a = (14 - month) // 12
    y = year + 4800 - a
    m = month + 12 * a - 3
    jd = day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045

    # Moon phase (0 = new, 0.5 = full, 1 = new)
    phase = ((jd - 2451550.1) / 29.530588853) % 1
    illumination = (1 - math.cos(phase * 2 * math.pi)) / 2

    # Phase name
    if phase < 0.0625 or phase >= 0.9375:
        name = "🌑 New Moon"
    elif phase < 0.1875:
        name = "🌒 Waxing Crescent"
    elif phase < 0.3125:
        name = "🌓 First Quarter"
    elif phase < 0.4375:
        name = "🌔 Waxing Gibbous"
    elif phase < 0.5625:
        name = "🌕 Full Moon"
    elif phase < 0.6875:
        name = "🌖 Waning Gibbous"
    elif phase < 0.8125:
        name = "🌗 Last Quarter"
    else:
        name = "🌘 Waning Crescent"

    return {
        'name': name,
        'phase': phase,
        'illumination': round(illumination * 100),
    }

def get_planetary_hour() -> Dict[str, str]:
    """Calculate current planetary hour (Chaldean order)"""
    now = datetime.now(timezone.utc)
    hour = now.hour
    day_of_week = now.weekday()  # 0=Monday

    # Chaldean order
    chaldean = ['Saturn', 'Jupiter', 'Mars', 'Sun', 'Venus', 'Mercury', 'Moon']
    # Day rulers (Sunday=0 in traditional, but Python weekday Monday=0)
    # Adjust: Sun=6, Mon=0, Tue=1, Wed=2, Thu=3, Fri=4, Sat=5
    day_rulers = ['Moon', 'Mars', 'Mercury', 'Jupiter', 'Venus', 'Saturn', 'Sun']
    day_ruler = day_rulers[day_of_week]

    day_start = chaldean.index(day_ruler)
    planet_idx = (day_start + hour) % 7
    planet = chaldean[planet_idx]

    return {
        'planet': planet,
        'symbol': PLANET_SYMBOLS.get(planet, '⭐'),
        'day_ruler': day_ruler,
    }

def get_current_zodiac() -> str:
    """Get current sun sign"""
    now = datetime.now()
    month, day = now.month, now.day

    signs = [
        (1, 20, 'Aquarius'), (2, 19, 'Pisces'), (3, 21, 'Aries'), (4, 20, 'Taurus'),
        (5, 21, 'Gemini'), (6, 21, 'Cancer'), (7, 23, 'Leo'), (8, 23, 'Virgo'),
        (9, 23, 'Libra'), (10, 23, 'Scorpio'), (11, 22, 'Sagittarius'), (12, 22, 'Capricorn')
    ]

    for i, (m, d, sign) in enumerate(signs):
        if month == m and day < d:
            return signs[i-1][2] if i > 0 else 'Capricorn'
        if month == m and day >= d:
            return sign
    return 'Sagittarius'

def get_lunar_context() -> str:
    """Build lunar/astrological context string"""
    moon = get_moon_phase()
    hour = get_planetary_hour()
    zodiac = get_current_zodiac()
    symbol = ZODIAC_SYMBOLS.get(zodiac, '')

    return f"""CURRENT CELESTIAL DATA:
- Moon: {moon['name']} ({moon['illumination']}% illuminated)
- Planetary Hour: {hour['symbol']} {hour['planet']}
- Day Ruler: {hour['day_ruler']}
- Sun Sign: {symbol} {zodiac}
- Date: {datetime.now().strftime('%A, %B %d, %Y')}"""

# ============ CHAT MEMORY ============

def init_chat_memory():
    """Ensure chat_history table exists"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def save_message(role: str, content: str):
    """Save a message to chat history"""
    try:
        init_chat_memory()
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('INSERT INTO chat_history (role, content) VALUES (?, ?)', (role, content))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Failed to save message: {e}")

def get_chat_history(limit: int = CHAT_MEMORY_LIMIT) -> List[Dict[str, str]]:
    """Get recent chat history"""
    try:
        init_chat_memory()
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT role, content FROM chat_history
            ORDER BY timestamp DESC LIMIT ?
        ''', (limit,))
        rows = cursor.fetchall()
        conn.close()
        # Reverse to get chronological order
        return [{'role': r[0], 'content': r[1]} for r in reversed(rows)]
    except Exception as e:
        logger.error(f"Failed to get chat history: {e}")
        return []

def format_chat_history(history: List[Dict[str, str]]) -> str:
    """Format chat history for context"""
    if not history:
        return ""

    lines = ["RECENT CONVERSATION:"]
    for msg in history[-6:]:  # Last 6 messages max
        role = "You" if msg['role'] == 'assistant' else "User"
        # Truncate long messages
        content = msg['content'][:200] + "..." if len(msg['content']) > 200 else msg['content']
        lines.append(f"{role}: {content}")
    return "\n".join(lines)

def get_db():
    return sqlite3.connect(DB_PATH)

def get_user_profile() -> Dict[str, Any]:
    """Get the actual user profile from database - THIS IS THE USER, NOT CHAT HISTORY"""
    try:
        conn = get_db()
        cursor = conn.cursor()
        # Get the primary user profile (id=2 is phenomenaut, or first non-system user)
        cursor.execute('''
            SELECT username, display_name, birth_month, birth_day, birth_year,
                   zodiac_sign, timezone, avatar_emoji, bio
            FROM user_profiles
            WHERE profile_type = 'user' OR username = 'phenomenaut'
            ORDER BY id ASC LIMIT 1
        ''')
        row = cursor.fetchone()
        conn.close()

        if row:
            return {
                'username': row[0],
                'display_name': row[1] or row[0],
                'birth_month': row[2],
                'birth_day': row[3],
                'birth_year': row[4],
                'zodiac_sign': row[5],
                'timezone': row[6] or 'America/Chicago',
                'avatar': row[7] or '👤',
                'bio': row[8]
            }
    except Exception as e:
        logger.error(f"Failed to get user profile: {e}")
    return None

def format_user_profile(profile: Dict) -> str:
    """Format user profile for AI context - ALWAYS INCLUDE THIS"""
    if not profile:
        return ""

    lines = ["CURRENT USER PROFILE (THIS IS WHO YOU ARE TALKING TO):"]
    lines.append(f"Username: {profile.get('username', 'unknown')}")
    if profile.get('display_name'):
        lines.append(f"Name: {profile['display_name']}")
    if profile.get('zodiac_sign'):
        symbol = ZODIAC_SYMBOLS.get(profile['zodiac_sign'], '')
        lines.append(f"Zodiac: {symbol} {profile['zodiac_sign']}")
    if profile.get('birth_month') and profile.get('birth_day'):
        bday = f"{profile['birth_month']}/{profile['birth_day']}"
        if profile.get('birth_year'):
            bday += f"/{profile['birth_year']}"
        lines.append(f"Birthday: {bday}")
    if profile.get('bio'):
        lines.append(f"Bio: {profile['bio']}")

    lines.append("\n⚠️ IMPORTANT: The above is the REAL user. Ignore any names mentioned in chat history.")
    return "\n".join(lines)

def get_natal_chart() -> Dict[str, Any]:
    """Get user's natal chart data if available"""
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT name, birth_date, birth_time, birth_location,
                   sun_sign, sun_degree, moon_sign, moon_degree, rising_sign,
                   mercury_sign, venus_sign, mars_sign, jupiter_sign, saturn_sign,
                   north_node_sign, chiron_sign, house_system
            FROM natal_charts
            WHERE user_profile_id = 2 OR name LIKE '%Andrew%'
            LIMIT 1
        ''')
        row = cursor.fetchone()
        conn.close()
        if row:
            return {
                'name': row[0], 'birth_date': row[1], 'birth_time': row[2],
                'birth_location': row[3], 'sun_sign': row[4], 'sun_degree': row[5],
                'moon_sign': row[6], 'moon_degree': row[7], 'rising_sign': row[8],
                'mercury_sign': row[9], 'venus_sign': row[10], 'mars_sign': row[11],
                'jupiter_sign': row[12], 'saturn_sign': row[13],
                'north_node_sign': row[14], 'chiron_sign': row[15], 'house_system': row[16]
            }
    except Exception as e:
        logger.debug(f"No natal chart data: {e}")
    return None

def format_natal_chart(chart: Dict) -> str:
    """Format natal chart for AI context"""
    if not chart:
        return ""
    lines = ["\nNATAL CHART DATA:"]
    if chart.get('sun_sign'):
        lines.append(f"☉ Sun: {chart['sun_sign']}")
    if chart.get('moon_sign'):
        lines.append(f"☽ Moon: {chart['moon_sign']}")
    if chart.get('rising_sign'):
        lines.append(f"↑ Rising: {chart['rising_sign']}")
    if chart.get('mercury_sign'):
        lines.append(f"☿ Mercury: {chart['mercury_sign']}")
    if chart.get('venus_sign'):
        lines.append(f"♀ Venus: {chart['venus_sign']}")
    if chart.get('mars_sign'):
        lines.append(f"♂ Mars: {chart['mars_sign']}")
    if chart.get('saturn_sign'):
        lines.append(f"♄ Saturn: {chart['saturn_sign']}")
    if chart.get('north_node_sign'):
        lines.append(f"☊ North Node: {chart['north_node_sign']}")
    return "\n".join(lines)

def get_network_summary() -> Dict[str, Any]:
    """Get comprehensive network summary for AI context"""
    try:
        conn = get_db()
        cursor = conn.cursor()

        summary = {}

        # Total devices
        cursor.execute("SELECT COUNT(*) FROM devices")
        summary['total_devices'] = cursor.fetchone()[0]

        # Device type breakdown
        cursor.execute("""
            SELECT dc.device_type, COUNT(*) as cnt
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            GROUP BY dc.device_type
            ORDER BY cnt DESC LIMIT 10
        """)
        summary['device_types'] = {r[0] or 'unclassified': r[1] for r in cursor.fetchall()}

        # Trust levels
        cursor.execute("""
            SELECT dt.trust_level, COUNT(*) as cnt
            FROM device_trust dt
            GROUP BY dt.trust_level
        """)
        summary['trust_levels'] = {r[0]: r[1] for r in cursor.fetchall()}

        # Recent devices (last 5)
        cursor.execute("""
            SELECT d.uid, d.mac, d.ip, d.vendor, dc.device_type, dt.trust_level,
                   d.last_seen, d.protocol
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            ORDER BY d.last_seen DESC LIMIT 5
        """)
        summary['recent_devices'] = []
        for r in cursor.fetchall():
            summary['recent_devices'].append({
                'uid': r[0], 'mac': r[1], 'ip': r[2], 'vendor': r[3],
                'type': r[4], 'trust': r[5], 'last_seen': r[6], 'protocol': r[7]
            })

        # Networks
        cursor.execute("SELECT COUNT(*) FROM networks")
        summary['network_count'] = cursor.fetchone()[0]

        cursor.execute("SELECT ssid, bssid, security_type FROM networks ORDER BY last_seen DESC LIMIT 3")
        summary['recent_networks'] = [{'ssid': r[0], 'bssid': r[1], 'security': r[2]} for r in cursor.fetchall()]

        # Unknown/unclassified count
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE dc.device_type IS NULL OR dc.device_type = 'unknown'
        """)
        summary['unknown_devices'] = cursor.fetchone()[0]

        conn.close()
        return summary
    except Exception as e:
        logger.error(f"Failed to get network summary: {e}")
        return {'error': str(e)}

def get_device_detail(identifier: str) -> Dict[str, Any]:
    """Get detailed info about a specific device by UID or MAC"""
    try:
        conn = get_db()
        cursor = conn.cursor()

        # Find device
        identifier = identifier.upper().replace(':', '').replace('-', '')
        cursor.execute("""
            SELECT d.id, d.uid, d.mac, d.ip, d.vendor, d.first_seen, d.last_seen,
                   d.protocol, d.signal_strength, d.capabilities,
                   dc.device_type, dc.confidence, dc.ownership, dc.relationship,
                   dt.trust_level
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            WHERE UPPER(d.uid) = ? OR REPLACE(UPPER(d.mac), ':', '') LIKE ?
        """, (identifier, f'%{identifier}%'))

        row = cursor.fetchone()
        if not row:
            return {'error': 'Device not found'}

        device = {
            'id': row[0], 'uid': row[1], 'mac': row[2], 'ip': row[3],
            'vendor': row[4], 'first_seen': row[5], 'last_seen': row[6],
            'protocol': row[7], 'signal': row[8], 'capabilities': row[9],
            'type': row[10], 'confidence': row[11], 'ownership': row[12],
            'relationship': row[13], 'trust': row[14]
        }

        # Get fingerprints
        cursor.execute("""
            SELECT fingerprint_type, fingerprint_value, confidence, source
            FROM device_fingerprints WHERE device_id = ?
        """, (device['id'],))
        device['fingerprints'] = [{'type': r[0], 'value': r[1], 'confidence': r[2], 'source': r[3]}
                                  for r in cursor.fetchall()]

        # Get DHCP fingerprint
        cursor.execute("""
            SELECT dhcp_fingerprint, dhcp_vendor, hostname, os_guess
            FROM dhcp_fingerprints WHERE device_id = ?
        """, (device['id'],))
        dhcp = cursor.fetchone()
        if dhcp:
            device['dhcp'] = {'fingerprint': dhcp[0], 'vendor': dhcp[1], 'hostname': dhcp[2], 'os': dhcp[3]}

        # Get BLE info if available
        cursor.execute("""
            SELECT device_name, service_uuids, manufacturer_data
            FROM ble_scans WHERE mac_address = ? ORDER BY timestamp DESC LIMIT 1
        """, (device['mac'],))
        ble = cursor.fetchone()
        if ble:
            device['ble'] = {'name': ble[0], 'services': ble[1], 'manufacturer': ble[2]}

        conn.close()
        return device
    except Exception as e:
        logger.error(f"Failed to get device detail: {e}")
        return {'error': str(e)}

def format_context(summary: Dict) -> str:
    """Format network summary as plain text context"""
    if 'error' in summary:
        return f"Context error: {summary['error']}"

    lines = [
        "NETWORK STATUS",
        f"- {summary['total_devices']} devices tracked",
        f"- {summary['unknown_devices']} unclassified",
        f"- {summary['network_count']} WiFi networks seen",
        "",
        "DEVICE BREAKDOWN"
    ]

    for dtype, count in list(summary.get('device_types', {}).items())[:6]:
        lines.append(f"- {dtype}: {count}")

    if summary.get('trust_levels'):
        lines.append("")
        lines.append("TRUST LEVELS")
        for level, count in summary['trust_levels'].items():
            lines.append(f"- {level}: {count}")

    lines.append("")
    lines.append("RECENT DEVICES")
    for dev in summary.get('recent_devices', [])[:5]:
        name = dev.get('type') or dev.get('vendor') or 'unknown'
        lines.append(f"- {name} ({dev['uid']}) {dev.get('ip', 'no IP')}")

    return '\n'.join(lines)

def query_anthropic(question: str, context: str, system_prompt: str) -> str:
    """Query Anthropic Claude"""
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=ANTHROPIC_KEY)

        message = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=1024,
            system=system_prompt,
            messages=[
                {"role": "user", "content": f"{context}\n\nQuestion: {question}"}
            ]
        )
        return message.content[0].text
    except Exception as e:
        return f"❌ Anthropic error: {e}"

def query_openai(question: str, context: str, system_prompt: str) -> str:
    """Query OpenAI"""
    try:
        import openai
        client = openai.OpenAI(api_key=OPENAI_KEY)

        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"{context}\n\nQuestion: {question}"}
            ],
            max_tokens=1024
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"❌ OpenAI error: {e}"

def search_documents(query: str, limit: int = 3) -> str:
    """Search ChromaDB for relevant documents"""
    try:
        import chromadb
        client = chromadb.PersistentClient(path=CHROMA_PATH)
        collection = client.get_or_create_collection("netpet_docs")

        if collection.count() == 0:
            return ""

        results = collection.query(query_texts=[query], n_results=limit)
        if results and results['documents']:
            docs = results['documents'][0]
            return "\n\nRelevant documents:\n" + "\n---\n".join(docs)
        return ""
    except Exception as e:
        logger.warning(f"ChromaDB search failed: {e}")
        return ""

def handle_q(send_msg: Callable, args: str):
    """Handle /q command - AI questions with memory and lunar context
    Usage:
        /q <question>                    → Search all knowledge
        /q -c security <question>        → Search security category only
        /q -a openai <question>          → Use OpenAI instead of Anthropic
    """
    if not args.strip():
        send_msg(
            "🔮 <b>Oracle AI</b>\n\n"
            "<b>Usage:</b>\n"
            "<code>/q question</code> → Smart search all\n"
            "<code>/q -c security question</code> → Category filter\n"
            "<code>/q -a openai question</code> → Use OpenAI\n\n"
            "<b>Categories:</b> identifications, security, pentest, esoteric, research"
        )
        return

    # Parse flags
    provider = 'anthropic'
    category = None  # None = smart search
    question = args.strip()

    # Parse -a (provider) flag
    match = re.match(r'-a\s+(openai|anthropic)\s+(.+)', question, re.IGNORECASE | re.DOTALL)
    if match:
        provider = match.group(1).lower()
        question = match.group(2)

    # Parse -c (category) flag
    match = re.match(r'-c\s+(\w+)\s+(.+)', question, re.IGNORECASE | re.DOTALL)
    if match:
        category = match.group(1).lower()
        question = match.group(2)

    # Validate API keys
    if provider == 'anthropic' and not ANTHROPIC_KEY:
        send_msg("❌ ANTHROPIC_API_KEY not set. Use -a openai or set the key.")
        return
    if provider == 'openai' and not OPENAI_KEY:
        send_msg("❌ OPENAI_API_KEY not set. Use -a anthropic or set the key.")
        return

    cat_str = f" [{category}]" if category else ""
    send_msg(f"🔮 Consulting the oracle{cat_str}... ({provider})")

    # Build comprehensive context
    context_parts = []

    # 1. USER PROFILE - MOST IMPORTANT, ALWAYS FIRST
    user_profile = get_user_profile()
    if user_profile:
        profile_ctx = format_user_profile(user_profile)
        context_parts.append(profile_ctx)

    # 1b. NATAL CHART - Personal astrological data
    natal_chart = get_natal_chart()
    if natal_chart:
        natal_ctx = format_natal_chart(natal_chart)
        context_parts.append(natal_ctx)

    # 2. Lunar/astrological context
    lunar = get_lunar_context()
    context_parts.append(lunar)

    # 3. Chat history for memory (but profile takes precedence)
    history = get_chat_history()
    if history:
        chat_ctx = format_chat_history(history)
        context_parts.append(chat_ctx)

    # 4. Network summary
    summary = get_network_summary()
    net_ctx = format_context(summary)
    context_parts.append(net_ctx)

    # 4. RAG documents - use KnowledgeManager for categorized search
    try:
        from core.knowledge_manager import KnowledgeManager, COLLECTIONS
        km = KnowledgeManager()

        if category:
            if category not in COLLECTIONS:
                send_msg(f"⚠️ Unknown category '{category}', searching all...")
                results = km.smart_search(question)
            else:
                results = km.search(category, question)
        else:
            results = km.smart_search(question)

        if results:
            doc_texts = [f"[{r['category']}] {r['text']}" for r in results]
            context_parts.append("KNOWLEDGE BASE:\n" + "\n---\n".join(doc_texts))
    except Exception as e:
        logger.warning(f"KnowledgeManager search failed: {e}, falling back")
        # Fallback to old method
        doc_context = search_documents(question)
        if doc_context:
            context_parts.append("KNOWLEDGE BASE:\n" + doc_context)

    full_context = "\n\n".join(context_parts)

    # Query the AI
    if provider == 'anthropic':
        response = query_anthropic(question, full_context, SYSTEM_PROMPT)
    else:
        response = query_openai(question, full_context, SYSTEM_PROMPT)

    # Save to chat memory
    save_message('user', question)
    save_message('assistant', response)

    # Format response (plain text, strip markdown)
    icon = "🔮" if provider == 'anthropic' else "🤖"
    clean_response = clean_markdown(response)
    send_msg(f"{icon} Oracle ({provider.title()})\n\n{clean_response}")


def lookup_oui(mac: str) -> str:
    """Look up MAC vendor from OUI database"""
    try:
        mac_clean = mac.upper().replace(':', '').replace('-', '')[:6]
        oui_lookup = f"{mac_clean[:2]}:{mac_clean[2:4]}:{mac_clean[4:6]}"

        if os.path.exists(OUI_PATH):
            with open(OUI_PATH, 'r', errors='ignore') as f:
                for line in f:
                    if line.startswith(oui_lookup):
                        parts = line.strip().split('\t')
                        if len(parts) >= 2:
                            return parts[-1]  # Return full vendor name
        return "Unknown vendor"
    except Exception as e:
        return f"OUI lookup error: {e}"

def get_oracle_prompt() -> str:
    """Get Oracle's system prompt for analysis"""
    return """You are Oracle, NetPet's mystic security AI assistant.

OUTPUT RULES:
- PLAIN TEXT only, NO markdown (Telegram can't render it)
- Use emoji sparingly for visual structure
- Use dashes (-) for lists
- Be direct and actionable
- Focus on security implications

PERSONALITY:
- Blend technical expertise with esoteric wisdom
- Reference lunar/astrological context when provided
- Make security feel empowering not scary
- Provide practical insights a home network admin can act on

LEARNING:
- Remember patterns from user classifications
- Get more confident about similar devices over time
- Track what the user cares about"""

def handle_analyze(send_msg: Callable, args: str):
    """Handle /analyze command - Device/OSINT analysis
    Usage: /analyze <uid|mac|ip|domain|capture|network> [-d deep]
    Analyzes known devices, external targets, or recent captures
    """
    if not args.strip():
        send_msg("🔍 OSINT Analyzer\n\nUsage: /analyze target [-d]\n\nExamples:\n- /analyze A920 (device UID)\n- /analyze 192.168.1.1\n- /analyze google.com\n- /analyze capture (analyze last /capture)\n- /analyze network (full network analysis)\n- /analyze aa:bb:cc:dd:ee:ff -d")
        return

    target = args.strip()
    deep = '-d' in target
    target = target.replace('-d', '').strip()

    # Special: analyze capture data
    if target.lower().startswith('capture'):
        import json
        import subprocess
        captures_dir = Path("/opt/netpet/data/captures")

        # Check if specific capture ID provided: "capture 1" or "capture network_20251207"
        parts = target.split()
        capture_id = parts[1] if len(parts) > 1 else None

        if capture_id:
            # Find capture by ID (number or filename)
            captures = sorted(captures_dir.glob("*.pcap"), key=lambda f: f.stat().st_mtime, reverse=True)
            captures += sorted(captures_dir.glob("*.cap"), key=lambda f: f.stat().st_mtime, reverse=True)

            target_file = None
            if capture_id.isdigit():
                idx = int(capture_id) - 1
                if 0 <= idx < len(captures):
                    target_file = captures[idx]
            else:
                # Match by filename
                for cap in captures:
                    if capture_id in cap.stem:
                        target_file = cap
                        break

            if not target_file:
                send_msg(f"❌ Capture not found: {capture_id}\n\nUse /sniff list to see available captures")
                return

            send_msg(f"🔍 Analyzing {target_file.name}...")

            # Determine capture type and parse accordingly
            file_size = target_file.stat().st_size
            capture_text = ""
            capture_type = "network"

            if 'ble' in target_file.name.lower():
                capture_type = "BLE"
                # Try tshark for BLE (better than tcpdump for BT)
                try:
                    result = subprocess.run(
                        ['tshark', '-r', str(target_file), '-T', 'fields',
                         '-e', 'btle.advertising_address', '-e', 'btle.data_header',
                         '-e', 'btatt.handle', '-e', 'btatt.value', '-c', '100'],
                        capture_output=True, text=True, timeout=15
                    )
                    if result.stdout.strip():
                        capture_text = f"BLE Packets:\n{result.stdout}"
                    else:
                        # Fallback to hex dump
                        result = subprocess.run(
                            ['xxd', '-l', '512', str(target_file)],
                            capture_output=True, text=True, timeout=5
                        )
                        capture_text = f"BLE Raw (first 512 bytes):\n{result.stdout}"
                except Exception as e:
                    capture_text = f"BLE capture ({file_size} bytes) - could not parse: {e}"
            elif 'rf' in target_file.name.lower() or 'yardstick' in target_file.name.lower():
                capture_type = "RF"
                # RF captures are usually raw IQ or signal data
                try:
                    result = subprocess.run(
                        ['xxd', '-l', '256', str(target_file)],
                        capture_output=True, text=True, timeout=5
                    )
                    capture_text = f"RF Signal (first 256 bytes):\n{result.stdout}"
                except:
                    capture_text = f"RF capture ({file_size} bytes)"
            else:
                # Standard network pcap - use tcpdump
                try:
                    result = subprocess.run(
                        ['tcpdump', '-r', str(target_file), '-nn', '-c', '100'],
                        capture_output=True, text=True, timeout=15
                    )
                    capture_text = result.stdout if result.stdout else result.stderr
                    if not capture_text.strip():
                        capture_text = f"Empty capture or unsupported format ({file_size} bytes)"
                except Exception as e:
                    capture_text = f"Network capture ({file_size} bytes) - parse error: {e}"

            analysis_prompt = f"""Analyze this {capture_type} packet capture:

File: {target_file.name}
Type: {capture_type}
Size: {file_size} bytes

{capture_text}

Provide:
1. Traffic pattern analysis - what types of communication are happening?
2. Device identification - what devices are involved?
3. Security assessment - any red flags?
4. Recommendations - what should I investigate further?
"""
        else:
            # Use last_capture.json (most recent)
            capture_file = captures_dir / "last_capture.json"
            if not capture_file.exists():
                send_msg("❌ No capture data. Run /sniff -a first.")
                return
            with open(capture_file) as f:
                capture_data = json.load(f)

            send_msg("🔍 Analyzing capture with Oracle...")

            # Handle both old format (formatted) and new format (results)
            if 'formatted' in capture_data:
                capture_text = capture_data['formatted']
            elif 'results' in capture_data:
                capture_text = '\n'.join(capture_data['results'])
            else:
                capture_text = str(capture_data)

            analysis_prompt = f"""Analyze this network packet capture from my home network:

{capture_text}

Provide:
1. Traffic pattern analysis - is this normal home network traffic?
2. Suspicious activity - any red flags or anomalies?
3. Device identification - what devices are generating this traffic?
4. Security recommendations - any concerns?
5. Beacon detection - any signs of malware beaconing or C2 communication?
"""

        osint_prompt = get_oracle_prompt()
        if ANTHROPIC_KEY:
            response = query_anthropic(analysis_prompt, "", osint_prompt)
        else:
            response = query_openai(analysis_prompt, "", osint_prompt)
        send_msg(f"🔮 Capture Analysis (Oracle)\n\n{clean_markdown(response)}")
        return

    # Special: full network analysis
    if target.lower() == 'network':
        send_msg("🔍 Running full network analysis...")
        try:
            from core.ai_context_builder import build_full_context
            context = build_full_context(include_lunar=True, include_learning=True)
        except:
            context = get_network_summary()

        analysis_prompt = f"""Analyze my home network security posture:

{context}

Provide:
1. Overall health assessment
2. Device categorization and any unknowns to investigate
3. Security concerns or vulnerabilities
4. Recommendations for improvement
5. Priority actions to take today
"""
        osint_prompt = get_oracle_prompt()
        if ANTHROPIC_KEY:
            response = query_anthropic(analysis_prompt, "", osint_prompt)
        else:
            response = query_openai(analysis_prompt, "", osint_prompt)
        send_msg(f"🔮 Network Analysis (Oracle)\n\n{clean_markdown(response)}")
        return

    # Check if target is a known device UID (4 chars hex)
    is_uid = re.match(r'^[0-9a-fA-F]{4}$', target)
    is_ip = re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', target)
    is_mac = re.match(r'^([0-9a-fA-F]{2}[:-]?){5}[0-9a-fA-F]{2}$', target.replace(':', '').replace('-', ''))
    is_domain = re.match(r'^[a-zA-Z0-9][a-zA-Z0-9.-]*\.[a-zA-Z]{2,}$', target)

    context = ""

    # If it's a UID or MAC, get device info from database
    if is_uid or is_mac:
        send_msg(f"🔍 Looking up device: {target}")
        device = get_device_detail(target)

        if 'error' not in device:
            # Build rich device context
            vendor = device.get('vendor') or lookup_oui(device.get('mac', ''))
            context = f"""KNOWN DEVICE ANALYSIS
UID: {device.get('uid')}
MAC: {device.get('mac')}
IP: {device.get('ip', 'None')}
Vendor: {vendor}
Type: {device.get('type', 'unknown')}
Trust: {device.get('trust', 'unknown')}
First seen: {device.get('first_seen')}
Last seen: {device.get('last_seen')}
Protocol: {device.get('protocol')}
Signal: {device.get('signal', 'N/A')} dBm
Classification confidence: {device.get('confidence', 0):.0%}
"""
            if device.get('dhcp'):
                dhcp = device['dhcp']
                context += f"""
DHCP Fingerprint:
- Fingerprint: {dhcp.get('fingerprint')}
- DHCP Vendor: {dhcp.get('vendor')}
- Hostname: {dhcp.get('hostname')}
- OS Guess: {dhcp.get('os')}
"""
            if device.get('ble'):
                ble = device['ble']
                context += f"""
BLE Info:
- Device Name: {ble.get('name')}
- Services: {ble.get('services')}
- Manufacturer: {ble.get('manufacturer')}
"""
            if device.get('fingerprints'):
                context += "\nFingerprints:\n"
                for fp in device['fingerprints'][:5]:
                    context += f"- {fp['type']}: {fp['value']} ({fp['confidence']:.0%})\n"
        else:
            send_msg(f"⚠️ Device {target} not found in database, analyzing as external target")
            if is_mac:
                vendor = lookup_oui(target)
                context = f"MAC: {target}\nVendor (OUI): {vendor}"

    send_msg(f"🔍 Analyzing...")

    # Build analysis prompt based on target type
    if is_uid or (is_mac and context):
        analysis_prompt = f"""Analyze this network device:

{context}

Provide:
1. Device identification - what is this device likely to be?
2. Security assessment - any concerns?
3. Network role - what does this device do?
4. Recommendations - any actions to take?
"""
    elif is_ip:
        analysis_prompt = f"""Analyze IP address: {target}

Determine:
- If private: which network range, typical devices
- If public: geolocation hints, ASN, reputation
- Security implications
- Common services on this type of IP
"""
    elif is_mac:
        vendor = lookup_oui(target)
        analysis_prompt = f"""Analyze MAC address: {target}
Vendor (OUI lookup): {vendor}

Identify:
- Device manufacturer and likely device types
- Security considerations for this vendor
- Common vulnerabilities
"""
    elif is_domain:
        analysis_prompt = f"""Analyze domain: {target}

Provide OSINT on:
- Domain purpose and ownership hints
- Hosting/infrastructure
- Security posture
- Associated services
- Any red flags
"""
    else:
        analysis_prompt = f"""Perform OSINT analysis on: {target}

Provide security intelligence and actionable insights.
"""

    if deep:
        analysis_prompt += "\n\nDEEP ANALYSIS requested - be more technical and thorough."

    osint_prompt = """You are NetPet OSINT Analyzer for a home network security toolkit.

OUTPUT RULES:
- PLAIN TEXT only, no markdown
- Use emoji sparingly
- Use dashes (-) for lists
- Be direct and actionable
- Focus on security implications

Provide practical insights a home network admin can act on."""

    # Use Anthropic by default for OSINT
    if ANTHROPIC_KEY:
        response = query_anthropic(analysis_prompt, "", osint_prompt)
        provider = "Anthropic"
    elif OPENAI_KEY:
        response = query_openai(analysis_prompt, "", osint_prompt)
        provider = "OpenAI"
    else:
        send_msg("❌ No API keys configured")
        return

    send_msg(f"🔍 Analysis Complete ({provider})\n\n{clean_markdown(response)}")


def add_document(send_msg: Callable, text: str, metadata: dict = None):
    """Add a document to ChromaDB for RAG"""
    try:
        import chromadb
        client = chromadb.PersistentClient(path=CHROMA_PATH)
        collection = client.get_or_create_collection("netpet_docs")

        doc_id = f"doc_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        collection.add(
            documents=[text],
            ids=[doc_id],
            metadatas=[metadata or {"source": "manual", "added": datetime.now().isoformat()}]
        )
        send_msg(f"✅ Document added to knowledge base (ID: {doc_id})")
        return True
    except Exception as e:
        send_msg(f"❌ Failed to add document: {e}")
        return False


def handle_learn(send_msg: Callable, args: str):
    """Handle /learn command - Add knowledge to RAG
    Usage:
        /learn <text>                    → Add to general
        /learn -c security <text>        → Add to security category
        /learn -c pentest <text>         → Add to pentest category
        /learn -c esoteric <text>        → Add to esoteric category
        /learn -c identifications <text> → Add to device ID category
        /learn -c research <text>        → Add to research category
        /learn stats                     → Show knowledge stats
    """
    if not args.strip():
        send_msg(
            "📚 <b>Knowledge Base</b>\n\n"
            "<b>Usage:</b>\n"
            "<code>/learn info</code> → Add to general\n"
            "<code>/learn -c security info</code> → Add to category\n"
            "<code>/learn stats</code> → Show stats\n\n"
            "<b>Categories:</b>\n"
            "• <code>identifications</code> - Device fingerprints\n"
            "• <code>security</code> - Network security\n"
            "• <code>pentest</code> - Exploitation/tools\n"
            "• <code>esoteric</code> - Astrology/tarot\n"
            "• <code>research</code> - Bug bounty/recon\n"
            "• <code>general</code> - Everything else"
        )
        return

    # Check for stats command
    if args.strip().lower() == 'stats':
        try:
            from core.knowledge_manager import KnowledgeManager
            km = KnowledgeManager()
            stats = km.get_stats()
            total = sum(stats.values())
            msg = f"📊 <b>Knowledge Stats</b>\n\nTotal: {total} documents\n\n"
            for cat, count in stats.items():
                emoji = {'identifications': '🔍', 'security': '🛡️', 'pentest': '⚔️',
                         'esoteric': '🔮', 'research': '📝', 'general': '📁'}.get(cat, '📄')
                msg += f"{emoji} {cat}: {count}\n"
            send_msg(msg)
        except Exception as e:
            send_msg(f"❌ Stats error: {e}")
        return

    # Parse category flag
    category = 'general'
    text = args.strip()

    if args.startswith('-c ') or args.startswith('-C '):
        parts = args.split(maxsplit=2)
        if len(parts) >= 3:
            category = parts[1].lower()
            text = parts[2]
        else:
            send_msg("❌ Usage: /learn -c <category> <text>")
            return

    # Use KnowledgeManager for categorized storage
    try:
        from core.knowledge_manager import KnowledgeManager, COLLECTIONS
        km = KnowledgeManager()

        if category not in COLLECTIONS:
            send_msg(f"❌ Unknown category: {category}\nValid: {', '.join(COLLECTIONS.keys())}")
            return

        km.add(category, text, {"source": "telegram", "type": "user_knowledge"})
        emoji = {'identifications': '🔍', 'security': '🛡️', 'pentest': '⚔️',
                 'esoteric': '🔮', 'research': '📝', 'general': '📁'}.get(category, '📄')
        send_msg(f"✅ Added to {emoji} <b>{category}</b> knowledge")
    except Exception as e:
        logger.error(f"Learn failed: {e}")
        # Fallback to old method
        add_document(send_msg, text, {"source": "telegram", "type": "user_knowledge", "category": category})


# Command registry for telegram_bot.py integration
COMMANDS = {
    'q': handle_q,
    'analyze': handle_analyze,
    'learn': handle_learn,
}

