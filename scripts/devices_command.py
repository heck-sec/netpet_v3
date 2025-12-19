"""
NetPet /devices command - Device listing and management

Usage:
    /devices              → Show YOUR network (personal devices you care about)
    /devices online       → All devices currently online (seen < 10 min)
    /devices offline      → All devices currently offline
    /devices all          → Everything including containers
    /devices <category>   → Filter by type: iot, phone, router, computer, etc.
    /devices unknown      → Unclassified devices
    /devices history      → Show devices by date/time
    /devices [page]       → Paginate results
"""

import sqlite3
import sys
from typing import List, Dict, Optional, Callable
from datetime import datetime, timedelta

# Valid filters (ownership, device_type, or special)
VALID_FILTERS = [
    'online', 'offline', 'all', 'home',  # Status filters
    'personal', 'work', 'friend', 'enemy',  # Ownership
    'unknown', 'blocked',  # Special
    # Device types
    'iot', 'phone', 'mobile', 'computer', 'laptop', 'desktop',
    'router', 'network', 'gaming', 'pentest', 'netpet',
    'camera', 'tv', 'speaker', 'tablet', 'printer'
]


def _is_learned_category(name: str, get_db: Callable) -> bool:
    """Check if name is a learned category"""
    try:
        from core.category_learner import get_category_by_name
        conn = get_db()
        if conn:
            cat = get_category_by_name(conn, name)
            return cat is not None
    except Exception:
        pass
    return False


def _get_learned_category_names(get_db: Callable) -> List[str]:
    """Get list of active learned category names"""
    try:
        from core.category_learner import get_all_categories
        conn = get_db()
        if conn:
            cats = get_all_categories(conn)
            return [c['name'] for c in cats]
    except Exception:
        pass
    return []


def handle_devices_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /devices command"""

    # Check for AI flag (-A, --ai, 🤖)
    use_ai = False
    ai_flags = ['-A', '-a', '--ai', '🤖', '🧠']
    clean_args = []
    for arg in args:
        if arg in ai_flags:
            use_ai = True
        else:
            clean_args.append(arg)
    args = clean_args

    # Check for history subcommand first
    if args and args[0].lower() == 'history':
        handle_devices_history(args[1:], send_msg, get_db)
        return

    filter_type = None
    page = 1
    per_page = 10

    if args:
        arg0 = args[0].lower()
        if arg0.isdigit():
            page = int(arg0)
        elif arg0 in VALID_FILTERS or _is_learned_category(arg0, get_db):
            filter_type = arg0
            if len(args) > 1 and args[1].isdigit():
                page = int(args[1])
        else:
            # Show helpful error with all options including learned categories
            learned_cats = _get_learned_category_names(get_db)
            learned_list = ", ".join(learned_cats) if learned_cats else "none yet"
            send_msg(
                "❌ Unknown filter\n\n"
                "<b>Usage:</b>\n"
                "<code>/devices</code> - Your network\n"
                "<code>/devices online</code> - Currently online\n"
                "<code>/devices offline</code> - Currently offline\n"
                "<code>/devices all</code> - Everything\n"
                "<code>/devices iot</code> - IoT devices\n"
                "<code>/devices phone</code> - Phones\n"
                "<code>/devices router</code> - Routers\n"
                "<code>/devices unknown</code> - Unclassified\n"
                "<code>/devices history</code> - By date\n\n"
                f"<b>Learned:</b> {learned_list}"
            )
            return

    offset = (page - 1) * per_page
    conn = get_db()
    if not conn:
        send_msg("❌ Database connection failed")
        return

    conn.row_factory = sqlite3.Row

    # Get devices based on filter
    if filter_type == 'online':
        devices, total = _get_online_devices(conn, per_page, offset)
        title = "🟢 Online Devices"
    elif filter_type == 'offline':
        devices, total = _get_offline_devices(conn, per_page, offset)
        title = "⚪ Offline Devices"
    elif filter_type == 'all':
        devices, total = _get_all_devices(conn, per_page, offset, include_containers=True)
        title = "📋 All Devices"
    elif filter_type == 'unknown':
        devices, total = _get_unknown_devices(conn, per_page, offset)
        title = "❓ Unknown Devices"
    elif filter_type == 'home':
        devices, total = _get_home_devices(conn, per_page, offset)
        title = "🏡 Devices at Home"
    elif filter_type:
        devices, total = _get_devices_by_filter(conn, filter_type, per_page, offset)
        title = f"🏷️ {filter_type.title()} Devices"
    else:
        devices, total = _get_your_network_devices(conn, per_page, offset)
        title = "🏠 Your Network"

    total_pages = (total + per_page - 1) // per_page if total > 0 else 1

    if not devices:
        if page > 1 and total > 0:
            msg = f"📄 Page {page} is out of range\n\n"
            msg += f"Total: {total}\nPages: {total_pages}\n\n"
            msg += f"Try: <code>/devices {filter_type + ' ' if filter_type else ''}{total_pages}</code>"
        else:
            msg = f"No {filter_type if filter_type else 'network'} devices found"
        send_msg(msg)
        conn.close()
        return

    # Build message
    message = f"<b>{title}</b>\nPage {page}/{total_pages} ({total} total)\n\n"

    for device in devices:
        message += _format_device(device, conn)

    if total_pages > 1:
        nav = f"/devices {filter_type + ' ' if filter_type else ''}{page+1}"
        message += f"\n<i>Page {page}/{total_pages} - <code>{nav}</code></i>"

    # Add helpful hints for default view
    if not filter_type:
        message += "\n<i>💡 /devices home (at home) · /devices online (all active)</i>"

    conn.close()
    send_msg(message)

    # AI Analysis if requested
    if use_ai and devices:
        send_msg("🤖 <i>Analyzing devices...</i>")
        try:
            from core.ai_tools import ai_enhance_results
            import logging
            logger = logging.getLogger('netpet.devices')

            # Prepare device data for AI
            ai_data = {
                'filter': filter_type or 'your_network',
                'total_count': total,
                'page': page,
                'devices': [
                    {
                        'uid': d.get('uid'),
                        'mac': d.get('mac'),
                        'hostname': d.get('hostname') or d.get('custom_name'),
                        'vendor': d.get('vendor') or d.get('oui'),
                        'device_type': d.get('device_type'),
                        'ownership': d.get('ownership'),
                        'last_seen': d.get('last_seen'),
                        'ip': d.get('ip')
                    }
                    for d in devices
                ]
            }
            analysis = ai_enhance_results('devices_list', ai_data)
            send_msg(analysis)
        except Exception as e:
            logger.error(f"AI analysis failed: {e}")
            send_msg(f"⚠️ AI analysis failed: {e}")


def _get_your_network_devices(conn, limit: int, offset: int):
    """Get devices classified as personal, infrastructure, or netpet (exclude containers)"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.*, dc.device_type, dc.ownership, dc.confidence,
               dd.custom_name, dd.model, dd.oui, dd.hostname as hostname_override
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE (dc.ownership IN ('personal', 'work')
           OR dc.device_type IN ('netpet', 'infrastructure', 'network'))
           AND COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
        ORDER BY d.last_seen DESC
        LIMIT ? OFFSET ?
    """, (limit, offset))
    devices = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE (dc.ownership IN ('personal', 'work')
           OR dc.device_type IN ('netpet', 'infrastructure', 'network'))
           AND COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
    """)
    total = cursor.fetchone()[0]
    return devices, total


def _get_online_devices(conn, limit: int, offset: int):
    """Get PHYSICAL devices seen in the last 10 minutes (real devices only, not raw signals)"""
    cursor = conn.cursor()
    threshold = (datetime.now() - timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')

    cursor.execute("""
        SELECT d.*, dc.device_type, dc.ownership, dc.confidence,
               dd.custom_name, dd.model, dd.oui, dd.hostname as hostname_override
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE d.last_seen >= ?
          AND COALESCE(d.is_physical, 0) = 1
          AND COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
        ORDER BY d.last_seen DESC
        LIMIT ? OFFSET ?
    """, (threshold, limit, offset))
    devices = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE d.last_seen >= ?
          AND COALESCE(d.is_physical, 0) = 1
          AND COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
    """, (threshold,))
    total = cursor.fetchone()[0]
    return devices, total


def _get_offline_devices(conn, limit: int, offset: int):
    """Get PHYSICAL devices NOT seen in last 10 minutes"""
    cursor = conn.cursor()
    threshold = (datetime.now() - timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')

    cursor.execute("""
        SELECT d.*, dc.device_type, dc.ownership, dc.confidence,
               dd.custom_name, dd.model, dd.oui, dd.hostname as hostname_override
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE (d.last_seen < ? OR d.last_seen IS NULL)
          AND COALESCE(d.is_physical, 0) = 1
          AND COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
        ORDER BY d.last_seen DESC
        LIMIT ? OFFSET ?
    """, (threshold, limit, offset))
    devices = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE (d.last_seen < ? OR d.last_seen IS NULL)
          AND COALESCE(d.is_physical, 0) = 1
          AND COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
    """, (threshold,))
    total = cursor.fetchone()[0]
    return devices, total


def _get_unknown_devices(conn, limit: int, offset: int):
    """Get devices with no or unknown classification"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.*, dc.device_type, dc.ownership, dc.confidence,
               dd.custom_name, dd.model, dd.oui, dd.hostname as hostname_override
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE dc.device_type IS NULL OR dc.device_type = 'unknown'
        ORDER BY d.last_seen DESC
        LIMIT ? OFFSET ?
    """, (limit, offset))
    devices = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE dc.device_type IS NULL OR dc.device_type = 'unknown'
    """)
    total = cursor.fetchone()[0]
    return devices, total


def _get_home_devices(conn, limit: int, offset: int):
    """Get devices associated with home location/network - currently online AND personal/known"""
    cursor = conn.cursor()
    threshold = (datetime.now() - timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S')

    # Home devices = online + (personal/network/netpet) OR at home location
    cursor.execute("""
        SELECT d.*, dc.device_type, dc.ownership, dc.confidence,
               dd.custom_name, dd.model, dd.oui, dd.hostname as hostname_override
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE d.last_seen >= ?
          AND (dc.ownership IN ('personal', 'work', 'friend')
               OR dc.device_type IN ('netpet', 'network', 'router'))
          AND COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
        ORDER BY d.last_seen DESC
        LIMIT ? OFFSET ?
    """, (threshold, limit, offset))
    devices = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT COUNT(*) FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE d.last_seen >= ?
          AND (dc.ownership IN ('personal', 'work', 'friend')
               OR dc.device_type IN ('netpet', 'network', 'router'))
          AND COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
    """, (threshold,))
    total = cursor.fetchone()[0]
    return devices, total


def _get_devices_by_filter(conn, filter_type: str, limit: int, offset: int):
    """Get devices by ownership, device_type, OR learned category patterns"""
    cursor = conn.cursor()

    # First try exact match on ownership or device_type
    cursor.execute("""
        SELECT d.*, dc.device_type, dc.ownership, dc.confidence,
               dd.custom_name, dd.model, dd.oui, dd.hostname as hostname_override
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE dc.ownership = ? OR dc.device_type = ?
        ORDER BY d.last_seen DESC
    """, (filter_type, filter_type))
    exact_devices = [dict(row) for row in cursor.fetchall()]

    # Also try learned category patterns
    try:
        from core.category_learner import get_devices_by_category
        pattern_devices = get_devices_by_category(conn, filter_type)

        # Merge: pattern_devices that aren't already in exact_devices
        exact_ids = {d['id'] for d in exact_devices}
        for pd in pattern_devices:
            if pd['id'] not in exact_ids:
                # Convert to same format
                pd['hostname_override'] = pd.get('hostname')
                exact_devices.append(pd)
    except Exception:
        pass  # Category learner not available, use exact matches only

    # Sort by last_seen and paginate
    exact_devices.sort(key=lambda x: x.get('last_seen', ''), reverse=True)
    total = len(exact_devices)
    devices = exact_devices[offset:offset + limit]

    return devices, total


def _get_all_devices(conn, limit: int, offset: int, include_containers: bool = False):
    """Get all devices"""
    cursor = conn.cursor()

    if include_containers:
        cursor.execute("""
            SELECT d.*, dc.device_type, dc.ownership, dc.confidence,
                   dd.custom_name, dd.model, dd.oui, dd.hostname as hostname_override
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
        devices = [dict(row) for row in cursor.fetchall()]
        cursor.execute("SELECT COUNT(*) FROM devices")
    else:
        cursor.execute("""
            SELECT d.*, dc.device_type, dc.ownership, dc.confidence,
                   dd.custom_name, dd.model, dd.oui, dd.hostname as hostname_override
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_details dd ON d.id = dd.device_id
            WHERE COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
            ORDER BY d.last_seen DESC
            LIMIT ? OFFSET ?
        """, (limit, offset))
        devices = [dict(row) for row in cursor.fetchall()]
        cursor.execute("""
            SELECT COUNT(*) FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE COALESCE(dc.device_type, '') NOT IN ('container', 'virtual')
        """)

    total = cursor.fetchone()[0]
    return devices, total


def _format_device(device: Dict, conn) -> str:
    """Format a single device for display"""
    from datetime import datetime, timezone

    EMOJI = {
        'laptop': '💻', 'desktop': '🖥️', 'computer': '💻',
        'mobile': '📱', 'phone': '📱', 'tablet': '📱',
        'iot': '🔌', 'network': '🌐', 'router': '🌐',
        'gaming': '🎮', 'container': '🐳', 'docker': '🐳',
        'netpet': '🤖', 'pentest': '🔓', 'unknown': '❓'
    }

    device_type = device.get('device_type', 'unknown')
    emoji = EMOJI.get(device_type, '❓')
    uid = str(device.get('uid', '????')).upper()
    mac = device.get('mac', 'unknown')

    # Use manual override (oui) if set, otherwise auto-detected vendor
    vendor_override = device.get('oui')
    vendor_auto = device.get('vendor')
    vendor = vendor_override or vendor_auto or 'Unknown'
    # Strip quotes if present (from quoted input)
    if vendor.startswith('"') and vendor.endswith('"'):
        vendor = vendor[1:-1]

    # Use hostname override if set
    hostname_override = device.get('hostname_override')
    hostname = hostname_override or device.get('hostname') or device_type

    ip = device.get('ip', 'N/A')
    last_seen = device.get('last_seen', 'Never')

    # Status based on last_seen (🟢 < 5min, 🟡 < 1hr, ⚪ older)
    status = "⚪"
    if last_seen and last_seen != 'Never':
        try:
            ls = str(last_seen)
            # Handle ISO format with timezone (2025-12-09T12:50:01-06:00)
            if 'T' in ls:
                # Strip timezone info for naive comparison
                if '+' in ls:
                    ls = ls.split('+')[0]
                elif ls.count('-') > 2:  # Has negative timezone like -06:00
                    # Find the timezone part (last - followed by HH:MM)
                    parts = ls.rsplit('-', 1)
                    if ':' in parts[-1] and len(parts[-1]) == 5:
                        ls = parts[0]
                dt = datetime.fromisoformat(ls)
            else:
                dt = datetime.strptime(ls[:19], '%Y-%m-%d %H:%M:%S')

            now = datetime.now()
            time_ago = (now - dt).total_seconds()

            if time_ago < 300:      # 5 min
                status = "🟢"
            elif time_ago < 3600:   # 1 hour
                status = "🟡"
            else:
                status = "⚪"
        except Exception as e:
            pass  # Keep ⚪ on parse error

    ownership = device.get('ownership', '')
    own_tag = f" [{ownership}]" if ownership else ""
    custom_name = device.get('custom_name') or device.get('model')

    # Use custom name if available, otherwise use device type
    display_name = custom_name if custom_name else (hostname if hostname != device_type else device_type)

    return (
        f"{emoji} <b>[{uid}]</b> {status}\n"
        f"   <code>{mac}</code>\n"
        f"   {display_name}{own_tag}\n"
        f"   {vendor} | {ip}\n\n"
    )


def handle_devices_history(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /devices history subcommand"""
    from datetime import datetime, timedelta

    conn = get_db()
    if not conn:
        send_msg("❌ Database connection failed")
        return

    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Default: last 24 hours
    if not args:
        since = datetime.now() - timedelta(hours=24)
        time_str = "24 hours"
    else:
        # Parse time argument
        arg = args[0].lower()
        if arg.endswith('h'):
            hours = int(arg[:-1])
            since = datetime.now() - timedelta(hours=hours)
            time_str = f"{hours} hours"
        elif arg.endswith('d'):
            days = int(arg[:-1])
            since = datetime.now() - timedelta(days=days)
            time_str = f"{days} days"
        else:
            since = datetime.now() - timedelta(hours=24)
            time_str = "24 hours"

    cursor.execute("""
        SELECT d.*, dc.device_type, dc.ownership
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE d.last_seen >= ?
        ORDER BY d.last_seen DESC
        LIMIT 20
    """, (since.isoformat(),))

    devices = cursor.fetchall()
    conn.close()

    if not devices:
        send_msg(f"No devices seen in the last {time_str}")
        return

    message = f"📅 <b>Devices (last {time_str})</b>\n\n"
    for d in devices:
        uid = str(d['uid']).upper() if d['uid'] else '????'
        dtype = d['device_type'] or 'unknown'
        message += f"[{uid}] {dtype} - {d['last_seen'][:16]}\n"

    send_msg(message)


# Helper functions for telegram_bot.py compatibility
def get_device_by_uid(uid: str, get_db: Callable) -> Optional[Dict]:
    """Get device by UID"""
    conn = get_db()
    if not conn:
        return None
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM devices WHERE UPPER(uid) = UPPER(?)", (uid,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_device_by_mac(mac: str, get_db: Callable) -> Optional[Dict]:
    """Get device by MAC"""
    conn = get_db()
    if not conn:
        return None
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM devices WHERE UPPER(mac) = UPPER(?)", (mac,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def resolve_device(uid_or_mac: str, get_db: Callable) -> Optional[Dict]:
    """Universal device resolver - accepts UID or MAC"""
    if not uid_or_mac:
        return None

    clean = uid_or_mac.replace(':', '').replace('-', '').upper().strip()

    if len(clean) == 4:
        return get_device_by_uid(clean, get_db)
    elif len(clean) == 12:
        device = get_device_by_mac(uid_or_mac, get_db)
        if device:
            return device
        return get_device_by_uid(clean[-4:], get_db)

    device = get_device_by_mac(uid_or_mac, get_db)
    return device if device else get_device_by_uid(clean, get_db)

