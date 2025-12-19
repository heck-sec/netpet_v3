#!/usr/bin/env python3
"""
NetPet Investigation Command Handler
Extracted from telegram_bot.py for modularity

The investigation suite for deep device analysis including:
- Deauth attacks
- WiFi/BLE pcap capture  
- Port scanning
- Vulnerability scanning
- External fingerprinting (OS detection)
- ADVANCED mode with AI insights
"""
import os
import sys
import signal
import threading
from typing import List, Callable, Optional, Dict, Any

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = '/opt/netpet/db/grimoire.db'

# Import Aether engine for XP
try:
    from core.aether import NarrativeEngine
    AETHER_AVAILABLE = True
except ImportError:
    AETHER_AVAILABLE = False

# Investigation queue management
investigation_lock = threading.Lock()
investigation_in_progress = False
current_investigation = None
investigation_queue = []


def get_queue_status() -> Dict[str, Any]:
    """Get current investigation queue status"""
    with investigation_lock:
        return {
            'in_progress': investigation_in_progress,
            'current': current_investigation,
            'queue_length': len(investigation_queue)
        }


def queue_investigation(identifier: str, flags: str, duration: int, advanced: bool) -> int:
    """Add investigation to queue, return position"""
    with investigation_lock:
        investigation_queue.append({
            'identifier': identifier,
            'flags': flags,
            'duration': duration,
            'advanced': advanced
        })
        return len(investigation_queue)


def handle_investigate_command(
    args: List[str], 
    send_message: Callable, 
    get_db: Callable,
    process_queue_callback: Optional[Callable] = None
) -> None:
    """
    Handle /investigate command with full pen testing suite

    Usage:
        /investigate <UID|MAC> [flags] [duration]

    Flags:
        -d    Deauth attack
        -w    WiFi pcap capture
        -b    BLE pcap capture
        -p    Port scan (nmap)
        -v    Vulnerability scan
        -x    External fingerprinting (OS detection, services)
        -a    ADVANCED output (verbose + AI insights)

    Examples:
        /investigate e10d              → Basic recon
        /investigate e10d -d           → Deauth + recon
        /investigate e10d -x           → External fingerprinting
        /investigate e10d -dwb         → Full attack
        /investigate e10d -dwbpvx -a 120 → Everything, 120s duration
    """
    global investigation_in_progress, current_investigation

    # Check for InvestigationSuite
    try:
        from core.investigation_suite import InvestigationSuite
    except ImportError as e:
        send_message(f"❌ Investigation suite not available: {e}")
        return

    if not args:
        _show_help(send_message)
        return

    # Parse arguments
    identifier, flags, duration, advanced_mode, preset, use_ai, error = _parse_args(args)

    if error:
        send_message(error)
        return

    if not identifier:
        send_message("❌ No device identifier provided")
        return

    # Build status message
    status_msg = _build_status_message(identifier, flags, duration, advanced_mode)

    # Check queue
    queue_status = get_queue_status()
    if queue_status['in_progress']:
        position = queue_investigation(identifier, flags, duration, advanced_mode)
        send_message(
            f"⏳ <b>Investigation Queued</b>\n\n"
            f"Target: <code>{identifier}</code>\n"
            f"Position in queue: #{position}\n"
            f"Current investigation: <code>{queue_status['current']}</code>\n\n"
            f"<i>You'll be notified when your investigation starts</i>"
        )
        return

    # Mark as in progress
    with investigation_lock:
        investigation_in_progress = True
        current_investigation = identifier

    send_message(status_msg)

    # Execute investigation
    try:
        suite = InvestigationSuite()
        timeout_seconds = _calculate_timeout(flags, advanced_mode)

        def timeout_handler(signum, frame):
            raise TimeoutError("Investigation timed out")

        signal.signal(signal.SIGALRM, timeout_handler)
        signal.alarm(timeout_seconds)

        results = suite.investigate(identifier, flags, duration, advanced=advanced_mode)

        signal.alarm(0)

        if not results['success']:
            send_message(f"❌ {results.get('error', 'Investigation failed')}")
            _release_lock_and_process(process_queue_callback)
            return

    except TimeoutError:
        signal.alarm(0)
        send_message(
            f"⏱️ <b>Investigation Timed Out</b>\n\n"
            f"The investigation took longer than {timeout_seconds}s.\n\n"
            f"💡 Try:\n"
            f"• <code>/investigate {identifier} -a</code> (longer timeout)\n"
            f"• Check if device is online\n"
            f"• Use specific flags instead of full scan"
        )
        _release_lock_and_process(process_queue_callback)
        return
    except Exception as e:
        signal.alarm(0)
        send_message(f"❌ Investigation failed: {str(e)}")
        import traceback
        traceback.print_exc()
        _release_lock_and_process(process_queue_callback)
        return

    # Format and send results
    message = _format_results(results, flags, advanced_mode, get_db)
    send_message(message)

    # AI Analysis if requested
    if use_ai:
        send_message("🤖 <i>Running AI analysis...</i>")
        try:
            from core.ai_tools import ai_enhance_results
            device = results.get('device', {})
            analysis = results.get('analysis', {})
            ai_data = {
                'uid': device.get('uid'),
                'mac': device.get('mac'),
                'ip': device.get('ip'),
                'vendor': device.get('vendor'),
                'hostname': device.get('hostname'),
                'device_type': results.get('classification', {}).get('device_type'),
                'ports': analysis.get('network', {}).get('ports', {}),
                'vulns': analysis.get('network', {}).get('vulns', {}),
                'recon': results.get('recon', {}),
                'investigation_id': results.get('investigation_id')
            }
            ai_response = ai_enhance_results('investigate', ai_data)
            send_message(ai_response)
        except Exception as e:
            send_message(f"⚠️ AI analysis failed: {e}")

    # Award XP and get companion response
    if AETHER_AVAILABLE:
        try:
            engine = NarrativeEngine()
            engine.apply_event(1, {'type': 'investigate'})  # Award XP
            companion = engine.generate_companion_response(1, {'last_event': 'investigate'})
            if companion:
                send_message(f"\n{companion}")
        except Exception as e:
            print(f"Aether XP award failed: {e}")

    # Release lock
    _release_lock_and_process(process_queue_callback)


def _release_lock_and_process(process_queue_callback: Optional[Callable]) -> None:
    """Release investigation lock and process queue"""
    global investigation_in_progress, current_investigation
    with investigation_lock:
        investigation_in_progress = False
        current_investigation = None
    if process_queue_callback:
        process_queue_callback()


def _show_help(send_message: Callable) -> None:
    """Show /investigate help message"""
    send_message(
        "🔍 <b>NetPet Investigation Suite</b>\n\n"
        "<b>Usage:</b>\n"
        "<code>/investigate &lt;UID|MAC&gt; [flags] [--preset] [duration]</code>\n\n"
        "<b>Flags:</b>\n"
        "  <code>-d</code>  Deauth attack\n"
        "  <code>-w</code>  WiFi pcap\n"
        "  <code>-b</code>  BLE pcap\n"
        "  <code>-p</code>  Port scan (~30s)\n"
        "  <code>-v</code>  Vuln scan (⚠️ 5-10 min!)\n"
        "  <code>-x</code>  External fingerprinting (OS/services)\n"
        "  <code>-a</code>  ADVANCED output (verbose)\n"
        "  <code>🤖</code>  AI analysis (or <code>--ai</code>)\n\n"
        "<b>Presets:</b>\n"
        "  <code>--preset quick</code>     Fast scan (no vuln)\n"
        "  <code>--preset full</code>      Everything (-dwbpva)\n"
        "  <code>--preset stealth</code>   Passive only (no deauth)\n\n"
        "<b>Examples:</b>\n"
        "<code>/investigate e10d</code>\n"
        "<code>/investigate e10d --preset full</code>\n"
        "<code>/investigate e10d -p 🤖</code> (scan + AI analysis)"
    )


def _parse_args(args: List[str]) -> tuple:
    """Parse investigation arguments, returns (identifier, flags, duration, advanced, preset, use_ai, error)"""
    PRESETS = {
        'quick': 'wpx',
        'full': 'dwbpvx',
        'stealth': 'wpbx',
    }

    identifier = None
    flags = ""
    duration = 60
    preset = None
    advanced_mode = False
    use_ai = False

    i = 0
    while i < len(args):
        arg = args[i]
        if arg == '--preset' and i + 1 < len(args):
            preset = args[i + 1].lower()
            i += 2
        elif arg in ['--advanced', '--verbose']:
            advanced_mode = True
            i += 1
        elif arg in ['--ai', '🤖', '🧠', '-A']:
            use_ai = True
            i += 1
        elif arg.startswith('-') and not arg.startswith('--'):
            arg_lower = arg.lower()
            if 'a' in arg_lower:
                advanced_mode = True
                arg_lower = arg_lower.replace('a', '')
            remaining = arg_lower[1:]
            if remaining:
                flags += remaining
            i += 1
        elif not identifier:
            identifier = arg.upper()
            i += 1
        elif arg.isdigit() and len(arg) > 4:
            duration = int(arg)
            i += 1
        elif arg.lower() in PRESETS:
            preset = arg.lower()
            i += 1
        else:
            i += 1

    if preset:
        if preset in PRESETS:
            flags = PRESETS[preset]
        else:
            return None, None, None, None, None, False, f"❌ Unknown preset: {preset}\nAvailable: quick, full, stealth"

    return identifier, flags, duration, advanced_mode, preset, use_ai, None


def _calculate_timeout(flags: str, advanced_mode: bool) -> int:
    """Calculate timeout based on flags"""
    if 'v' in flags:
        timeout = 600  # 10 min for vuln scan
    elif 'x' in flags:
        timeout = 180  # 3 min for fingerprinting
    elif 'p' in flags:
        timeout = 120  # 2 min for port scan
    else:
        timeout = 90

    if advanced_mode:
        timeout = max(timeout, 300)

    return timeout


def _build_status_message(identifier: str, flags: str, duration: int, advanced_mode: bool) -> str:
    """Build the investigation status message"""
    msg = f"🔍 <b>Starting Investigation</b>\n\n"
    msg += f"Target: <code>{identifier}</code>\n"

    flag_actions = []
    if 'd' in flags:
        flag_actions.append("Deauth")
    if 'w' in flags:
        flag_actions.append("WiFi pcap")
    if 'b' in flags:
        flag_actions.append("BLE pcap")
    if 'p' in flags:
        flag_actions.append("Port scan")
    if 'v' in flags:
        flag_actions.append("Vuln scan")
    if 'x' in flags:
        flag_actions.append("External fingerprinting")
    if advanced_mode:
        flag_actions.append("ADVANCED output")

    if flag_actions:
        msg += f"Actions: {', '.join(flag_actions)}\n"
    else:
        msg += f"Actions: Basic recon\n"

    if 'w' in flags or 'b' in flags:
        msg += f"Capture: {duration}s\n"

    if 'v' in flags:
        msg += f"⚠️ Estimated: 5-10 minutes (vuln scan)\n"
    elif 'p' in flags:
        msg += f"Estimated: ~1 minute\n"
    elif 'w' in flags or 'b' in flags:
        msg += f"Estimated: ~{duration}s\n"
    else:
        msg += f"Estimated: ~30s\n"

    msg += f"\n<i>Please wait...</i>"
    return msg


def _format_results(results: Dict[str, Any], flags: str, advanced_mode: bool, get_db: Callable) -> str:
    """Format investigation results for display"""
    device = results['device']
    recon = results.get('recon', {})

    # Fetch ACTUAL classification from database (source of truth)
    # This includes is_locked flag which runtime classifier doesn't provide
    classification_data = results.get('classification')
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT dc.device_type, dc.confidence, dc.ownership, dc.is_locked,
                   dc.classified_by, dc.classified_at
            FROM devices d
            JOIN device_classifications dc ON d.id = dc.device_id
            WHERE d.mac = ?
        """, (device['mac'],))
        row = cursor.fetchone()
        conn.close()
        if row:
            # Use DB classification as authoritative
            classification_data = {
                'device_type': row[0],
                'confidence': row[1] or 0.0,
                'ownership': row[2],
                'is_locked': bool(row[3]),
                'classified_by': row[4],
                'classified_at': row[5]
            }
    except Exception:
        pass  # Fall back to results.get('classification')

    # Header
    if advanced_mode:
        message = f"🔍 <b>ADVANCED INVESTIGATION</b>\n\n"
    else:
        message = f"✅ <b>Investigation Complete</b>\n\n"

    # Target info
    message += f"<b>🎯 Target:</b>\n"
    message += f"  UID: <code>{device['uid'].upper()}</code>\n"
    message += f"  MAC: <code>{device['mac']}</code>\n"
    message += f"  Vendor: {device['vendor']}\n"

    if advanced_mode and device.get('hostname') and device['hostname'] != 'unknown':
        message += f"  Hostname: {device['hostname']}\n"

    message += f"  IP: {device['ip']}\n"

    # Classification (from DB with is_locked status)
    if classification_data:
        message += _format_classification(classification_data)

    message += "\n"

    # Location
    message += _format_location(results.get('location'))

    # Device Intel
    message += _format_device_intel(recon.get('device_intel', {}), advanced_mode)

    # DHCP Fingerprint
    message += _format_dhcp_fingerprint(device.get('mac'))

    # Multi-candidate classification (skipped if already classified)
    message += _format_classification_candidates(device, classification_data, advanced_mode)

    # WiFi details
    message += _format_wifi(recon.get('wifi'), device)

    # BLE details
    message += _format_ble(recon.get('ble'))

    # Network info
    message += _format_network(recon.get('network', {}))

    # Port scan results
    message += _format_port_scan(results.get('analysis', {}).get('network'), advanced_mode)

    # External fingerprinting
    message += _format_external_fingerprint(results.get('analysis', {}).get('external_fingerprint'))

    # History
    message += _format_history(recon.get('history', {}))

    # Behavior patterns
    message += _format_behavior(results.get('behavior'))

    # Captures
    message += _format_captures(results.get('captures'))

    # Advanced insights
    if advanced_mode:
        message += _format_advanced_insights(device, classification_data, recon.get('device_intel', {}), flags, results)

    message += f"<i>Investigation ID: {results['investigation_id']}</i>"
    return message


def _format_classification(classification_data: Dict) -> str:
    """Format classification line"""
    device_type = classification_data.get('device_type', 'unknown')
    ownership = classification_data.get('ownership')
    purpose = classification_data.get('purpose')
    confidence = classification_data.get('confidence', 0.0)
    is_locked = classification_data.get('is_locked', False)

    type_parts = []
    if device_type and device_type != 'unknown':
        type_parts.append(device_type)
    if ownership:
        type_parts.append(ownership)
    if purpose:
        type_parts.append(purpose)

    if type_parts:
        type_str = '/'.join(type_parts)
        # Show 🔒 if user-locked (user confirmed this classification)
        lock_icon = " 🔒" if is_locked else ""
        if confidence > 0:
            return f"  Type: {type_str} ({int(confidence*100)}%){lock_icon}\n"
        else:
            return f"  Type: {type_str}{lock_icon}\n"
    return ""


def _format_location(location: Optional[Dict]) -> str:
    """Format location section"""
    if not location:
        return ""
    msg = "<b>📍 Location:</b>\n"
    if location.get('coords'):
        lat, lon = location['coords']
        msg += f"  • Coords: {lat}, {lon}\n"
    if location.get('accuracy'):
        msg += f"  • Accuracy: {location['accuracy']}\n"
    if location.get('google_maps'):
        msg += f"  • <a href='{location['google_maps']}'>View on Map</a>\n"
    return msg + "\n"


def _format_device_intel(intel: Dict, advanced_mode: bool) -> str:
    """Format device intelligence section"""
    if not intel:
        return ""
    msg = "<b>📋 Device Profile:</b>\n"
    if intel.get('days_known'):
        days = int(intel['days_known'])
        msg += f"  • Known for: {days} days\n"
    if intel.get('total_sightings'):
        sightings = intel['total_sightings']
        msg += f"  • Sightings: {sightings}\n"
        if advanced_mode and intel.get('days_known') and int(intel['days_known']) > 0:
            avg = sightings / int(intel['days_known'])
            msg += f"  • Average: {avg:.1f}/day\n"
    if advanced_mode:
        if intel.get('first_seen'):
            msg += f"  • First Seen: {intel['first_seen'][:19]}\n"
        if intel.get('last_seen'):
            msg += f"  • Last Seen: {intel['last_seen'][:19]}\n"
    return msg + "\n" if msg != "<b>📋 Device Profile:</b>\n" else ""


def _format_dhcp_fingerprint(mac: Optional[str]) -> str:
    """Format DHCP fingerprint section"""
    if not mac:
        return ""
    try:
        from core.device_classifier import DeviceClassifier
        classifier = DeviceClassifier()
        dhcp_data = classifier._get_dhcp_fingerprint(mac)
        if not dhcp_data:
            return ""
        msg = "<b>🔐 DHCP Fingerprint:</b>\n"
        if dhcp_data.get('os_description'):
            conf = dhcp_data.get('confidence', 0.0)
            msg += f"  • OS: {dhcp_data['os_description']} ({int(conf*100)}%)\n"
        if dhcp_data.get('fingerprint'):
            fp = dhcp_data['fingerprint']
            if len(fp) > 40:
                fp = fp[:40] + "..."
            msg += f"  • Signature: {fp}\n"
        if dhcp_data.get('vendor_id'):
            msg += f"  • Vendor ID: {dhcp_data['vendor_id']}\n"
        return msg + "\n"
    except Exception:
        return ""


def _format_classification_candidates(device: Dict, classification_data: Optional[Dict], advanced_mode: bool) -> str:
    """Format multi-candidate classification

    SKIP if device is already classified with high confidence or is user-locked.
    This respects the database as source of truth.
    """
    # Check if device is already classified (respect database!)
    if classification_data:
        confidence = classification_data.get('confidence', 0)
        is_locked = classification_data.get('is_locked', False)
        device_type = classification_data.get('device_type', 'unknown')

        # Skip candidates if:
        # 1. User locked (is_locked=1) - user classified, don't question
        # 2. High confidence (>=0.8) and not 'unknown' - system is confident
        if is_locked:
            return ""
        if confidence >= 0.8 and device_type != 'unknown':
            return ""

    try:
        from core.device_classifier import DeviceClassifier
        classifier = DeviceClassifier()
        candidates = classifier.classify_multi(
            mac=device['mac'],
            vendor=device.get('vendor'),
            hostname=device.get('hostname'),
            ip=device.get('ip')
        )
        if not candidates or len(candidates) <= 1:
            return ""
        msg = "<b>🤔 Classification Candidates:</b>\n"
        for i, candidate in enumerate(candidates[:5], 1):
            conf_pct = int(candidate['confidence'] * 100)
            filled = int(candidate['confidence'] * 10)
            bar = "▰" * filled + "▱" * (10 - filled)
            signals = ", ".join([s for s in candidate.get('signals', []) if s])
            if i == 1:
                msg += f"  <b>1. {candidate['type']}</b> ({conf_pct}%)\n"
            else:
                msg += f"  {i}. {candidate['type']} ({conf_pct}%)\n"
            msg += f"     {bar}\n"
            if advanced_mode and signals:
                msg += f"     <i>Signals: {signals}</i>\n"
        return msg + "\n"
    except Exception:
        return ""


def _format_wifi(wifi: Optional[Dict], device: Dict) -> str:
    """Format WiFi details"""
    if not wifi or 'error' in wifi:
        return ""
    msg = "<b>📡 WiFi:</b>\n"
    msg += f"  • IP: {wifi.get('ip', 'N/A')}\n"
    if device.get('vendor') and device['vendor'] != 'Unknown':
        msg += f"  • Vendor: {device['vendor']}\n"
    elif wifi.get('vendor'):
        msg += f"  • Vendor: {wifi['vendor']}\n"
    if wifi.get('signal_strength'):
        msg += f"  • Signal: {wifi['signal_strength']} dBm\n"
    if wifi.get('ssid'):
        msg += f"  • SSID: {wifi['ssid']}\n"
    if wifi.get('channel'):
        msg += f"  • Channel: {wifi['channel']}\n"
    return msg + "\n"


def _format_ble(ble: Optional[Dict]) -> str:
    """Format BLE details"""
    if not ble or 'error' in ble:
        return ""
    msg = "<b>📱 BLE:</b>\n"
    if ble.get('name'):
        msg += f"  • Name: {ble['name']}\n"
    if ble.get('rssi'):
        msg += f"  • Signal: {ble['rssi']} dBm\n"
    if ble.get('services'):
        services = ble['services']
        if isinstance(services, list) and len(services) > 0:
            msg += f"  • Services: {len(services)}\n"
            for svc in services[:3]:
                if isinstance(svc, str):
                    msg += f"    - {svc}\n"
            if len(services) > 3:
                msg += f"    ... and {len(services) - 3} more\n"
    if ble.get('manufacturer_data'):
        msg += f"  • Manufacturer Data: Present\n"
    return msg + "\n"


def _format_network(net: Dict) -> str:
    """Format network info"""
    if not net.get('hostname') and not net.get('mac_vendor') and not net.get('open_ports'):
        return ""
    msg = "<b>🌐 Network:</b>\n"
    if net.get('hostname'):
        msg += f"  • Hostname: {net['hostname']}\n"
    if net.get('mac_vendor'):
        msg += f"  • MAC Vendor: {net['mac_vendor']}\n"
    if net.get('open_ports'):
        ports_preview = ', '.join(str(p) for p in net['open_ports'][:5])
        if len(net['open_ports']) > 5:
            ports_preview += f" (+{len(net['open_ports']) - 5} more)"
        msg += f"  • Open Ports: {ports_preview}\n"
    return msg + "\n"


def _format_history(hist: Dict) -> str:
    """Format historical stats"""
    if not hist or not any(hist.values()):
        return ""
    msg = "<b>📊 History:</b>\n"
    if hist.get('total_captures'):
        msg += f"  • Captures: {hist['total_captures']}\n"
    if hist.get('total_packets'):
        msg += f"  • Packets: {hist['total_packets']:,}\n"
    if hist.get('investigations'):
        msg += f"  • Investigations: {hist['investigations']}\n"
    return msg + "\n"


def _format_behavior(behavior: Optional[Dict]) -> str:
    """Format behavior patterns"""
    if not behavior:
        return ""
    msg = "<b>🕐 Behavior Patterns:</b>\n"
    msg += f"  • Sightings (30d): {behavior.get('sightings_30d', 0):,}\n"
    msg += f"  • Days active: {behavior.get('days_active', 0)}\n"
    msg += f"  • Avg/day: {behavior.get('avg_per_day', 0)}\n"
    peak_hours = behavior.get('peak_hours', [])
    if peak_hours:
        hours = [f"{h['hour']}:00" for h in peak_hours[:3]]
        msg += f"  • Peak hours: {', '.join(hours)}\n"
    if behavior.get('summary'):
        msg += f"  • {behavior['summary']}\n"
    return msg + "\n"


def _format_captures(captures: Optional[Dict]) -> str:
    """Format capture info"""
    if not captures:
        return ""
    msg = "<b>📦 Captures:</b>\n"
    for capture_type, capture_info in captures.items():
        if isinstance(capture_info, dict):
            if 'error' in capture_info:
                msg += f"  • ❌ {capture_type}: {capture_info['error']}\n"
                continue
            if capture_type == 'deauth':
                if capture_info.get('status') == 'success':
                    packets = capture_info.get('packets_sent', '?')
                    ap_mac = capture_info.get('ap_mac', 'unknown')
                    msg += f"  • ✅ Deauth: {packets} packets sent\n"
                    msg += f"    AP: {ap_mac}\n"
                else:
                    error_msg = capture_info.get('message', 'Unknown error')
                    msg += f"  • ❌ Deauth: {error_msg}\n"
            else:
                cap_id = capture_info.get('capture_id', '?')
                packets = capture_info.get('packets', 0)
                if packets:
                    msg += f"  • {capture_type}: ID {cap_id} ({packets:,} packets)\n"
                else:
                    msg += f"  • {capture_type}: ID {cap_id}\n"
    return msg + "\n" if msg != "<b>📦 Captures:</b>\n" else ""


def _format_port_scan(network: Optional[Dict], advanced_mode: bool) -> str:
    """Format port scan and vulnerability results"""
    if not network:
        return ""
    msg = ""

    # Port scan
    if network.get('ports'):
        ports_data = network['ports']
        if ports_data.get('error'):
            msg += f"<b>🔓 Port Scan:</b>\n  ❌ {ports_data['error']}\n\n"
        elif ports_data.get('services') and len(ports_data['services']) > 0:
            msg += "<b>🔓 Open Ports & Services:</b>\n"
            if advanced_mode and ports_data.get('scan_config'):
                config = ports_data['scan_config']
                msg += f"  <i>Scan: {config.get('description', 'Standard')}</i>\n"
            if ports_data.get('fallback_used'):
                method = ports_data.get('fallback_method', 'aggressive')
                msg += f"  <i>🔄 Fallback used: {method}</i>\n"
            for svc in ports_data['services'][:10]:
                port = svc['port']
                service = svc['service']
                version = svc.get('version', '')
                if version:
                    msg += f"  • {port}: {service} ({version})\n"
                else:
                    msg += f"  • {port}: {service}\n"
            if ports_data.get('os_detection'):
                os_info = ports_data['os_detection']
                if os_info.get('os_match'):
                    accuracy = f" ({os_info['accuracy']}%)" if os_info.get('accuracy') else ""
                    msg += f"  • OS: {os_info['os_match']}{accuracy}\n"
            msg += "\n"
        elif ports_data.get('open_ports') and len(ports_data['open_ports']) > 0:
            msg += f"<b>🔓 Open Ports:</b> {', '.join(map(str, ports_data['open_ports']))}\n\n"
        elif ports_data.get('status') == 'complete':
            msg += "<b>🔓 Port Scan:</b>\n"
            if advanced_mode and ports_data.get('scan_config'):
                config = ports_data['scan_config']
                msg += f"  <i>Scan: {config.get('description', 'Standard')}</i>\n"
            msg += "  🛡️ No open ports detected\n"
            msg += "  • Target has strong firewall\n"
            if not advanced_mode:
                msg += "  • Try advanced mode (-A) for more thorough scan\n"
            else:
                msg += "  • Even aggressive scan found nothing (very secure!)\n"
            msg += "\n"

    # Vulnerability scan
    if network.get('vulnerabilities'):
        vuln = network['vulnerabilities']
        if vuln.get('status') == 'complete':
            summary = vuln.get('summary', {})
            cves = vuln.get('cves', [])
            vulns = vuln.get('vulnerabilities', [])
            msg += "<b>🛡️ Vulnerability Scan:</b>\n"
            if advanced_mode and vuln.get('scan_config'):
                config = vuln['scan_config']
                msg += f"  <i>Scan: {config.get('description', 'Standard')}</i>\n"
            if summary:
                msg += f"  • Services: {summary.get('service_count', 0)}\n"
                msg += f"  • CVEs Found: {summary.get('cve_count', 0)}\n"
                msg += f"  • Vulnerabilities: {summary.get('vuln_count', 0)}\n\n"
            if cves:
                msg += "<b>⚠️ CVEs Detected:</b>\n"
                for cve in cves[:5]:
                    cve_id = cve['id']
                    score = cve.get('score')
                    cve_url = f"https://nvd.nist.gov/vuln/detail/{cve_id}"
                    if score:
                        msg += f"  • <a href='{cve_url}'>{cve_id}</a> (Score: {score})\n"
                    else:
                        msg += f"  • <a href='{cve_url}'>{cve_id}</a>\n"
                if len(cves) > 5:
                    msg += f"  • ... and {len(cves) - 5} more\n"
                msg += "\n"
            if vulns:
                msg += "<b>🔍 Vulnerabilities:</b>\n"
                for v in vulns:
                    severity = v.get('severity', 'UNKNOWN')
                    score = v.get('score', '')
                    vuln_id = v.get('id', '')
                    vuln_url = v.get('url', '')
                    vuln_name = v.get('name', vuln_id[:8] if vuln_id else 'Unknown')
                    emoji = '🔴' if severity == 'CRITICAL' else '🟠' if severity == 'HIGH' else '🟡'
                    if vuln_url:
                        msg += f"  {emoji} {severity}: <a href='{vuln_url}'>{vuln_name}</a> ({score})\n"
                    else:
                        msg += f"  {emoji} {severity}: {vuln_name} ({score})\n"
                    if vuln_id:
                        msg += f"     ID: <code>{vuln_id}</code>\n"
                msg += "\n"
            if not cves and not vulns:
                msg += "  ✅ No major vulnerabilities detected\n\n"
        elif vuln.get('error'):
            msg += f"<b>🛡️ Vulnerability Scan:</b>\n  ❌ {vuln['error']}\n\n"

    return msg


def _format_external_fingerprint(ext_fp: Optional[Dict]) -> str:
    """Format external fingerprinting results"""
    if not ext_fp:
        return ""
    if ext_fp.get('status') != 'complete':
        if ext_fp.get('error'):
            return f"<b>🔬 External Fingerprinting:</b>\n  ❌ {ext_fp['error']}\n\n"
        return ""
    msg = "<b>🔬 External Fingerprinting:</b>\n"
    if ext_fp.get('os_detection'):
        msg += f"  • OS: {ext_fp['os_detection']}\n"
    services = ext_fp.get('services', [])
    if services:
        msg += f"  • Services: {len(services)}\n"
        for svc in services[:5]:
            port = svc.get('port', '?')
            name = svc.get('service', 'unknown')
            version = svc.get('version', '')
            if version:
                msg += f"    - {port}/{name} ({version})\n"
            else:
                msg += f"    - {port}/{name}\n"
        if len(services) > 5:
            msg += f"    ... and {len(services) - 5} more\n"
    if ext_fp.get('classification'):
        conf = ext_fp.get('confidence', 0.0)
        msg += f"  • Classification: {ext_fp['classification']} ({int(conf*100)}%)\n"
    return msg + "\n"


def _format_advanced_insights(
    device: Dict,
    classification_data: Optional[Dict],
    intel: Dict,
    flags: str,
    results: Dict
) -> str:
    """Format advanced mode insights"""
    msg = "<b>💡 Device Insights:</b>\n"

    vendor = device.get('vendor', '').lower() if device.get('vendor') else ''
    classification = classification_data.get('device_type', 'unknown') if classification_data else 'unknown'
    hostname = device.get('hostname', 'unknown')

    # Vendor-specific insights
    if 'azurewave' in vendor:
        msg += "  • AzureWave = WiFi chip manufacturer (not device brand)\n"
        msg += "  • Used in: PlayStation 5, Smart TVs, IoT devices\n"
    elif 'apple' in vendor:
        msg += "  • Apple device detected\n"
        if 'macbook' in hostname.lower() or 'imac' in hostname.lower():
            msg += "  • Likely: MacBook or iMac (laptop/desktop)\n"
        elif 'iphone' in hostname.lower() or 'ipad' in hostname.lower():
            msg += "  • Likely: iPhone or iPad (mobile)\n"
    elif 'espressif' in vendor:
        msg += "  • Espressif = ESP32/ESP8266 chip\n"
        msg += "  • Used in: DIY IoT, smart home devices\n"

    # Classification insights
    if classification == 'unknown':
        msg += "  • ⚠️ Device not classified yet\n"
        if intel.get('total_sightings', 0) > 100:
            msg += "  • Always connected = likely infrastructure or gaming\n"
        if 'p' not in flags:
            msg += "  • Recommend: Run port scan to identify device type\n"

    # Connection pattern insights
    if intel.get('total_sightings', 0) > 1000:
        msg += "  • High sighting count = always connected device\n"

    # Suggested actions
    msg += "\n<b>📋 Suggested Actions:</b>\n"
    if classification == 'unknown':
        msg += f"  • <code>/classify {device['uid']} &lt;type&gt; &lt;location&gt;</code>\n"
    if hostname == 'unknown' and 'p' not in flags:
        msg += f"  • <code>/investigate {device['uid']} -p</code> (port scan)\n"
    if results.get('analysis') or results.get('captures'):
        msg += f"  • <code>/analyze {results['investigation_id']}</code> (AI analysis - coming soon)\n"

    return msg + "\n"

