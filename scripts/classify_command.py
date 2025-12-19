"""
Classify Command Handler - Device classification with category validation

Usage:
    /classify <uid> <category> [-t type] [-n name] [-p|-w|-g]

Args:
    <uid>      - Device UID (4 hex chars) or MAC address
    <category> - REQUIRED, must be from official category list

Flags:
    -c <cat>   - Category (optional, can use positional)
    -t <type>  - Device type/model (e.g., console, laptop, router)
    -n <name>  - Custom name (e.g., PlayStation 5, iPhone 14)
    -p         - Personal ownership
    -w         - Work ownership
    -g         - Guest ownership

Examples:
    /classify 3FBB gaming                    → gaming
    /classify 3FBB gaming -p                 → gaming [personal]
    /classify 3FBB gaming -t console -p      → gaming/console [personal]
    /classify 3FBB gaming -t console -n PlayStation 5 -p
"""

import sqlite3
from typing import List, Callable, Optional, Dict
from difflib import get_close_matches

DB_PATH = "/opt/netpet/db/grimoire.db"

# Official categories - user can add more via /category add
VALID_CATEGORIES = [
    'computer', 'mobile', 'tablet', 'gaming', 'iot', 'network',
    'infrastructure', 'netpet', 'pentest', 'media', 'wearable', 'camera'
]

OWNERSHIP_FLAGS = {'-p': 'personal', '-w': 'work', '-g': 'guest'}

CATEGORY_EMOJIS = {
    'computer': '💻', 'mobile': '📱', 'tablet': '📱', 'gaming': '🎮',
    'iot': '🔌', 'network': '🌐', 'infrastructure': '🏗️', 'netpet': '🤖',
    'pentest': '🔓', 'media': '📺', 'wearable': '⌚', 'camera': '📷',
    'unknown': '❓'
}


def _link_ble_fingerprints(mac: str, device_id: int) -> int:
    """Link BLE fingerprints matching this MAC to the device"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row

        # Find fingerprints that have this MAC in their all_macs list
        cursor = conn.execute("SELECT id, all_macs FROM ble_fingerprints WHERE device_id IS NULL")
        linked = 0

        for row in cursor.fetchall():
            import json
            macs = json.loads(row['all_macs'] or '[]')
            # Check if MAC matches (case-insensitive)
            if any(m.upper() == mac.upper() for m in macs):
                conn.execute(
                    "UPDATE ble_fingerprints SET device_id = ?, confidence = MIN(0.95, confidence + 0.1) WHERE id = ?",
                    (device_id, row['id'])
                )
                linked += 1

        conn.commit()
        conn.close()
        return linked
    except Exception:
        return 0


def handle_classify_command(args: List[str], send_msg: Callable, get_db: Callable, resolve_device: Callable) -> None:
    """Handle /classify command"""
    if len(args) < 2:
        _show_help(send_msg)
        return

    # Parse arguments
    parsed = _parse_args(args)
    identifier = parsed['identifier']
    category = parsed['category']
    device_type = parsed['device_type']
    custom_name = parsed['custom_name']
    ownership = parsed['ownership']

    if not identifier:
        send_msg("❌ No device identifier found\nProvide a UID (e.g., 3FBB) or MAC address")
        return

    if not category:
        send_msg("❌ No category specified\n\nValid categories: " + ", ".join(VALID_CATEGORIES))
        return

    # Validate category
    if category.lower() not in VALID_CATEGORIES:
        suggestion = _suggest_category(category)
        if suggestion:
            send_msg(f"❌ Category '<b>{category}</b>' is not valid.\n\nDid you mean '<b>{suggestion}</b>'?\n\n"
                    f"Or use <code>/category add {category}</code> to add it.")
        else:
            send_msg(f"❌ Category '<b>{category}</b>' is not valid.\n\n"
                    f"Valid categories: {', '.join(VALID_CATEGORIES)}\n\n"
                    f"Use <code>/category add {category}</code> to add a new category.")
        return

    # Resolve device
    device = resolve_device(identifier)
    if not device:
        send_msg(f"❌ Device <code>{identifier}</code> not found")
        return

    # Perform classification
    _classify_device(device, category.lower(), device_type, custom_name, ownership, send_msg, get_db)


def _show_help(send_msg: Callable):
    """Show classify help"""
    send_msg(
        "❌ Usage: /classify &lt;uid&gt; &lt;category&gt; [-t type] [-n name] [-p|-w|-g]\n\n"
        "<b>Categories:</b>\n"
        "• <code>computer</code> 💻  • <code>mobile</code> 📱\n"
        "• <code>tablet</code> 📱   • <code>gaming</code> 🎮\n"
        "• <code>iot</code> 🔌      • <code>network</code> 🌐\n"
        "• <code>media</code> 📺    • <code>netpet</code> 🤖\n\n"
        "<b>Flags:</b>\n"
        "• <code>-t</code> = type (console, laptop, router...)\n"
        "• <code>-n</code> = name (PlayStation 5, iPhone 14...)\n"
        "• <code>-p</code> = personal\n"
        "• <code>-w</code> = work\n"
        "• <code>-g</code> = guest\n\n"
        "<b>Examples:</b>\n"
        "<code>/classify 3FBB gaming -t console -n PlayStation 5 -p</code>\n"
        "<code>/classify F7D1 mobile -n iPhone 14 -p</code>"
    )


def _suggest_category(invalid_cat: str) -> Optional[str]:
    """Suggest a similar valid category"""
    matches = get_close_matches(invalid_cat.lower(), VALID_CATEGORIES, n=1, cutoff=0.5)
    return matches[0] if matches else None


def _parse_args(args: List[str]) -> Dict:
    """Parse classify arguments into structured dict"""
    result = {
        'identifier': None,
        'category': None,
        'device_type': None,
        'custom_name': None,
        'ownership': None
    }

    i = 0
    while i < len(args):
        arg = args[i]
        arg_lower = arg.lower()

        # Handle flags with values
        if arg_lower == '-c' and i + 1 < len(args):
            result['category'] = args[i + 1]
            i += 2
            continue

        if arg_lower == '-t' and i + 1 < len(args):
            # Collect type until next flag or end
            type_parts = []
            i += 1
            while i < len(args) and not args[i].startswith('-'):
                type_parts.append(args[i])
                i += 1
            result['device_type'] = " ".join(type_parts)
            continue

        if arg_lower == '-n' and i + 1 < len(args):
            # Collect name until next flag or end
            name_parts = []
            i += 1
            while i < len(args) and not args[i].startswith('-'):
                # Handle quoted strings
                part = args[i]
                if part.startswith('"'):
                    part = part[1:]
                if part.endswith('"'):
                    part = part[:-1]
                name_parts.append(part)
                i += 1
            result['custom_name'] = " ".join(name_parts)
            continue

        # Check ownership flags
        if arg_lower in OWNERSHIP_FLAGS:
            result['ownership'] = OWNERSHIP_FLAGS[arg_lower]
            i += 1
            continue

        # Check if UID (4 hex chars) or MAC
        if not result['identifier']:
            if len(arg) == 4 and all(c in '0123456789ABCDEFabcdef' for c in arg):
                result['identifier'] = arg.upper()
                i += 1
                continue
            elif ':' in arg:
                result['identifier'] = arg.upper()
                i += 1
                continue

        # Check if category (positional, after identifier)
        if result['identifier'] and not result['category']:
            result['category'] = arg
            i += 1
            continue

        i += 1

    return result


def _classify_device(device: Dict, category: str, device_type: Optional[str],
                     custom_name: Optional[str], ownership: Optional[str],
                     send_msg: Callable, get_db: Callable):
    """Perform device classification

    Args:
        category: Official category (gaming, mobile, etc.) -> device_classifications.device_type
        device_type: Specific type (console, laptop) -> device_details.model
        custom_name: Friendly name (PlayStation 5) -> device_details.custom_name
    """
    mac = device['mac']
    device_id = device['id']

    try:
        from core.classification_writer import write_classification

        success = write_classification(
            device_id=device_id,
            device_type=category,  # category goes to device_type
            confidence=1.0,
            source='user_classify',
            ownership=ownership,
            force_lock=True
        )

        if not success:
            send_msg("❌ Failed to write classification")
            return

        # Update device_details for type and name
        if device_type or custom_name:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO device_details (device_id, model, custom_name, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(device_id) DO UPDATE SET
                    model = COALESCE(?, device_details.model),
                    custom_name = COALESCE(?, device_details.custom_name),
                    updated_at = CURRENT_TIMESTAMP
            """, (device_id, device_type, custom_name, device_type, custom_name))
            conn.commit()
            conn.close()

        # Link BLE fingerprints to this device
        fp_linked = _link_ble_fingerprints(mac, device_id)

        # Build success message
        emoji = CATEGORY_EMOJIS.get(category, '✅')
        msg = f"{emoji} <b>Device Classified</b>\n\n"
        msg += f"<b>UID:</b> <code>{device['uid']}</code>\n"
        if custom_name:
            msg += f"<b>Name:</b> {custom_name}\n"
        msg += f"<b>Category:</b> {category} 🔒\n"
        if device_type:
            msg += f"<b>Type:</b> {device_type}\n"
        if ownership:
            msg += f"<b>Ownership:</b> {ownership}\n"
        if fp_linked > 0:
            msg += f"<b>🔗 BLE Fingerprints Linked:</b> {fp_linked}\n"

        # Try pattern detection
        _detect_similar(device, category, ownership, custom_name, mac, msg, send_msg)

    except ImportError:
        # Fallback without classification_writer
        _fallback_classify(device, category, device_type, custom_name, ownership, send_msg, get_db)
    except Exception as e:
        send_msg(f"❌ Failed to classify: {e}")


def _detect_similar(device: Dict, device_type: str, ownership: Optional[str],
                   purpose: Optional[str], mac: str, msg: str, send_msg: Callable):
    """Try to detect similar devices using pattern engine"""
    try:
        from core.pattern_engine import PatternEngine
        pattern_engine = PatternEngine(DB_PATH)

        classification = {
            'device_type': device_type,
            'ownership': ownership,
            'purpose': purpose
        }

        pattern = pattern_engine.extract_pattern(device, classification)
        similar = pattern_engine.find_similar_devices(pattern, min_score=0.6)

        if similar and len(similar) > 1:
            msg += f"\n🔍 <b>Pattern Detected!</b>\n"
            msg += f"Found {len(similar)-1} similar device(s):\n"
            for sim_device, score in similar[:4]:
                if sim_device['mac'] != mac:
                    msg += f"  • [{sim_device['uid']}] {sim_device.get('hostname', 'unknown')} ({int(score*100)}%)\n"
            if len(similar) > 4:
                msg += f"  • ...and {len(similar)-4} more\n"
            msg += f"\n💡 Use <code>/review</code> to classify similar"

        send_msg(msg)
    except ImportError:
        send_msg(msg)


def _fallback_classify(device: Dict, category: str, device_type: Optional[str],
                      custom_name: Optional[str], ownership: Optional[str],
                      send_msg: Callable, get_db: Callable):
    """Fallback classification when core modules unavailable"""
    device_id = device['id']

    conn = get_db()
    cursor = conn.cursor()

    # Write category to device_classifications
    cursor.execute("""
        INSERT INTO device_classifications (device_id, device_type, confidence, classified_by, is_locked, ownership)
        VALUES (?, ?, 1.0, 'user', 1, ?)
        ON CONFLICT(device_id) DO UPDATE SET
            device_type = excluded.device_type,
            confidence = 1.0,
            classified_by = 'user',
            is_locked = 1,
            ownership = COALESCE(excluded.ownership, device_classifications.ownership),
            classified_at = CURRENT_TIMESTAMP
    """, (device_id, category, ownership))

    # Write type and name to device_details
    if device_type or custom_name:
        cursor.execute("""
            INSERT INTO device_details (device_id, model, custom_name, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(device_id) DO UPDATE SET
                model = COALESCE(?, device_details.model),
                custom_name = COALESCE(?, device_details.custom_name),
                updated_at = CURRENT_TIMESTAMP
        """, (device_id, device_type, custom_name, device_type, custom_name))

    conn.commit()
    conn.close()

    emoji = CATEGORY_EMOJIS.get(category, '✅')
    msg = f"{emoji} [{device['uid']}] → <b>{category}</b> 🔒"
    if device_type:
        msg += f" ({device_type})"
    if custom_name:
        msg += f"\n📛 {custom_name}"
    if ownership:
        msg += f" [{ownership}]"
    send_msg(msg)

