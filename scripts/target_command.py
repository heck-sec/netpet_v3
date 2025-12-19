#!/usr/bin/env python3
"""
/target command - Hunt mode for finding and acting on specific device types

Commands:
  /target                     - Show active hunt status
  /target <category> find     - Scan for devices matching category  
  /target classify 1,2,3      - Bulk classify candidates by number
  /target <uid|category> jam [duration]  - Jam target(s)
  /target <uid> track         - Continuous monitoring
  /target <uid> deauth [count] - WiFi deauth attack
  /target clear               - Clear current hunt session

Categories: drone, phone, tracker, camera, car, keyfob, iot
"""

import sqlite3
import json
import re
import logging
import fnmatch
from typing import Dict, List, Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)

DB_PATH = '/opt/netpet/db/grimoire.db'


def _is_learned_category(name: str) -> bool:
    """Check if name is a learned category from category_learner"""
    try:
        from core.category_learner import get_category_by_name
        conn = sqlite3.connect(DB_PATH)
        cat = get_category_by_name(conn, name)
        conn.close()
        return cat is not None
    except Exception:
        return False


# In-memory hunt session (could persist to DB later)
_hunt_session = {
    'category': None,
    'candidates': [],  # List of (index, device_dict, score)
    'started_at': None,
    'target_uids': []  # Currently targeted UIDs
}


def handle_target(args: str, send_message, chat_id: int = None) -> None:
    """Main entry point for /target command"""
    from scripts.target_profiles import TARGET_PROFILES, get_profile, get_display_name

    args = args.strip()

    # Check for AI flag (-A, --ai, 🤖)
    use_ai = False
    ai_flags = ['-A', '-a', '--ai', '🤖', '🧠']
    for flag in ai_flags:
        if flag in args:
            use_ai = True
            args = args.replace(flag, '').strip()

    # No args - show status
    if not args:
        _show_status(send_message)
        return

    parts = args.split()
    cmd = parts[0].lower()

    # /target clear
    if cmd == 'clear':
        _clear_session(send_message)
        return

    # /target classify 1,2,3
    if cmd == 'classify':
        if len(parts) < 2:
            send_message("❌ Usage: /target classify 1,2,3")
            return
        _classify_candidates(parts[1], send_message)
        return

    # Check if first arg is a category (builtin or learned)
    is_builtin_category = cmd in TARGET_PROFILES
    is_learned_category = _is_learned_category(cmd)

    if is_builtin_category or is_learned_category:
        category = cmd
        action = parts[1].lower() if len(parts) > 1 else 'find'
        extra = parts[2:] if len(parts) > 2 else []

        if action == 'find':
            _find_devices(category, send_message, is_learned=is_learned_category, use_ai=use_ai)
        elif action == 'jam':
            duration = int(extra[0]) if extra else 30
            _jam_category(category, duration, send_message)
        else:
            send_message(f"❌ Unknown action: {action}\nTry: find, jam")
        return
    
    # Check if first arg is a UID
    uid = cmd.upper()
    if len(parts) > 1:
        action = parts[1].lower()
        extra = parts[2:] if len(parts) > 2 else []
        
        if action == 'jam':
            duration = int(extra[0]) if extra else 30
            _jam_uid(uid, duration, send_message)
        elif action == 'track':
            _track_uid(uid, send_message)
        elif action == 'deauth':
            count = int(extra[0]) if extra else 10
            _deauth_uid(uid, count, send_message)
        elif action == 'info':
            _info_uid(uid, send_message)
        else:
            send_message(f"❌ Unknown action: {action}\nTry: jam, track, deauth, info")
        return
    
    # Show help
    _show_help(send_message)


def _show_status(send_message) -> None:
    """Show current hunt session status"""
    if not _hunt_session['category']:
        send_message(
            "🎯 <b>Target Mode</b>\n\n"
            "No active hunt.\n\n"
            "<b>Start a hunt:</b>\n"
            "<code>/target drone find</code>\n"
            "<code>/target phone find</code>\n"
            "<code>/target tracker find</code>\n\n"
            "<b>Categories:</b> drone, phone, tracker, camera, car, keyfob, iot"
        )
        return
    
    from scripts.target_profiles import get_display_name
    cat_display = get_display_name(_hunt_session['category'])
    
    msg = f"🎯 <b>Active Hunt: {cat_display}</b>\n"
    msg += f"Started: {_hunt_session['started_at']}\n\n"
    
    if _hunt_session['candidates']:
        msg += f"<b>Candidates ({len(_hunt_session['candidates'])}):</b>\n"
        for idx, (_, dev, score) in enumerate(_hunt_session['candidates'][:10], 1):
            uid = dev.get('uid', '????')
            name = dev.get('hostname') or dev.get('vendor') or 'Unknown'
            msg += f"{idx}. [{uid}] {name} <i>({score:.0%})</i>\n"
        
        if len(_hunt_session['candidates']) > 10:
            msg += f"<i>...and {len(_hunt_session['candidates']) - 10} more</i>\n"
        
        msg += f"\n<b>Quick actions:</b>\n"
        msg += f"<code>/target classify 1,2,3</code> - Mark as {_hunt_session['category']}\n"
        msg += f"<code>/target {_hunt_session['category']} jam</code> - Jam all\n"
    else:
        msg += "No candidates found yet.\n"
    
    msg += f"\n<code>/target clear</code> to end hunt"
    send_message(msg)


def _find_devices(category: str, send_message, is_learned: bool = False, use_ai: bool = False) -> None:
    """Scan and score devices against target profile or learned category"""
    from scripts.target_profiles import get_profile, get_display_name

    profile = get_profile(category)

    # For learned categories without a hunt profile, use category_learner
    if not profile and is_learned:
        _find_devices_by_learned_category(category, send_message)
        return

    if not profile:
        send_message(f"❌ Unknown category: {category}")
        return

    cat_display = get_display_name(category)
    send_message(f"🔍 <b>Hunting for {cat_display}...</b>\n\nScanning all protocols...")

    # Get all recent devices from DB
    candidates = _score_devices_against_profile(category, profile)

    # Update session
    _hunt_session['category'] = category
    _hunt_session['candidates'] = candidates
    _hunt_session['started_at'] = datetime.now().strftime('%H:%M')

    if not candidates:
        send_message(f"🎯 <b>Hunt: {cat_display}</b>\n\n⚠️ No candidates found.\n\nTry running scans first:\n<code>/scan</code>\n<code>/ble scan</code>")
        return

    # Build results
    msg = f"🎯 <b>Hunt: {cat_display}</b>\n\n"
    msg += f"<b>Found {len(candidates)} candidates:</b>\n\n"

    for idx, (_, dev, score) in enumerate(candidates[:10], 1):
        uid = dev.get('uid', '????')
        name = dev.get('hostname') or dev.get('device_name') or 'Unknown'
        vendor = dev.get('vendor', '')[:15]
        signal = dev.get('rssi', dev.get('last_rssi', ''))

        # Score indicator
        if score >= 0.7:
            indicator = '🔴'  # High match
        elif score >= 0.4:
            indicator = '🟡'  # Medium
        else:
            indicator = '⚪'  # Low

        msg += f"{indicator} <b>{idx}.</b> [{uid}] {name}\n"
        if vendor:
            msg += f"    <i>{vendor}</i>"
        if signal:
            msg += f" ({signal} dBm)"
        msg += "\n"

    msg += f"\n<b>Actions:</b>\n"
    msg += f"• <code>/target classify 1,3,5</code> - Confirm as {category}\n"
    msg += f"• <code>/target XXXX jam 30</code> - Jam single target\n"
    msg += f"• <code>/target {category} jam 30</code> - Jam all candidates"

    send_message(msg)

    # AI Analysis if requested
    if use_ai:
        send_message("🤖 <i>Analyzing candidates...</i>")
        try:
            from core.ai_tools import ai_enhance_results
            # Prepare data for AI
            ai_data = {
                'category': category,
                'candidates': [
                    {
                        'uid': dev.get('uid'),
                        'name': dev.get('hostname') or dev.get('device_name'),
                        'vendor': dev.get('vendor'),
                        'mac': dev.get('mac'),
                        'signal': dev.get('rssi', dev.get('last_rssi')),
                        'score': round(score, 2),
                        'protocol': dev.get('protocol')
                    }
                    for _, dev, score in candidates[:10]
                ]
            }
            analysis = ai_enhance_results('target_find', ai_data)
            send_message(analysis)
        except Exception as e:
            logger.error(f"AI analysis failed: {e}")
            send_message(f"⚠️ AI analysis failed: {e}")


def _find_devices_by_learned_category(category: str, send_message) -> None:
    """Find devices using learned category patterns from category_learner"""
    try:
        from core.category_learner import get_devices_by_category, get_category_by_name

        conn = sqlite3.connect(DB_PATH)
        cat_info = get_category_by_name(conn, category)

        if not cat_info:
            send_message(f"❌ Unknown category: {category}")
            conn.close()
            return

        cat_display = cat_info['display_name']
        send_message(f"🔍 <b>Finding {cat_display}...</b>\n\nUsing learned patterns...")

        devices = get_devices_by_category(conn, category)
        conn.close()

        # Convert to candidates format
        candidates = [(i, d, d.get('match_score', 0.5)) for i, d in enumerate(devices)]

        # Update session
        _hunt_session['category'] = category
        _hunt_session['candidates'] = candidates
        _hunt_session['started_at'] = datetime.now().strftime('%H:%M')

        if not candidates:
            send_message(f"🎯 <b>Hunt: {cat_display}</b>\n\n⚠️ No matches found.\n\nClassify more devices to improve detection.")
            return

        # Build results
        msg = f"🎯 <b>Hunt: {cat_display}</b>\n\n"
        msg += f"<b>Found {len(candidates)} matches:</b>\n\n"

        for idx, (_, dev, score) in enumerate(candidates[:10], 1):
            uid = dev.get('uid', '????')
            name = dev.get('custom_name') or dev.get('model') or dev.get('hostname') or 'Unknown'
            vendor = (dev.get('vendor') or '')[:15]

            # Score indicator
            if score >= 0.5:
                indicator = '🔴'  # High match
            elif score >= 0.3:
                indicator = '🟡'  # Medium
            else:
                indicator = '⚪'  # Low

            msg += f"{indicator} <b>{idx}.</b> [{uid}] {name}\n"
            if vendor and vendor != 'Unknown':
                msg += f"    <i>{vendor}</i>\n"

        msg += f"\n<b>Actions:</b>\n"
        msg += f"• <code>/target XXXX jam 30</code> - Jam single target\n"
        msg += f"• <code>/target {category} jam 30</code> - Jam all"

        send_message(msg)

    except Exception as e:
        logger.error(f"Error finding by learned category: {e}")
        send_message(f"❌ Error: {e}")


def _score_devices_against_profile(category: str, profile: dict) -> List[Tuple[int, dict, float]]:
    """Score all devices against target profile, return sorted candidates"""
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get recent devices with ALL info (hostname is in device_details!)
    cursor.execute("""
        SELECT d.id, d.mac, d.ip, d.vendor, d.uid, d.last_seen,
               dd.hostname, dd.custom_name, dd.model,
               dc.device_type, dc.ownership
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE d.last_seen > datetime('now', '-24 hours')
        ORDER BY d.last_seen DESC
        LIMIT 200
    """)
    devices = [dict(row) for row in cursor.fetchall()]
    conn.close()

    candidates = []
    signals = profile.get('signals', {})

    for dev in devices:
        score = 0.0

        # WiFi signal matching
        if 'wifi' in signals:
            wifi = signals['wifi']
            hostname = (dev.get('hostname') or '').lower()
            vendor = (dev.get('vendor') or '').lower()

            # SSID/hostname pattern match
            for pattern in wifi.get('ssid_patterns', []):
                if fnmatch.fnmatch(hostname, pattern.lower()):
                    score += wifi.get('weight', 0.3) * 0.8
                    break

            # Vendor keyword match
            for kw in wifi.get('vendor_keywords', []):
                if kw.lower() in vendor:
                    score += wifi.get('weight', 0.3) * 0.6
                    break

            # OUI prefix match
            mac = dev.get('mac', '')
            for prefix in wifi.get('oui_prefixes', []):
                if mac.upper().startswith(prefix.replace(':', '')):
                    score += wifi.get('weight', 0.3)
                    break

        # BLE signal matching
        if 'ble' in signals:
            ble = signals['ble']
            name = (dev.get('device_name') or dev.get('hostname') or '').lower()

            for pattern in ble.get('name_patterns', []):
                if fnmatch.fnmatch(name, pattern.lower()):
                    score += ble.get('weight', 0.3) * 0.8
                    break

        # Also check device_type if it already matches the category
        dev_type = (dev.get('device_type') or '').lower()
        if dev_type == category.lower():
            score += 0.5  # Already classified as this type
        elif dev_type == 'iot' and category in ['iot', 'camera']:
            score += 0.3

        # Add device if it has any score (lowered threshold for broader matching)
        if score > 0.05:
            candidates.append((dev.get('id'), dev, min(score, 1.0)))

    # Sort by score descending
    candidates.sort(key=lambda x: x[2], reverse=True)
    return candidates


def _classify_candidates(nums_str: str, send_message) -> None:
    """Bulk classify candidates by their index numbers"""
    if not _hunt_session['candidates']:
        send_message("❌ No active hunt. Run /target <category> find first.")
        return

    # Parse numbers like "1,2,3" or "1 2 3"
    nums = re.split(r'[,\s]+', nums_str.strip())
    indices = []
    for n in nums:
        try:
            indices.append(int(n))
        except ValueError:
            pass

    if not indices:
        send_message("❌ No valid numbers. Usage: /target classify 1,2,3")
        return

    category = _hunt_session['category']
    classified = []

    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()

    for idx in indices:
        if 1 <= idx <= len(_hunt_session['candidates']):
            dev_id, dev, score = _hunt_session['candidates'][idx - 1]

            # Update classification
            cursor.execute("""
                INSERT OR REPLACE INTO device_classifications
                (device_id, device_type, confidence, classified_by, classified_at)
                VALUES (?, ?, ?, 'target_hunt', datetime('now'))
            """, (dev_id, category, min(score + 0.2, 0.95)))

            classified.append(f"[{dev.get('uid', '????')}] → {category}")

    conn.commit()
    conn.close()

    if classified:
        from scripts.target_profiles import get_display_name
        cat_display = get_display_name(category)
        send_message(f"✅ <b>Classified as {cat_display}:</b>\n" + "\n".join(classified))
    else:
        send_message("❌ No valid candidates at those positions.")


def _jam_uid(uid: str, duration: int, send_message) -> None:
    """Jam a specific device by UID - with recommendations if hardware unavailable"""
    from scripts.target_profiles import TARGET_PROFILES

    # Get device info
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.mac, d.vendor, dc.device_type
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE UPPER(d.uid) = UPPER(?)
    """, (uid,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        send_message(f"❌ Device [{uid}] not found")
        return

    mac, vendor, dev_type = row['mac'], row['vendor'] or 'Unknown', row['device_type'] or 'unknown'

    # Try actual jam via TargetActions
    try:
        from scripts.target_actions import TargetActions
        actions = TargetActions()

        if actions.hackrf_available or actions.yardstick_available:
            # Actually attempt jam
            result = actions.jam_rf(2400, duration)  # Default to 2.4GHz
            if result.get('success'):
                send_message(f"🔇 <b>Jamming [{uid}]</b> for {duration}s...")
                return
    except ImportError:
        pass

    # No hardware - give recommendations
    msg = f"""⚠️ <b>Jam Failed - Hardware Required</b>

<b>Target:</b> [{uid}] {mac}
<b>Vendor:</b> {vendor}
<b>Type:</b> {dev_type}

<b>📡 Manual Jamming Options:</b>

<b>WiFi (2.4/5GHz):</b>
• Flipper: Apps → WiFi → Deauth
• HackRF: <code>hackrf_transfer -t /dev/zero -f 2437000000 -s 10000000</code>
• ESP32: Load Marauder firmware

<b>RF (315/433MHz):</b>
• Flipper: Sub-GHz → Read → Hold TX
• YARD Stick: <code>rfcat -r</code> then TX on freq
• HackRF: <code>hackrf_transfer -f 315000000</code>

<b>BLE:</b>
• ESP32: BLE spam attack
• nRF51822: Use btlejack

<b>Recommended frequencies for {dev_type}:</b>"""

    # Add type-specific recommendations
    profile = TARGET_PROFILES.get(dev_type, {})
    if 'signals' in profile:
        if 'wifi' in profile['signals']:
            msg += "\n• WiFi: 2.4GHz (ch 1,6,11) or 5GHz"
        if 'rf' in profile['signals']:
            freqs = profile['signals']['rf'].get('frequencies', [])
            if freqs:
                msg += f"\n• RF: {', '.join(str(f) + 'MHz' for f in freqs)}"
    else:
        msg += "\n• WiFi: 2.4GHz (channels 1, 6, 11)"
        msg += "\n• US Keyfob: 315MHz"

    send_message(msg)


def _jam_category(category: str, duration: int, send_message) -> None:
    """Jam all candidates in current hunt"""
    if not _hunt_session['candidates']:
        send_message(f"❌ No candidates to jam. Run /target {category} find first.")
        return

    from scripts.target_profiles import get_display_name
    cat_display = get_display_name(category)

    uids = [dev.get('uid', '????') for _, dev, _ in _hunt_session['candidates'][:5]]
    send_message(f"⚠️ <b>Jamming {len(uids)} {cat_display} targets</b> for {duration}s...\n\nTargets: {', '.join(uids)}")
    # TODO: Implement actual jamming
    send_message(f"🔇 Jamming complete (simulated - hardware integration pending)")


def _deauth_uid(uid: str, count: int, send_message) -> None:
    """WiFi deauth attack on specific device"""
    # Find device MAC
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("SELECT mac, ip FROM devices WHERE uid = ?", (uid,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        send_message(f"❌ Device [{uid}] not found")
        return

    mac = row[0]
    send_message(f"⚡ <b>Deauth Attack</b>\n\nTarget: [{uid}] {mac}\nPackets: {count}\n\n<i>Sending...</i>")

    try:
        from core.wifi_attacker import WiFiAttacker
        attacker = WiFiAttacker()
        # Need to find the AP this device is connected to
        # For now, broadcast deauth
        result = attacker.deauth_attack(mac, None, count)
        if result.get('success'):
            send_message(f"✅ Deauth sent to {mac}")
        else:
            send_message(f"❌ Deauth failed: {result.get('error')}")
    except Exception as e:
        send_message(f"❌ Deauth error: {e}")


def _track_uid(uid: str, send_message) -> None:
    """Start continuous tracking of a device"""
    send_message(f"📡 <b>Tracking [{uid}]</b>\n\n<i>Continuous monitoring started. Updates will be sent on signal changes.</i>\n\n/target clear to stop.")
    _hunt_session['target_uids'].append(uid)


def _info_uid(uid: str, send_message) -> None:
    """Show detailed info about a device"""
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.*, dc.device_type, dc.device_model, dc.confidence
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE d.uid = ?
    """, (uid,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        send_message(f"❌ Device [{uid}] not found")
        return

    dev = dict(row)
    msg = f"🎯 <b>Target Info: [{uid}]</b>\n\n"
    msg += f"<b>MAC:</b> <code>{dev.get('mac')}</code>\n"
    msg += f"<b>Vendor:</b> {dev.get('vendor', 'Unknown')}\n"
    msg += f"<b>Hostname:</b> {dev.get('hostname', '-')}\n"
    msg += f"<b>IP:</b> {dev.get('ip', '-')}\n"
    msg += f"<b>Type:</b> {dev.get('device_type', 'unknown')}\n"
    msg += f"<b>Last seen:</b> {dev.get('last_seen', '-')}\n"
    send_message(msg)


def _clear_session(send_message) -> None:
    """Clear hunt session"""
    global _hunt_session
    _hunt_session = {
        'category': None,
        'candidates': [],
        'started_at': None,
        'target_uids': []
    }
    send_message("🎯 Hunt session cleared.")


def _show_help(send_message) -> None:
    """Show help message"""
    send_message(
        "🎯 <b>/target - Hunt Mode</b>\n\n"
        "<b>Find targets:</b>\n"
        "<code>/target drone find</code>\n"
        "<code>/target phone find</code>\n"
        "<code>/target tracker find</code>\n\n"
        "<b>Actions:</b>\n"
        "<code>/target classify 1,2,3</code> - Bulk classify\n"
        "<code>/target XXXX jam 30</code> - Jam for 30s\n"
        "<code>/target XXXX deauth 20</code> - WiFi deauth\n"
        "<code>/target XXXX track</code> - Monitor\n"
        "<code>/target XXXX info</code> - Details\n\n"
        "<b>Categories:</b>\ndrone, phone, tracker, camera, car, keyfob, iot"
    )

