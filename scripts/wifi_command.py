#!/usr/bin/env python3
"""
NetPet WiFi Command Handler
Extracted from telegram_bot.py for modularity

Handles: /wifi scan, list, connect, disconnect, monitor, handshake, pmkid, crack, clients, deauth, sniff, target
"""
import os
import sys
from typing import List, Callable

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_wifi_command(args: List[str], send_message: Callable, get_db: Callable) -> None:
    """
    WiFi scanning, attacks, and connection management.

    Subcommands:
        Connection: connect, disconnect
        Scanning: scan, list, target
        Attacks: monitor, handshake, pmkid, crack, clients, deauth
        Capture: sniff
    """
    # Check for WiFi handler
    try:
        from core.protocol_handlers.wifi_handler import WiFiHandler
        wifi = WiFiHandler(DB_PATH)
    except ImportError:
        send_message("❌ WiFi features not available")
        return

    if not args:
        send_message(
            "📡 <b>WiFi Commands</b>\n\n"
            "<b>Hardware:</b>\n"
            "/wifi adapters - Show WiFi adapters\n\n"
            "<b>Connection:</b>\n"
            "/wifi connect &lt;ssid&gt; [pass] - Connect to network\n"
            "/wifi disconnect - Disconnect from WiFi\n\n"
            "<b>Scanning:</b>\n"
            "/wifi scan - Scan WiFi devices (clients)\n"
            "/wifi list - List networks (APs/SSIDs)\n"
            "/wifi list all - Scan with ALL adapters\n"
            "/wifi target &lt;mac&gt; - Scan specific device\n\n"
            "<b>Attacks:</b>\n"
            "/wifi monitor [on|off] - Monitor mode\n"
            "/wifi handshake &lt;ssid&gt; - Capture handshake\n"
            "/wifi pmkid &lt;bssid&gt; - PMKID attack\n"
            "/wifi crack &lt;file&gt; - Crack capture\n"
            "/wifi clients &lt;bssid&gt; - List AP clients\n"
            "/wifi deauth &lt;bssid&gt; [client] - Deauth\n\n"
            "<b>Capture:</b>\n"
            "/wifi sniff &lt;mac&gt; [duration] - Packet capture\n\n"
            "<i>⚠️ Use responsibly and legally!</i>"
        )
        return

    subcommand = args[0].lower()

    # Route to handlers
    if subcommand == 'adapters':
        _wifi_adapters(wifi, send_message)
    elif subcommand == 'scan':
        _wifi_scan(wifi, send_message)
    elif subcommand in ['list', 'detailed']:
        _wifi_list(args, wifi, send_message)
    elif subcommand == 'sniff':
        _wifi_sniff(args, wifi, send_message)
    elif subcommand == 'target':
        _wifi_target(args, wifi, send_message)
    elif subcommand == 'monitor':
        _wifi_monitor(args, send_message)
    elif subcommand == 'pmkid':
        _wifi_pmkid(args, send_message)
    elif subcommand == 'handshake':
        _wifi_handshake(args, get_db, send_message)
    elif subcommand == 'crack':
        _wifi_crack(args, send_message)
    elif subcommand == 'clients':
        _wifi_clients(args, send_message)
    elif subcommand == 'deauth':
        _wifi_deauth(args, send_message)
    elif subcommand == 'connect':
        _wifi_connect(args, send_message)
    elif subcommand == 'disconnect':
        _wifi_disconnect(send_message)
    else:
        send_message(f"❌ Unknown WiFi subcommand: {subcommand}")


def _wifi_adapters(wifi, send_message: Callable) -> None:
    """Show WiFi adapters and their capabilities"""
    adapters = wifi.get_adapters()

    if not adapters:
        send_message("❌ No WiFi adapters detected")
        return

    message = f"📡 <b>WiFi Adapters ({len(adapters)})</b>\n\n"

    for adapter in adapters:
        # Status emoji
        if adapter['is_connected']:
            status = f"🟢 Connected to {adapter['connected_ssid']}"
        else:
            status = "⚪ Available"

        # Band support
        bands = "2.4GHz"
        if adapter['supports_5ghz']:
            bands += " + 5GHz ✅"
        else:
            bands += " only"

        message += f"<b>{adapter['name']}</b>\n"
        message += f"  Interface: <code>{adapter['interface']}</code>\n"
        message += f"  USB ID: <code>{adapter['usb_id'] or 'N/A'}</code>\n"
        message += f"  Bands: {bands}\n"
        message += f"  Monitor: {'✅' if adapter['supports_monitor'] else '❌'}\n"
        message += f"  Status: {status}\n\n"

    send_message(message)


def _wifi_scan(wifi, send_message: Callable) -> None:
    """Scan for WiFi devices (clients)"""
    send_message("📡 Scanning WiFi devices...")
    devices = wifi.scan()

    if not devices:
        send_message("No WiFi devices found")
        return

    message = f"📡 Found {len(devices)} WiFi devices:\n\n"
    for dev in devices[:20]:
        message += f"• {dev['mac']} - {dev['vendor']}\n  IP: {dev['ip']}\n"

    if len(devices) > 20:
        message += f"\n... and {len(devices) - 20} more"

    send_message(message)


def _signal_emoji(signal: float) -> str:
    """Convert signal strength to emoji indicator"""
    if signal >= -50:
        return "🟢"  # Excellent
    elif signal >= -60:
        return "🟡"  # Good
    elif signal >= -70:
        return "🟠"  # Fair
    elif signal >= -80:
        return "🔴"  # Weak
    else:
        return "⚫"  # Very weak


def _wifi_list(args: List[str], wifi, send_message: Callable) -> None:
    """List WiFi networks (APs/SSIDs)"""
    import sqlite3
    from datetime import datetime, timedelta

    # Check options
    use_all = len(args) > 1 and args[1].lower() == 'all'
    use_db = len(args) > 1 and args[1].lower() in ['db', 'history', 'recent']

    # Show from database (recorded signals)
    if use_db:
        _wifi_list_from_db(send_message)
        return

    if use_all:
        send_message("📡 Scanning with ALL adapters...")
        result = wifi.scan_all_adapters()
        networks = result['networks']
        adapters_used = result['adapters_used']

        # Build adapter summary
        adapter_info = ""
        for a in adapters_used:
            if 'error' in a:
                adapter_info += f"  ❌ {a['name']}: {a['error']}\n"
            else:
                adapter_info += f"  ✅ {a['name']}: {a['networks_found']} networks\n"
    else:
        # Single adapter (default - best one)
        adapter = wifi.adapters.get(wifi.interface)
        adapter_name = adapter.name if adapter else wifi.interface
        send_message(f"📡 Scanning with {adapter_name}...")
        networks = wifi.scan_detailed()
        adapter_info = None

    if not networks:
        send_message("No WiFi networks found")
        return

    # Sort by signal strength
    networks = sorted(networks, key=lambda x: x.get('signal_strength', -100), reverse=True)

    message = f"📡 <b>Found {len(networks)} WiFi networks</b>\n"
    if adapter_info:
        message += f"\n<b>Adapters used:</b>\n{adapter_info}\n"
    message += "\n"

    for net in networks[:15]:
        ssid = net.get('ssid') or '<Hidden>'
        bssid = net.get('bssid', 'Unknown')
        signal = net.get('signal_strength', -100)
        channel = net.get('channel', '?')
        band = net.get('band', '')
        encryption = net.get('encryption', 'Unknown')

        sig_emoji = _signal_emoji(signal)
        band_tag = f" [{band}]" if band else ""

        # Short BSSID (last 4)
        short_bssid = bssid[-5:].replace(':', '') if bssid else '????'

        message += f"{sig_emoji} <b>{ssid}</b> [{short_bssid}]{band_tag}\n"
        message += f"   Ch {channel} | {signal} dBm | {encryption}\n"

    if len(networks) > 15:
        message += f"\n<i>... and {len(networks) - 15} more</i>"

    message += "\n<i>💡 /wifi list db - Show recorded signals</i>"

    send_message(message)


def _wifi_list_from_db(send_message: Callable) -> None:
    """List WiFi signals from database (historical)"""
    import sqlite3
    from datetime import datetime, timedelta

    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Get recent unique APs
        cutoff = (datetime.now() - timedelta(hours=24)).isoformat()
        cursor.execute("""
            SELECT mac, ssid, channel, signal_strength, vendor,
                   MAX(seen_at) as last_seen, COUNT(*) as seen_count
            FROM wifi_scans
            WHERE seen_at > ?
            GROUP BY mac
            ORDER BY MAX(seen_at) DESC
            LIMIT 25
        """, (cutoff,))

        signals = cursor.fetchall()

        cursor.execute("SELECT COUNT(DISTINCT mac) FROM wifi_scans WHERE seen_at > ?", (cutoff,))
        total = cursor.fetchone()[0]

        conn.close()

        if not signals:
            send_message("📡 No recent WiFi signals in database\n\n<i>/wifi list - Run live scan</i>")
            return

        message = f"📡 <b>WiFi Signals (24h)</b>\n{total} unique APs\n\n"

        for sig in signals:
            uid = sig['mac'].replace(':', '')[-4:].upper()
            ssid = sig['ssid'] or '<hidden>'
            signal = sig['signal_strength'] or '?'

            # Signal indicator
            try:
                s = int(signal) if signal != '?' else -100
                if s > -50:
                    ind = "🟢"
                elif s > -70:
                    ind = "🟡"
                elif s > -80:
                    ind = "🟠"
                else:
                    ind = "🔴"
            except:
                ind = "⚪"

            ch = f"ch{sig['channel']}" if sig['channel'] else ""
            seen = sig['seen_count']

            message += f"{ind} <b>{ssid}</b> [{uid}] {signal}dBm {ch}"
            if seen > 1:
                message += f" (×{seen})"
            message += "\n"

        message += "\n<i>/wifi list - Run live scan</i>"
        send_message(message)

    except Exception as e:
        send_message(f"❌ Error reading database: {e}")


def _wifi_sniff(args: List[str], wifi, send_message: Callable) -> None:
    """Capture WiFi traffic"""
    if len(args) < 2:
        send_message("❌ Usage: /wifi sniff &lt;mac&gt; [duration]")
        return

    mac = args[1].upper()
    duration = int(args[2]) if len(args) > 2 else 60

    send_message(f"📡 Capturing WiFi traffic from {mac} for {duration}s...")

    result = wifi.sniff(duration, mac)

    if result.get('status') == 'complete':
        send_message(
            f"✅ WiFi capture complete\n\n"
            f"📁 File: {result['file_path']}\n"
            f"💾 Size: {result['file_size_bytes']} bytes"
        )
    else:
        send_message(f"❌ Capture failed: {result.get('error', 'Unknown')}")


def _wifi_target(args: List[str], wifi, send_message: Callable) -> None:
    """Scan for specific device"""
    if len(args) < 2:
        send_message("❌ Usage: /wifi target &lt;mac&gt;")
        return

    mac = args[1].upper()
    send_message(f"📡 Scanning for {mac}...")

    devices = wifi.scan(target_mac=mac)

    if devices:
        dev = devices[0]
        send_message(
            f"✅ Found {mac}\n\n"
            f"IP: {dev['ip']}\n"
            f"Vendor: {dev['vendor']}\n"
            f"Interface: {dev['interface']}"
        )
    else:
        send_message(f"❌ Device {mac} not found")


def _wifi_monitor(args: List[str], send_message: Callable) -> None:
    """Enable/disable monitor mode"""
    action = args[1].lower() if len(args) > 1 else 'on'

    try:
        from core.wifi_attacker import WiFiAttacker
        attacker = WiFiAttacker()

        if action in ['off', 'disable']:
            result = attacker.disable_monitor_mode()
            if result['success']:
                send_message(f"✅ {result['message']}")
            else:
                send_message(f"❌ Failed: {result['error']}")
        else:
            result = attacker.enable_monitor_mode()
            if result['success']:
                send_message(
                    f"✅ <b>Monitor Mode Enabled</b>\n\n"
                    f"<b>Interface:</b> <code>{result['interface']}</code>\n\n"
                    f"💡 Disable with: <code>/wifi monitor off</code>"
                )
            else:
                send_message(f"❌ Failed: {result['error']}")
    except Exception as e:
        send_message(f"❌ Error: {e}")


def _wifi_pmkid(args: List[str], send_message: Callable) -> None:
    """PMKID attack (clientless)"""
    if len(args) < 2:
        send_message("❌ Usage: /wifi pmkid &lt;bssid&gt; [duration]")
        return

    bssid = args[1]
    duration = int(args[2]) if len(args) > 2 else 120

    try:
        send_message(
            f"📡 <b>PMKID Attack</b>\n\n"
            f"<b>Target:</b> <code>{bssid}</code>\n"
            f"<b>Duration:</b> {duration}s\n\n"
            f"<i>⚠️ This is a clientless attack - no deauth needed!</i>\n"
            f"<i>Capturing PMKID...</i>"
        )

        from core.wifi_attacker import WiFiAttacker
        attacker = WiFiAttacker()
        result = attacker.capture_pmkid(bssid, duration)

        if result['success'] and result.get('pmkid_captured'):
            message = f"✅ <b>PMKID Captured!</b>\n\n"
            message += f"<b>BSSID:</b> <code>{bssid}</code>\n"
            message += f"<b>Hash File:</b> <code>{os.path.basename(result['hash_file'])}</code>\n\n"
            message += f"💡 Crack with hashcat:\n"
            message += f"<code>hashcat -m 22000 {os.path.basename(result['hash_file'])} wordlist.txt</code>\n\n"
            message += f"Or use: <code>/wifi crack {os.path.basename(result['hash_file'])}</code>"
            send_message(message)
        elif result['success']:
            send_message(f"❌ No PMKID captured: {result.get('error', 'AP may not be vulnerable')}")
        else:
            send_message(f"❌ Attack failed: {result.get('error', 'Unknown error')}")

    except Exception as e:
        send_message(f"❌ Error: {e}")


def _wifi_handshake(args: List[str], get_db: Callable, send_message: Callable) -> None:
    """Capture WPA handshake"""
    if len(args) < 2:
        send_message("❌ Usage: /wifi handshake &lt;ssid&gt; [duration]")
        return

    ssid = args[1]
    duration = int(args[2]) if len(args) > 2 else 60

    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT mac, channel FROM wifi_scans
            WHERE ssid = ?
            ORDER BY seen_at DESC LIMIT 1
        """, (ssid,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            send_message(f"❌ Network '{ssid}' not found. Run /wifi detailed first.")
            return

        bssid, channel = row

        send_message(
            f"📡 Capturing handshake for <b>{ssid}</b>\n"
            f"BSSID: <code>{bssid}</code>\n"
            f"Duration: {duration}s\n\n"
            f"<i>This may take a while...</i>"
        )

        from core.wifi_attacker import WiFiAttacker
        attacker = WiFiAttacker()
        result = attacker.capture_handshake(ssid, bssid, str(channel), duration)

        if result['success'] and result.get('handshake_captured'):
            message = f"✅ <b>Handshake Captured!</b>\n\n"
            message += f"<b>SSID:</b> {ssid}\n"
            message += f"<b>File:</b> <code>{result['capture_file']}</code>\n\n"
            message += f"💡 Crack it with:\n<code>/wifi crack {os.path.basename(result['capture_file'])}</code>"
            send_message(message)
        else:
            send_message(f"❌ Failed to capture handshake: {result.get('error', 'No handshake detected')}")

    except Exception as e:
        send_message(f"❌ Error: {e}")


def _wifi_crack(args: List[str], send_message: Callable) -> None:
    """Crack captured handshake"""
    if len(args) < 2:
        send_message("❌ Usage: /wifi crack &lt;capture_file&gt; [wordlist]")
        return

    capture_file = args[1]
    wordlist = args[2] if len(args) > 2 else "/opt/netpet/data/wordlists/rockyou.txt"

    if not capture_file.startswith('/'):
        capture_file = f"/opt/netpet/data/captures/{capture_file}"

    try:
        send_message(
            f"🔓 Cracking handshake...\n"
            f"<b>File:</b> <code>{os.path.basename(capture_file)}</code>\n"
            f"<b>Wordlist:</b> {os.path.basename(wordlist)}\n\n"
            f"<i>⚠️ This may take a LONG time...</i>"
        )

        from core.wifi_attacker import WiFiAttacker
        attacker = WiFiAttacker()
        result = attacker.crack_handshake(capture_file, wordlist)

        if result['success'] and result.get('password'):
            message = f"🎉 <b>PASSWORD FOUND!</b>\n\n"
            message += f"<b>Password:</b> <code>{result['password']}</code>\n"
            message += f"<b>Duration:</b> {result['duration']}\n"
            send_message(message)
        else:
            send_message(f"❌ Cracking failed: {result.get('error', 'Password not in wordlist')}")

    except Exception as e:
        send_message(f"❌ Error: {e}")


def _wifi_clients(args: List[str], send_message: Callable) -> None:
    """List clients connected to an AP"""
    if len(args) < 2:
        send_message("❌ Usage: /wifi clients &lt;bssid&gt; [duration]")
        return

    bssid = args[1]
    duration = int(args[2]) if len(args) > 2 else 30

    try:
        send_message(f"📡 Scanning clients for <code>{bssid}</code>...\n<i>Duration: {duration}s</i>")

        from core.wifi_attacker import WiFiAttacker
        attacker = WiFiAttacker()
        result = attacker.list_clients(bssid, duration)

        if not result['success']:
            send_message(f"❌ Scan failed: {result.get('error', 'Unknown error')}")
            return

        clients = result['clients']

        if clients:
            message = f"📱 <b>Clients Connected: {len(clients)}</b>\n\n"
            message += f"<b>AP:</b> <code>{bssid}</code>\n\n"

            for client in clients:
                message += f"• <code>{client['mac']}</code>\n"
                message += f"  Power: {client['power']}\n\n"

            message += f"💡 Deauth a client:\n<code>/wifi deauth {bssid} &lt;client_mac&gt;</code>"
        else:
            message = f"❌ No clients found for <code>{bssid}</code>"

        send_message(message)

    except Exception as e:
        send_message(f"❌ Error: {e}")


def _wifi_deauth(args: List[str], send_message: Callable) -> None:
    """Deauthentication attack"""
    if len(args) < 2:
        send_message("❌ Usage: /wifi deauth &lt;bssid&gt; [client_mac] [count]")
        return

    bssid = args[1]
    client_mac = args[2] if len(args) > 2 and ':' in args[2] else None
    count = int(args[3]) if len(args) > 3 else (int(args[2]) if len(args) > 2 and ':' not in args[2] else 10)

    try:
        target = f"client {client_mac}" if client_mac else "all clients (broadcast)"

        send_message(
            f"⚠️ <b>Deauth Attack</b>\n\n"
            f"<b>Target AP:</b> <code>{bssid}</code>\n"
            f"<b>Target:</b> {target}\n"
            f"<b>Packets:</b> {count}\n\n"
            f"<i>Sending deauth packets...</i>"
        )

        from core.wifi_attacker import WiFiAttacker
        attacker = WiFiAttacker()
        result = attacker.deauth_attack(bssid, client_mac, count)

        if result['success']:
            message = f"✅ <b>Deauth Attack Complete</b>\n\n"
            message += f"<b>AP:</b> <code>{bssid}</code>\n"
            message += f"<b>Target:</b> {result['client']}\n"
            message += f"<b>Packets Sent:</b> {result['packets_sent']}\n"
            send_message(message)
        else:
            send_message(f"❌ Attack failed: {result.get('error', 'Unknown error')}")

    except Exception as e:
        send_message(f"❌ Error: {e}")


def _wifi_connect(args: List[str], send_message: Callable) -> None:
    """Connect to a WiFi network"""
    import subprocess

    if len(args) < 2:
        send_message("Usage: /wifi connect <ssid> [password]")
        return

    ssid = args[1]
    password = ' '.join(args[2:]) if len(args) > 2 else None

    try:
        # Check if we have saved password
        if not password:
            from core.profile_linker import ProfileLinker
            pl = ProfileLinker(DB_PATH)
            net = pl.get_network_by_ssid(ssid)
            if net and net.get('wifi_password'):
                password = net['wifi_password']
                send_message(f"📶 Connecting to {ssid} (using saved password)...")
            else:
                send_message(f"❌ No password provided and none saved for {ssid}")
                return
        else:
            send_message(f"📶 Connecting to {ssid}...")

        # Use nmcli to connect
        cmd = ['nmcli', 'dev', 'wifi', 'connect', ssid, 'password', password]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        if result.returncode == 0:
            send_message(f"✅ Connected to {ssid}")
        else:
            error = result.stderr.strip() or result.stdout.strip()
            send_message(f"❌ Failed to connect: {error}")

    except subprocess.TimeoutExpired:
        send_message("❌ Connection timed out")
    except Exception as e:
        send_message(f"❌ Error: {e}")


def _wifi_disconnect(send_message: Callable) -> None:
    """Disconnect from WiFi"""
    import subprocess

    try:
        result = subprocess.run(
            ['nmcli', 'dev', 'disconnect', 'wlan0'],
            capture_output=True, text=True, timeout=10
        )
        # Try common interface names if wlan0 fails
        if result.returncode != 0:
            iface_result = subprocess.run(
                ['nmcli', '-t', '-f', 'DEVICE,TYPE', 'device'],
                capture_output=True, text=True
            )
            for line in iface_result.stdout.split('\n'):
                if ':wifi' in line:
                    iface = line.split(':')[0]
                    result = subprocess.run(
                        ['nmcli', 'dev', 'disconnect', iface],
                        capture_output=True, text=True, timeout=10
                    )
                    break

        if result.returncode == 0:
            send_message("📴 WiFi disconnected")
        else:
            send_message(f"❌ Failed: {result.stderr.strip()}")
    except Exception as e:
        send_message(f"❌ Error: {e}")

