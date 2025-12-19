"""
NetPet /claim and /unclaim commands - Device ownership management

Usage:
    /claim              → Show claimed devices
    /claim <uid>        → Claim device
    /claim <uid> -r borrowed  → Set relationship
    /claim <uid> -n "Name"    → Set friendly name
    /claim <uid> -p           → Set as primary
    /unclaim <uid>      → Remove claim
"""

import sqlite3
from typing import List, Callable

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_claim_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Claim devices for your profile"""
    try:
        from core.profile_linker import ProfileLinker
        from core.profile_manager import ProfileManager
    except ImportError:
        send_msg("❌ Profile system not available")
        return

    pl = ProfileLinker(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No profile. Create with /profile create")
        return

    profile_id = profile['id']

    if not args:
        _show_claimed(pl, profile, send_msg)
        return

    uid = args[0].upper()

    # Parse flags
    relationship = 'owned'
    friendly_name = None
    is_primary = False

    i = 1
    while i < len(args):
        arg = args[i].replace('—', '--')  # Apple emdash fix
        if arg in ['-r', '--rel'] and i + 1 < len(args):
            relationship = args[i + 1].lower()
            i += 2
        elif arg in ['-n', '--name'] and i + 1 < len(args):
            friendly_name = args[i + 1].replace('"', '"').replace('"', '"').strip('"')
            i += 2
        elif arg in ['-p', '--primary']:
            is_primary = True
            i += 1
        else:
            i += 1

    # Find device
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, uid FROM devices WHERE uid LIKE ?", (f"%{uid}%",))
    row = cursor.fetchone()

    if not row:
        conn.close()
        send_msg(f"❌ Device not found: {uid}")
        return

    device_id, device_uid = row[0], row[1]

    if pl.link_device(profile_id, device_id, relationship=relationship,
                      is_primary=is_primary, friendly_name=friendly_name):
        # Auto-set ownership
        ownership_map = {
            'owned': 'personal', 'borrowed': 'friend', 'managed': 'work',
            'monitored': 'unknown', 'target': 'enemy'
        }
        ownership = ownership_map.get(relationship, 'unknown')

        cursor.execute("""
            UPDATE device_classifications
            SET ownership = ?, classified_by = 'user', is_locked = 1
            WHERE device_id = ?
        """, (ownership, device_id))
        conn.commit()
        conn.close()

        name_str = f' as "{friendly_name}"' if friendly_name else ""
        primary_str = " ⭐ (primary)" if is_primary else ""
        send_msg(f"✅ Claimed [{device_uid[-4:]}]{name_str}\n   Relationship: {relationship} → {ownership}{primary_str}")
    else:
        conn.close()
        send_msg("❌ Failed to claim device")


def _show_claimed(pl, profile, send_msg: Callable):
    """Show claimed devices"""
    devices = pl.get_profile_devices(profile['id'])
    msg = f"👤 <b>{profile['username']}'s Claimed Devices</b>\n\n"

    if not devices:
        msg += "No devices claimed yet.\n\n"
    else:
        for d in devices:
            name = d.get('friendly_name') or d.get('custom_name') or d.get('hostname') or d.get('uid', '?')
            rel = d.get('relationship', 'owned')
            primary = " ⭐" if d.get('is_primary') else ""
            msg += f"• {name} [{rel}]{primary}\n"

    msg += "\n<b>Commands:</b>\n"
    msg += "/claim &lt;uid&gt; - Claim device\n"
    msg += "/claim &lt;uid&gt; -r borrowed - Set relationship\n"
    msg += "/claim &lt;uid&gt; -n \"Name\" - Set name\n"
    msg += "/claim &lt;uid&gt; -p - Set as primary\n"
    msg += "/unclaim &lt;uid&gt; - Remove claim\n\n"
    msg += "<i>Relationships: owned, borrowed, managed, monitored, target</i>"
    send_msg(msg)


def handle_unclaim_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Remove device from profile"""
    if not args:
        send_msg("Usage: /unclaim <uid>")
        return

    try:
        from core.profile_linker import ProfileLinker
        from core.profile_manager import ProfileManager
    except ImportError:
        send_msg("❌ Profile system not available")
        return

    pl = ProfileLinker(DB_PATH)
    pm = ProfileManager(DB_PATH)

    profile = pm.get_profile()
    if not profile:
        send_msg("❌ No profile")
        return

    uid = args[0].upper()

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM devices WHERE uid LIKE ?", (f"%{uid}%",))
    row = cursor.fetchone()
    conn.close()

    if not row:
        send_msg(f"❌ Device not found: {uid}")
        return

    if pl.unlink_device(profile['id'], row[0]):
        send_msg(f"✅ Unclaimed [{uid[-4:]}]")
    else:
        send_msg("❌ Failed to unclaim")

