"""
NetPet /network command
"""
import os
import time
import sqlite3
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

# Check if core modules are available
try:
    from core.profile_linker import ProfileLinker
    from core.profile_manager import ProfileManager
    CORE_MODULES_AVAILABLE = True
except ImportError:
    CORE_MODULES_AVAILABLE = False

def handle_network_command(args: List[str], send_msg: Callable, get_db: Callable):
    """
    Manage networks - /network add, list, trust, creds

    Usage:
        /network                     - List all networks
        /network <ssid>              - Show network details
        /network add <ssid> [pass] [-t trust] [-h] [-w]
        /network home <ssid>         - Mark as home network
        /network work <ssid>         - Mark as work network
        /network trust <ssid> [level] - Show/set trust level
        /network creds <ssid>        - Show saved password
        /network pass <ssid> <pass>  - Set password
        /network rm <ssid>           - Remove network
    """
    if not CORE_MODULES_AVAILABLE:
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
        # List networks
        networks = pl.get_profile_networks(profile_id)

        msg = "🌐 <b>Your Networks</b>\n\n"

        if not networks:
            msg += "No networks saved.\n\n"
        else:
            for net in networks:
                trust = net.get('trust_level', 'unknown')
                trust_emoji = {'trusted': '🟢', 'home': '🏠', 'work': '🏢',
                              'public': '🟡', 'hostile': '🔴'}.get(trust, '⚪')
                home = " 🏠" if net.get('is_home_network') else ""
                work = " 🏢" if net.get('is_work_network') else ""
                ssid = net.get('ssid') or net.get('name')
                has_pass = " 🔐" if net.get('wifi_password') else ""
                msg += f"{trust_emoji} <b>{ssid}</b>{home}{work}{has_pass}\n"

        msg += "\n<b>Commands:</b>\n"
        msg += "/network status - Current network\n"
        msg += "/network add &lt;ssid&gt; [pass] -t trust\n"
        msg += "/network home &lt;ssid&gt; - Mark as home\n"
        msg += "/network work &lt;ssid&gt; - Mark as work\n"
        msg += "/network creds &lt;ssid&gt; - Show password\n"
        msg += "/network pass &lt;ssid&gt; &lt;pass&gt; - Set password\n"
        msg += "/network rm &lt;ssid&gt; - Remove\n\n"
        msg += "<i>Trust: trusted, home, work, public, hostile</i>"

        send_msg(msg)
        return

    subcmd = args[0].lower()

    # List - show ARP devices from signal table
    if subcmd == 'list':
        _handle_network_list(args, send_msg)
        return

    # Status - show current network and security context
    if subcmd == 'status':
        try:
            from core.network_security import NetworkSecurity
            ns = NetworkSecurity(DB_PATH)
            ctx = ns.get_security_context()

            if not ctx.ssid:
                send_msg("📡 <b>Network Status</b>\n\n⚪ Not connected to WiFi")
                return

            trust_emoji = {
                'home': '🏠', 'work': '🏢', 'trusted': '🟢',
                'public': '🟡', 'hostile': '🔴', 'unknown': '⚪'
            }.get(ctx.trust_level.value, '⚪')

            msg = f"📡 <b>Network Status</b>\n\n"
            msg += f"{trust_emoji} <b>{ctx.ssid}</b>\n"
            msg += f"   Trust: {ctx.trust_level.value}\n"
            if ctx.bssid:
                msg += f"   BSSID: <code>{ctx.bssid}</code>\n"

            msg += "\n<b>Security Context:</b>\n"
            msg += f"   {'✅' if ctx.can_view_passwords else '🔒'} View passwords\n"
            msg += f"   {'✅' if ctx.can_generate_totp else '🔒'} Generate TOTP\n"
            msg += f"   {'✅' if ctx.can_view_wifi_creds else '🔒'} View WiFi creds\n"
            msg += f"   {'✅' if ctx.can_pentest else '🔒'} Pentesting\n"
            msg += f"   {'⚠️' if ctx.requires_auth else '✅'} Auth {'required' if ctx.requires_auth else 'not required'}\n"
            if ctx.stealth_mode:
                msg += f"   🥷 <b>STEALTH MODE ACTIVE</b>\n"

            if ctx.trust_level.value == 'unknown':
                msg += f"\n<i>Set trust: /network trust {ctx.ssid} &lt;level&gt;</i>"

            send_msg(msg)
        except ImportError:
            send_msg("❌ Network security module not available")
        except Exception as e:
            send_msg(f"❌ Error: {e}")
        return

    # Quick location shortcuts: /network home <ssid> or /network work <ssid>
    if subcmd == 'home':
        if len(args) < 2:
            send_msg("Usage: /network home <ssid>")
            return

        ssid = args[1]
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE networks SET is_home_network = 1, trust_level = 'home' WHERE ssid = ?", (ssid,))
        if cursor.rowcount == 0:
            conn.close()
            network_id = pl.create_network(name=ssid, ssid=ssid, trust_level='home', is_home=True)
            if network_id:
                pl.link_network(profile_id, network_id, relationship='owner')
            send_msg(f"🏠 {ssid} set as home network")
        else:
            conn.commit()
            conn.close()
            send_msg(f"🏠 {ssid} set as home network")
        return

    if subcmd == 'work':
        if len(args) < 2:
            send_msg("Usage: /network work <ssid>")
            return

        ssid = args[1]
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE networks SET is_work_network = 1, trust_level = 'work' WHERE ssid = ?", (ssid,))
        if cursor.rowcount == 0:
            conn.close()
            network_id = pl.create_network(name=ssid, ssid=ssid, trust_level='work', is_work=True)
            if network_id:
                pl.link_network(profile_id, network_id, relationship='owner')
            send_msg(f"🏢 {ssid} set as work network")
        else:
            conn.commit()
            conn.close()
            send_msg(f"🏢 {ssid} set as work network")
        return

    if subcmd == 'add':
        if len(args) < 2:
            send_msg("Usage: /network add <ssid> [password] [-t trust] [-h] [-w]")
            return

        ssid = args[1]
        password = None
        trust_level = 'unknown'
        is_home = False
        is_work = False

        # Parse remaining args
        i = 2
        while i < len(args):
            arg = args[i].replace('—', '--')
            if arg in ['-t', '--trust'] and i + 1 < len(args):
                trust_level = args[i + 1].lower()
                i += 2
            elif arg in ['-h', '--home']:
                is_home = True
                trust_level = 'home'
                i += 1
            elif arg in ['-w', '--work']:
                is_work = True
                trust_level = 'work'
                i += 1
            elif not arg.startswith('-') and password is None:
                # First non-flag arg after ssid is password
                password = args[i]
                i += 1
            else:
                i += 1

        network_id = pl.create_network(
            name=ssid, ssid=ssid, trust_level=trust_level,
            is_home=is_home, is_work=is_work
        )

        if network_id:
            pl.link_network(profile_id, network_id, relationship='owner')

            # Save password if provided
            if password:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                cursor.execute("UPDATE networks SET wifi_password = ? WHERE id = ?", (password, network_id))
                conn.commit()
                conn.close()

            home_str = " 🏠" if is_home else ""
            work_str = " 🏢" if is_work else ""
            pass_str = " 🔐" if password else ""
            send_msg(f"✅ Added: {ssid}{home_str}{work_str}{pass_str}\n   Trust: {trust_level}")
        else:
            send_msg("❌ Failed to add network")
        return

    if subcmd == 'trust':
        if len(args) < 2:
            send_msg("Usage: /network trust <ssid> [level] or -t <level>\nLevels: trusted, home, work, public, hostile")
            return

        ssid = args[1]
        net = pl.get_network_by_ssid(ssid)
        if not net:
            send_msg(f"❌ Network not found: {ssid}")
            return

        # Parse trust level - support both positional and -t flag
        trust_level = None
        i = 2
        while i < len(args):
            arg = args[i].replace('—', '--')
            if arg in ['-t', '--trust'] and i + 1 < len(args):
                trust_level = args[i + 1].lower()
                i += 2
            elif not arg.startswith('-'):
                trust_level = arg.lower()
                i += 1
            else:
                i += 1

        # If no level provided, show current trust
        if not trust_level:
            trust = net.get('trust_level', 'unknown')
            trust_emoji = {'trusted': '🟢', 'home': '🏠', 'work': '🏢',
                          'public': '🟡', 'hostile': '🔴'}.get(trust, '⚪')
            send_msg(f"{trust_emoji} {ssid} trust: {trust}")
            return

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE networks SET trust_level = ? WHERE ssid = ?", (trust_level, ssid))
        conn.commit()
        conn.close()

        trust_emoji = {'trusted': '🟢', 'home': '🏠', 'work': '🏢',
                      'public': '🟡', 'hostile': '🔴'}.get(trust_level, '⚪')
        send_msg(f"{trust_emoji} {ssid} trust → {trust_level}")
        return

    if subcmd == 'creds':
        # Show saved password for network - SECURITY CHECK
        if not check_network_permission('view_wifi_creds'):
            return

        if len(args) < 2:
            send_msg("Usage: /network creds <ssid>")
            return

        ssid = args[1]
        net = pl.get_network_by_ssid(ssid)
        if not net:
            send_msg(f"❌ Network not found: {ssid}")
            return

        password = net.get('wifi_password')
        if password:
            send_msg(f"🔐 <b>{ssid}</b>\nPassword: <tg-spoiler>{password}</tg-spoiler>")
        else:
            send_msg(f"❌ No password saved for {ssid}\nUse /network pass {ssid} <password>")
        return

    if subcmd == 'pass':
        # Set password for network
        if len(args) < 3:
            send_msg("Usage: /network pass <ssid> <password>")
            return

        ssid = args[1]
        password = ' '.join(args[2:])  # Allow spaces in password

        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE networks SET wifi_password = ? WHERE ssid = ?", (password, ssid))

        if cursor.rowcount == 0:
            conn.close()
            network_id = pl.create_network(name=ssid, ssid=ssid, trust_level='unknown')
            if network_id:
                pl.link_network(profile_id, network_id, relationship='owner')
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                cursor.execute("UPDATE networks SET wifi_password = ? WHERE id = ?", (password, network_id))
                conn.commit()
                conn.close()
        else:
            conn.commit()
            conn.close()

        send_msg(f"🔐 Password saved for {ssid}")
        return

    if subcmd == 'rm':
        if len(args) < 2:
            send_msg("Usage: /network rm <ssid>")
            return

        ssid = args[1]
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM networks WHERE ssid = ?", (ssid,))
        if cursor.rowcount > 0:
            conn.commit()
            send_msg(f"✅ Removed: {ssid}")
        else:
            send_msg(f"❌ Network not found: {ssid}")
        conn.close()
        return

    # Default: assume it's an SSID - show details
    ssid = args[0]
    net = pl.get_network_by_ssid(ssid)

    if not net:
        send_msg(f"❌ Network not found: {ssid}\nUse /network add {ssid} to add it")
        return

    trust_emoji = {'trusted': '🟢', 'home': '🏠', 'work': '🏢',
                  'public': '🟡', 'hostile': '🔴'}.get(net.get('trust_level', ''), '⚪')

    msg = f"🌐 <b>{net.get('ssid', net.get('name'))}</b>\n\n"
    msg += f"Trust: {trust_emoji} {net.get('trust_level', 'unknown')}\n"
    if net.get('is_home_network'):
        msg += "🏠 Home network\n"
    if net.get('is_work_network'):
        msg += "🏢 Work network\n"
    if net.get('bssid'):
        msg += f"BSSID: <code>{net['bssid']}</code>\n"
    if net.get('security_type'):
        msg += f"Security: {net['security_type']}\n"
    if net.get('wifi_password'):
        msg += f"Password: <tg-spoiler>{net['wifi_password']}</tg-spoiler>\n"

    msg += f"\n<code>{net['id']}</code>"
    send_msg(msg)


def _handle_network_list(args: List[str], send_msg: Callable):
    """Show devices currently on network (from ARP scan signals)

    Schema references:
    - arp_scans(id, mac, ip, vendor, hostname, seen_at, scanner_node, is_alive, response_time_ms, raw_data)
    - devices(id, mac, ip, vendor, uid, first_seen, last_seen, ...)
    - device_classifications(id, device_id, device_type, confidence, ownership, ...)
    - device_details(id, device_id, custom_name, hostname, label, notes, model, purpose, oui, location, name_source, ...)
    """

    limit = 30
    if len(args) > 1 and args[1].isdigit():
        limit = min(int(args[1]), 50)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Get devices from ARP scan with most recent sighting
    # CORRECT joins: custom_name is in device_details (dd), not device_classifications (dc)
    cursor = conn.execute("""
        SELECT
            a.mac, a.ip, a.vendor, a.hostname,
            MAX(a.seen_at) as last_seen,
            COUNT(*) as sightings,
            d.uid,
            dc.device_type,
            dd.custom_name
        FROM arp_scans a
        LEFT JOIN devices d ON UPPER(a.mac) = UPPER(d.mac)
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        GROUP BY a.mac
        ORDER BY last_seen DESC
        LIMIT ?
    """, (limit,))

    devices = cursor.fetchall()
    total_cursor = conn.execute("SELECT COUNT(DISTINCT mac) FROM arp_scans")
    total = total_cursor.fetchone()[0]
    conn.close()

    if not devices:
        send_msg("📡 No ARP devices in database\n\nScanner needs to run first")
        return

    msg = f"📡 <b>Network Devices</b> ({total} unique)\n\n"

    for dev in devices:
        uid = dev['uid'] or dev['mac'][-5:].replace(':', '').lower()
        name = dev['custom_name'] or dev['hostname'] or dev['device_type'] or "Unknown"
        ip = dev['ip'] or "?"
        vendor = dev['vendor'] or ""

        # Type emoji
        dtype = dev['device_type'] or ""
        emoji = {'mobile': '📱', 'computer': '💻', 'laptop': '💻', 'desktop': '🖥️',
                 'router': '📶', 'ap': '📶', 'iot': '🏠', 'netpet': '🐾',
                 'server': '🖥️', 'printer': '🖨️', 'tv': '📺', 'gaming': '🎮'
                 }.get(dtype.lower() if dtype else '', '🔌')

        # Clean vendor display
        if vendor and len(vendor) > 15:
            vendor = vendor[:15] + "…"
        vendor_str = f" <i>{vendor}</i>" if vendor and vendor not in ["Unknown", "?"] else ""

        msg += f"{emoji} [{uid}] {name[:18]}\n   {ip}{vendor_str}\n"

    if total > limit:
        msg += f"\n<i>Showing {limit}/{total}. Use /network list {limit+20}</i>"

    send_msg(msg)
