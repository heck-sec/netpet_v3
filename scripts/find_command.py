#!/usr/bin/env python3
"""
/find command - Category-based device search using surveillance signatures

Commands:
  /find                    - Show available categories
  /find <category>         - Find devices matching category
  /find flock              - Find Flock ALPR cameras
  /find tracker            - Find AirTags, Tiles, etc.
  /find skimmer            - Find potential credit card skimmers
  /find surveillance       - Find all surveillance devices
  
Uses: category_tree.json, surveillance_signatures.json
"""

import sqlite3
import json
import fnmatch
import logging
from typing import Dict, List, Callable, Optional
from pathlib import Path
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

DB_PATH = '/opt/netpet/db/grimoire.db'
DATA_PATH = Path('/opt/netpet/data/signatures')

# Cache for loaded signatures
_category_tree = None
_surveillance_sigs = None


def _load_category_tree() -> dict:
    """Load category tree from JSON"""
    global _category_tree
    if _category_tree is None:
        try:
            with open(DATA_PATH / 'category_tree.json') as f:
                _category_tree = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load category_tree.json: {e}")
            _category_tree = {'categories': {}, 'aliases': {}}
    return _category_tree


def _load_surveillance_sigs() -> dict:
    """Load surveillance signatures from JSON"""
    global _surveillance_sigs
    if _surveillance_sigs is None:
        try:
            with open(DATA_PATH / 'surveillance_signatures.json') as f:
                _surveillance_sigs = json.load(f)
        except Exception as e:
            logger.error(f"Failed to load surveillance_signatures.json: {e}")
            _surveillance_sigs = {'signatures': {}, 'categories': {}}
    return _surveillance_sigs


def _resolve_category(query: str) -> tuple:
    """Resolve category query to (category_path, category_info)"""
    tree = _load_category_tree()
    query = query.lower().strip()
    
    # Check aliases first
    if query in tree.get('aliases', {}):
        path = tree['aliases'][query]
        parts = path.split('/')
        cat = tree['categories'].get(parts[0], {})
        if len(parts) > 1:
            cat = cat.get('children', {}).get(parts[1], {})
        return path, cat
    
    # Check top-level categories
    if query in tree.get('categories', {}):
        return query, tree['categories'][query]
    
    # Check children
    for parent, pinfo in tree.get('categories', {}).items():
        if query in pinfo.get('children', {}):
            return f"{parent}/{query}", pinfo['children'][query]
    
    return None, None


def _get_signatures_for_category(category_path: str) -> List[dict]:
    """Get all signatures that match a category"""
    sigs = _load_surveillance_sigs()
    results = []
    
    # Get category info
    _, cat_info = _resolve_category(category_path.split('/')[-1])
    if not cat_info:
        return results
    
    # Get referenced signatures
    sig_refs = cat_info.get('signatures_ref', '').split(',')
    for ref in sig_refs:
        ref = ref.strip()
        if ref and ref in sigs.get('signatures', {}):
            results.append(sigs['signatures'][ref])
    
    # Also check surveillance categories
    cat_name = category_path.split('/')[-1]
    for sig_name, sig_data in sigs.get('signatures', {}).items():
        if sig_data.get('category') == cat_name:
            if sig_data not in results:
                results.append(sig_data)
    
    return results


def handle_find_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /find command"""
    tree = _load_category_tree()
    
    if not args:
        _show_categories(send_msg, tree)
        return
    
    query = args[0].lower()
    
    # Special: /find help
    if query == 'help':
        _show_help(send_msg)
        return
    
    # Resolve category
    cat_path, cat_info = _resolve_category(query)
    
    if not cat_info:
        send_msg(f"❌ Unknown category: {query}\n\nTry: /find help")
        return
    
    # Get signatures for this category
    signatures = _get_signatures_for_category(cat_path)
    
    # Search devices
    _search_devices(cat_path, cat_info, signatures, send_msg, get_db)


def _show_categories(send_msg: Callable, tree: dict):
    """Show available categories"""
    msg = "🔍 <b>/find - Category Search</b>\n\n"
    msg += "<b>Categories:</b>\n"
    
    for name, info in tree.get('categories', {}).items():
        emoji = info.get('emoji', '📁')
        desc = info.get('description', '')
        msg += f"{emoji} <code>/find {name}</code> - {desc}\n"
        
        # Show children
        for child, cinfo in info.get('children', {}).items():
            cemoji = cinfo.get('emoji', '•')
            msg += f"  {cemoji} <code>/find {child}</code>\n"
    
    msg += "\n<b>Quick aliases:</b>\n"
    for alias, path in list(tree.get('aliases', {}).items())[:6]:
        msg += f"• <code>/find {alias}</code> → {path}\n"

    send_msg(msg)


def _show_help(send_msg: Callable):
    """Show help message"""
    send_msg(
        "🔍 <b>/find - Category Search</b>\n\n"
        "<b>Usage:</b>\n"
        "<code>/find</code> - Show categories\n"
        "<code>/find flock</code> - Find Flock ALPR cameras\n"
        "<code>/find tracker</code> - Find AirTags, Tiles\n"
        "<code>/find skimmer</code> - Find card skimmers\n"
        "<code>/find surveillance</code> - All surveillance\n\n"
        "<b>Surveillance categories:</b>\n"
        "👁️ surveillance - All surveillance devices\n"
        "📷 alpr - License plate readers\n"
        "📹 bodycam - Body cameras (Axon)\n"
        "📍 tracker - GPS trackers, AirTags\n"
        "💳 skimmer - Credit card skimmers\n\n"
        "<b>Other categories:</b>\n"
        "📱 phone, 💻 laptop, 🎮 gaming, 🔌 iot"
    )


def _search_devices(cat_path: str, cat_info: dict, signatures: List[dict],
                    send_msg: Callable, get_db: Callable):
    """Search devices matching category signatures"""
    emoji = cat_info.get('emoji', '🔍')
    cat_name = cat_path.split('/')[-1]

    send_msg(f"{emoji} <b>Searching for {cat_name}...</b>")

    conn = get_db()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get recent devices (last 24h)
    cursor.execute("""
        SELECT d.id, d.mac, d.ip, d.vendor, d.uid, d.protocol, d.last_seen,
               dd.hostname, dd.custom_name,
               dc.device_type,
               bs.company_id, bs.name as ble_name, bs.rssi
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN ble_sightings bs ON d.mac = bs.mac
        WHERE d.last_seen > datetime('now', '-24 hours')
        ORDER BY d.last_seen DESC
        LIMIT 500
    """)

    devices = [dict(row) for row in cursor.fetchall()]
    conn.close()

    # Score devices against signatures
    matches = []
    for dev in devices:
        score, match_reason = _score_device(dev, signatures, cat_name)
        if score > 0:
            matches.append((dev, score, match_reason))

    # Sort by score
    matches.sort(key=lambda x: x[1], reverse=True)

    if not matches:
        send_msg(
            f"{emoji} <b>No {cat_name} devices found</b>\n\n"
            f"Searched {len(devices)} recent devices.\n\n"
            "Try running scans first:\n"
            "<code>/scan</code>\n"
            "<code>/ble scan</code>"
        )
        return

    # Build results
    threat = cat_info.get('threat_level', 'medium')
    threat_emoji = {'critical': '🔴', 'high': '🟠', 'medium': '🟡', 'low': '🟢'}.get(threat, '⚪')

    msg = f"{emoji} <b>Found {len(matches)} {cat_name} device(s)</b>\n"
    msg += f"Threat level: {threat_emoji} {threat}\n\n"

    for i, (dev, score, reason) in enumerate(matches[:10], 1):
        uid = dev.get('uid', '????').upper()
        name = dev.get('custom_name') or dev.get('ble_name') or dev.get('hostname') or dev.get('vendor') or 'Unknown'

        # Score indicator
        if score >= 0.7:
            ind = '🔴'
        elif score >= 0.4:
            ind = '🟡'
        else:
            ind = '⚪'

        msg += f"{ind} <b>[{uid}]</b> {name[:25]}\n"
        msg += f"   <i>{reason}</i>\n"

    if len(matches) > 10:
        msg += f"\n<i>...and {len(matches) - 10} more</i>\n"

    msg += f"\n<b>Actions:</b>\n"
    msg += f"<code>/info XXXX</code> - Device details\n"
    msg += f"<code>/investigate XXXX</code> - Deep scan"

    send_msg(msg)


def _score_device(dev: dict, signatures: List[dict], cat_name: str) -> tuple:
    """Score a device against signatures, return (score, reason)"""
    score = 0.0
    reasons = []

    mac = (dev.get('mac') or '').upper().replace(':', '')
    hostname = (dev.get('hostname') or '').lower()
    ble_name = (dev.get('ble_name') or '').lower()
    vendor = (dev.get('vendor') or '').lower()
    company_id = dev.get('company_id')
    dev_type = (dev.get('device_type') or '').lower()

    # Check if already classified as this type
    if dev_type == cat_name:
        score += 0.8
        reasons.append(f"Classified as {cat_name}")

    for sig in signatures:
        detection = sig.get('detection', {})

        # MAC OUI prefix match
        for prefix in detection.get('mac_oui_prefixes', []):
            prefix_clean = prefix.upper().replace(':', '')
            if mac.startswith(prefix_clean):
                score += 0.6
                reasons.append(f"MAC prefix: {prefix}")

        # BLE device name patterns
        for pattern in detection.get('ble_device_names', []):
            if fnmatch.fnmatch(ble_name, pattern.lower()) or fnmatch.fnmatch(hostname, pattern.lower()):
                score += 0.7
                reasons.append(f"Name match: {pattern}")

        # WiFi SSID patterns
        for pattern in detection.get('wifi_ssid_patterns', []):
            if fnmatch.fnmatch(hostname, pattern.lower()):
                score += 0.6
                reasons.append(f"SSID match: {pattern}")

        # BLE Company ID
        sig_cid = detection.get('ble_company_id')
        if sig_cid and company_id == sig_cid:
            score += 0.8
            reasons.append(f"BLE CID: {sig_cid}")

        # Hostname patterns
        for pattern in detection.get('hostname_patterns', []):
            if fnmatch.fnmatch(hostname, pattern.lower()):
                score += 0.5
                reasons.append(f"Hostname: {pattern}")

    # Vendor keyword matching for surveillance
    surveillance_vendors = ['flock', 'axon', 'taser', 'vigilant', 'shotspotter', 'tile']
    for sv in surveillance_vendors:
        if sv in vendor:
            score += 0.5
            reasons.append(f"Vendor: {sv}")

    reason = reasons[0] if reasons else ''
    return min(score, 1.0), reason

