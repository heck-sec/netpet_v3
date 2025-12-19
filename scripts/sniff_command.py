"""
NetPet Sniff Command - Flexible packet capture with universal hardware detection

Examples:
  /sniff              → default 10s network
  /sniff 30           → 30 seconds
  /sniff wifi 30      → wifi 30s
  /sniff wifi,ble     → wifi and ble
  /sniff -q           → quick mode (fast, minimal)
  /sniff -a           → advanced mode (deep, multi-tool)
  /sniff analyze      → quick capture + AI analysis (replaces /capture)
  /sniff network -a   → preset: comprehensive network scan

Modes:
  default  - balanced capture
  -q       - quick: fast tools, minimal output
  -a       - advanced: multiple tools, deep scan, AI analysis
"""
import subprocess
import re
import os
import json
from typing import List, Callable, Any, Dict
from datetime import datetime
from pathlib import Path

# Default interface on Potato
DEFAULT_IFACE = 'eth0'
CAPTURES_DIR = Path("/opt/netpet/data/captures")

# Type aliases and presets
TYPE_ALIASES = {
    'wifi': 'network', 'net': 'network', 'ethernet': 'network', 'eth': 'network',
    'ble': 'ble', 'bluetooth': 'ble', 'bt': 'ble',
    'rf': 'rf', 'yardstick': 'rf', 'subghz': 'rf',
    'zigbee': 'zigbee', 'zb': 'zigbee',
    'zwave': 'zwave', 'zw': 'zwave',
    'all': 'all'
}

# Presets = named combinations
PRESETS = {
    'network': {'types': ['network'], 'tools': {'default': 'tcpdump', 'quick': 'tcpdump', 'advanced': 'nmap+tcpdump'}},
    'wireless': {'types': ['network', 'ble'], 'tools': {'default': 'tcpdump+btmon'}},
    'all': {'types': ['network', 'ble', 'rf', 'zigbee']},
}


def _detect_all_hardware() -> Dict[str, dict]:
    """Detect all available sniffing hardware"""
    hardware = {}

    # WiFi/Ethernet adapters
    try:
        result = subprocess.run(['ip', 'link'], capture_output=True, text=True, timeout=5)
        for line in result.stdout.split('\n'):
            for iface in ['eth0', 'end0', 'wlan0', 'wlan1', 'wlx']:
                if iface in line:
                    name = line.split(':')[1].strip().split('@')[0] if ':' in line else iface
                    if name and name not in hardware:
                        hardware[f'net_{name}'] = {
                            'type': 'network', 'interface': name, 'ready': True,
                            'emoji': '📶' if 'wl' in name else '🔌', 'name': name
                        }
    except:
        pass

    # BLE adapters
    try:
        result = subprocess.run(['hciconfig'], capture_output=True, text=True, timeout=5)
        for line in result.stdout.split('\n'):
            if line.startswith('hci'):
                hci = line.split(':')[0]
                hardware[f'ble_{hci}'] = {
                    'type': 'ble', 'interface': hci, 'ready': 'UP' in result.stdout,
                    'emoji': '📱', 'name': f'BLE ({hci})'
                }
    except:
        pass

    # YardStick One (RF)
    try:
        result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
        if '1d50:605b' in result.stdout or 'YARD' in result.stdout.upper():
            hardware['rf_yardstick'] = {
                'type': 'rf', 'interface': 'rfcat', 'ready': True,
                'emoji': '📻', 'name': 'YardStick One'
            }
        if '1d50:6089' in result.stdout:
            hardware['rf_hackrf'] = {
                'type': 'rf', 'interface': 'hackrf', 'ready': True,
                'emoji': '📡', 'name': 'HackRF'
            }
        if '0451:16ae' in result.stdout:
            hardware['zigbee'] = {
                'type': 'zigbee', 'interface': '/dev/ttyACM0', 'ready': True,
                'emoji': '🐝', 'name': 'Zigbee CC2531'
            }
    except:
        pass

    return hardware


def _parse_sniff_args(args: List[str]) -> dict:
    """
    Flexible argument parser - accepts args in any order:
    /sniff wifi,ble 30 -a
    /sniff 30 wifi -q
    /sniff -a 30 network

    Returns:
        {
            'mode': 'default' | 'quick' | 'advanced',
            'duration': int,
            'types': ['network', 'ble', ...] or None,
            'filter': 'dns' | 'http' | None,
            'target': IP or UID or None
        }
    """
    result = {
        'mode': 'default',
        'duration': 10,
        'types': None,
        'filter': None,
        'target': None,
        'subcommand': None
    }

    for arg in args:
        arg_lower = arg.lower()

        # Flags
        if arg_lower == '-q':
            result['mode'] = 'quick'
        elif arg_lower == '-a':
            result['mode'] = 'advanced'

        # Subcommands
        elif arg_lower in ['list', 'analyze', 'help']:
            result['subcommand'] = arg_lower

        # Duration (number)
        elif arg.isdigit():
            result['duration'] = min(int(arg), 120)  # Max 2 min

        # Protocol filters
        elif arg_lower in ['dns', 'http', 'https', 'arp', 'icmp']:
            result['filter'] = arg_lower

        # Type(s) - can be comma-separated
        elif ',' in arg_lower or arg_lower in TYPE_ALIASES or arg_lower in PRESETS:
            types = []
            for t in arg_lower.split(','):
                t = t.strip()
                if t in TYPE_ALIASES:
                    types.append(TYPE_ALIASES[t])
                elif t in PRESETS:
                    types.extend(PRESETS[t].get('types', []))
            if types:
                result['types'] = list(set(types))  # Dedupe

        # Otherwise, assume it's a target (IP/UID)
        else:
            result['target'] = arg

    return result


def handle_sniff_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Main handler for /sniff command - flexible argument order

    Examples:
        /sniff              → default 10s network
        /sniff 30           → 30 seconds
        /sniff wifi 30      → wifi 30s
        /sniff wifi,ble 30 -a → advanced wifi+ble 30s
        /sniff analyze      → quick capture + AI (like /capture)
        /sniff network -a   → preset: comprehensive network scan
        /sniff list         → show saved captures
    """
    parsed = _parse_sniff_args(args)

    # Handle subcommands first
    if parsed['subcommand'] == 'list':
        return _list_captures(send_msg)

    if parsed['subcommand'] == 'analyze':
        return _sniff_analyze(send_msg, get_db, parsed)

    if parsed['subcommand'] == 'help':
        send_msg(
            "📡 <b>Sniff Command</b>\n\n"
            "<b>Basic:</b>\n"
            "<code>/sniff</code> - 10s capture\n"
            "<code>/sniff 30</code> - 30 seconds\n"
            "<code>/sniff wifi 30</code> - wifi 30s\n"
            "<code>/sniff wifi,ble</code> - multiple types\n\n"
            "<b>Modes:</b>\n"
            "<code>-q</code> quick (fast scan)\n"
            "<code>-a</code> advanced (deep scan + AI)\n\n"
            "<b>Types:</b> wifi, ble, rf, zigbee, network\n\n"
            "<b>Other:</b>\n"
            "<code>/sniff analyze</code> - capture + AI\n"
            "<code>/sniff list</code> - saved captures"
        )
        return

    # No args = default quick sniff
    if not args:
        return _quick_sniff(send_msg, 10, None, None)

    # If specific types requested, use universal sniff
    if parsed['types']:
        return _universal_sniff(send_msg, parsed)

    # If advanced mode with no types, capture all hardware
    if parsed['mode'] == 'advanced' and not parsed['types']:
        parsed['types'] = ['all']
        return _universal_sniff(send_msg, parsed)

    # Regular sniff mode (network only)
    target_ip = None
    if parsed['target']:
        target_ip = _resolve_to_ip(parsed['target'], get_db)

    return _quick_sniff(send_msg, parsed['duration'], target_ip, parsed['filter'], parsed['mode'])


def _universal_sniff(send_msg: Callable, parsed: dict):
    """Capture from all available hardware

    Args:
        send_msg: Message callback
        parsed: Parsed args dict with mode, duration, types
    """
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    hardware = _detect_all_hardware()

    duration = parsed.get('duration', 10)
    mode = parsed.get('mode', 'default')
    requested_types = parsed.get('types', None)

    # No hardware detected
    if not hardware:
        send_msg("❌ No sniffing hardware detected")
        return

    # Filter by type if specified
    if requested_types and 'all' not in requested_types:
        targets = {k: v for k, v in hardware.items() if v['type'] in requested_types}
        if not targets:
            send_msg(f"❌ No hardware for: {', '.join(requested_types)}\n\nAvailable: {', '.join(h['name'] for h in hardware.values())}")
            return
    else:
        targets = hardware

    send_msg(f"🔍 Capturing from {len(targets)} source(s) for {duration}s...")

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    results = []

    for hw_id, hw in targets.items():
        if not hw['ready']:
            results.append(f"{hw['emoji']} {hw['name']}: not ready")
            continue

        capture_file = CAPTURES_DIR / f"{hw['type']}_{timestamp}.pcap"

        try:
            if hw['type'] == 'network':
                cmd = f"timeout {duration} tcpdump -i {hw['interface']} -c 100 -w {capture_file} 2>/dev/null"
                subprocess.run(cmd, shell=True, capture_output=True, timeout=duration+5)

            elif hw['type'] == 'ble':
                cmd = f"timeout {duration} btmon -w {capture_file} 2>/dev/null"
                subprocess.run(cmd, shell=True, capture_output=True, timeout=duration+5)

            elif hw['type'] == 'rf':
                # YardStick One - use rfcat
                rf_file = CAPTURES_DIR / f"rf_{timestamp}.txt"
                cmd = f"timeout {duration} rfcat -r 2>{rf_file}"
                result = subprocess.run(cmd, shell=True, capture_output=True, timeout=duration+5)
                if rf_file.exists() and rf_file.stat().st_size > 0:
                    results.append(f"{hw['emoji']} {hw['name']}: {rf_file.stat().st_size}B ✅")
                else:
                    results.append(f"{hw['emoji']} {hw['name']}: no signals (use /rf listen)")
                continue

            elif hw['type'] == 'zigbee':
                # CC2531 - need zbdump or similar
                results.append(f"{hw['emoji']} {hw['name']}: use /zigbee listen")
                continue

            elif hw['type'] == 'zwave':
                # Z-Wave dongle
                results.append(f"{hw['emoji']} {hw['name']}: use /zwave listen")
                continue

            # Check capture file
            if capture_file.exists() and capture_file.stat().st_size > 0:
                results.append(f"{hw['emoji']} {hw['name']}: {capture_file.stat().st_size}B ✅")
            else:
                results.append(f"{hw['emoji']} {hw['name']}: no data")

        except subprocess.TimeoutExpired:
            results.append(f"{hw['emoji']} {hw['name']}: timeout")
        except Exception as e:
            results.append(f"{hw['emoji']} {hw['name']}: {str(e)[:30]}")

    # Save last_capture.json for /analyze capture
    import json
    capture_summary = {
        'timestamp': timestamp,
        'duration': duration,
        'hardware': list(targets.keys()),
        'results': results,
        'files': [str(f) for f in CAPTURES_DIR.glob(f"*_{timestamp}*")],
        'formatted': '\n'.join(results)
    }
    with open(CAPTURES_DIR / 'last_capture.json', 'w') as f:
        json.dump(capture_summary, f, indent=2)

    msg = f"🔍 <b>Capture Complete</b>\n\n"
    for r in results:
        msg += f"• {r}\n"
    msg += f"\n<i>Use /analyze capture to send to AI</i>"
    send_msg(msg)


def _list_captures(send_msg: Callable):
    """List all captures with numbered IDs"""
    captures = sorted(CAPTURES_DIR.glob("*.pcap"), key=lambda f: f.stat().st_mtime, reverse=True)
    captures += sorted(CAPTURES_DIR.glob("*.cap"), key=lambda f: f.stat().st_mtime, reverse=True)

    if not captures:
        send_msg("📂 No captures found\n\nUse /sniff -a to capture")
        return

    msg = "📂 <b>Captures</b>\n\n"
    for i, cap in enumerate(captures[:15], 1):
        size = cap.stat().st_size
        mtime = datetime.fromtimestamp(cap.stat().st_mtime).strftime('%m/%d %H:%M')
        cap_name = cap.stem
        msg += f"<code>{i}</code>. {cap_name} - {size}B ({mtime})\n"

    msg += f"\n<b>Analyze:</b>\n"
    msg += f"<code>/analyze capture 1</code> (by number)\n"
    msg += f"<code>/analyze capture network_20251207</code> (by name)"
    send_msg(msg)


def _resolve_to_ip(target: str, get_db: Callable) -> str:
    """Resolve UID/MAC to IP address"""
    # If already looks like IP, return it
    if re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', target):
        return target

    if get_db:
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT ip FROM devices
                WHERE uid = UPPER(?) OR UPPER(mac) = UPPER(?)
            """, (target, target))
            device = cursor.fetchone()
            conn.close()
            if device and device[0]:
                return device[0]
        except:
            pass
    return target


def _build_tcpdump_filter(target_ip: str, filter_type: str) -> str:
    """Build tcpdump filter expression"""
    filters = []

    # Exclude SSH to not capture our own connection
    filters.append('not port 22')

    if target_ip:
        filters.append(f'host {target_ip}')

    if filter_type == 'dns':
        filters.append('port 53')
    elif filter_type == 'http':
        filters.append('port 80')
    elif filter_type == 'https':
        filters.append('port 443')
    elif filter_type == 'arp':
        filters.append('arp')
    elif filter_type == 'icmp':
        filters.append('icmp')

    return ' and '.join(filters)


def _sniff_analyze(send_msg: Callable, get_db: Callable, parsed: dict):
    """Quick capture + AI analysis (replaces /capture functionality)"""
    duration = parsed.get('duration', 10)
    mode = parsed.get('mode', 'default')

    # Adjust duration/packet count by mode
    if mode == 'quick':
        duration = min(duration, 5)
        packet_count = 30
    elif mode == 'advanced':
        duration = max(duration, 15)
        packet_count = 200
    else:
        packet_count = 100

    send_msg(f"🔮 <b>Analyzing Network...</b> ({duration}s)")

    # Get interface
    iface = 'end0'
    try:
        for test_iface in ['eth0', 'end0', 'enp0s3']:
            check = subprocess.run(['ip', 'link', 'show', test_iface], capture_output=True, timeout=2)
            if check.returncode == 0:
                iface = test_iface
                break
    except:
        pass

    # Quick capture (text mode for parsing)
    cmd = ['timeout', str(duration), 'tcpdump', '-i', iface, '-nn', '-c', str(packet_count), 'not port 22']
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 5)
        capture_text = result.stdout + result.stderr
    except Exception as e:
        send_msg(f"❌ Capture failed: {e}")
        return

    # Parse capture
    packets = _parse_tcpdump(capture_text)
    if not packets:
        send_msg("📡 No packets captured")
        return

    # Build summary for AI
    summary = {
        'packet_count': len(packets),
        'protocols': {},
        'src_ips': {},
        'dst_ips': {},
        'ports': {}
    }

    for p in packets:
        proto = p.get('proto', 'other')
        summary['protocols'][proto] = summary['protocols'].get(proto, 0) + 1
        if p.get('src'):
            summary['src_ips'][p['src']] = summary['src_ips'].get(p['src'], 0) + 1
        if p.get('dst'):
            summary['dst_ips'][p['dst']] = summary['dst_ips'].get(p['dst'], 0) + 1
        if p.get('dport'):
            summary['ports'][p['dport']] = summary['ports'].get(p['dport'], 0) + 1

    # Format for AI
    ai_data = f"PACKET CAPTURE ({len(packets)} packets, {duration}s)\n\n"
    ai_data += "PROTOCOLS:\n"
    for proto, count in sorted(summary['protocols'].items(), key=lambda x: -x[1]):
        ai_data += f"- {proto}: {count}\n"
    ai_data += "\nTOP SOURCES:\n"
    for ip, count in sorted(summary['src_ips'].items(), key=lambda x: -x[1])[:5]:
        ai_data += f"- {ip}: {count}\n"
    ai_data += "\nTOP DESTINATIONS:\n"
    for ip, count in sorted(summary['dst_ips'].items(), key=lambda x: -x[1])[:5]:
        ai_data += f"- {ip}: {count}\n"
    ai_data += "\nSAMPLE PACKETS:\n"
    for p in packets[:10]:
        ai_data += f"- {p.get('src', '?')} → {p.get('dst', '?')} [{p.get('proto', '?')}]\n"

    # Save for /analyze
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    last_capture = CAPTURES_DIR / "last_capture.json"
    with open(last_capture, 'w') as f:
        json.dump({'summary': summary, 'raw': ai_data, 'packets': packets[:50]}, f)

    # Quick response (no AI call for basic mode)
    if mode == 'quick':
        msg = f"📡 <b>Capture Summary</b>\n\n"
        msg += f"Packets: {len(packets)}\n"
        for proto, count in sorted(summary['protocols'].items(), key=lambda x: -x[1])[:5]:
            msg += f"• {proto}: {count}\n"
        msg += f"\n<i>Use /analyze capture for AI analysis</i>"
        send_msg(msg)
        return

    # Send to AI for analysis (advanced mode or default)
    send_msg("🔮 <i>Consulting the Oracle...</i>")

    # Try to call AI analysis
    try:
        from scripts.ai_command import handle_analyze
        handle_analyze(send_msg, "capture")
    except Exception as e:
        # Fallback: just show summary
        msg = f"📡 <b>Capture Complete</b>\n\n"
        msg += f"Packets: {len(packets)}\n\n"
        for proto, count in sorted(summary['protocols'].items(), key=lambda x: -x[1])[:5]:
            msg += f"• {proto}: {count}\n"
        msg += f"\n<i>/analyze capture for Oracle</i>"
        send_msg(msg)


def _quick_sniff(send_msg: Callable, duration: int, target_ip: str, filter_type: str, mode: str = 'default'):
    """Run quick packet capture"""
    mode_label = {'quick': '⚡', 'advanced': '🔬', 'default': ''}
    prefix = mode_label.get(mode, '')
    send_msg(f"🔍 {prefix}<b>Sniffing...</b> ({duration}s)\n<i>Capturing packets...</i>")

    filter_expr = _build_tcpdump_filter(target_ip, filter_type)

    try:
        # Detect interface - try common ones
        iface = DEFAULT_IFACE
        try:
            # Check which interface exists
            for test_iface in ['eth0', 'end0', 'enp0s3', 'wlan0']:
                check = subprocess.run(['ip', 'link', 'show', test_iface],
                                       capture_output=True, timeout=2)
                if check.returncode == 0:
                    iface = test_iface
                    break
        except:
            pass

        # Build command - filter_expr must be at the end for tcpdump
        cmd_parts = ['timeout', str(duration), 'tcpdump', '-i', iface, '-n', '-c', '50']
        if filter_expr:
            cmd_parts.append(filter_expr)

        cmd_str = ' '.join(cmd_parts)

        result = subprocess.run(
            cmd_str,
            shell=True,
            capture_output=True,
            text=True,
            timeout=duration + 5
        )

        output = result.stdout + result.stderr

        # Parse and format output
        packets = _parse_tcpdump(output)

        if not packets:
            send_msg("📡 <b>Capture Complete</b>\n\nNo packets captured")
            return

        msg = f"📡 <b>Capture Complete</b>\n"
        msg += f"<i>{len(packets)} packets in {duration}s</i>\n\n"

        # Summarize by protocol/port
        summary = {}
        for p in packets:
            key = p.get('proto', 'other')
            if key not in summary:
                summary[key] = {'count': 0, 'hosts': set()}
            summary[key]['count'] += 1
            if p.get('dst'):
                summary[key]['hosts'].add(p['dst'].split('.')[0] if '.' in p['dst'] else p['dst'])

        for proto, data in sorted(summary.items(), key=lambda x: -x[1]['count'])[:8]:
            msg += f"• <b>{proto}</b>: {data['count']} pkts\n"

        # Show some raw packets
        msg += "\n<b>Sample:</b>\n"
        for p in packets[:5]:
            line = f"  {p.get('src', '?')} → {p.get('dst', '?')}"
            if p.get('info'):
                line += f" [{p['info'][:20]}]"
            msg += line + "\n"

        send_msg(msg)

    except subprocess.TimeoutExpired:
        send_msg("⏱️ Capture timed out")
    except Exception as e:
        send_msg(f"❌ Capture error: {e}")


def _parse_tcpdump(output: str) -> list:
    """Parse tcpdump output into structured packets"""
    packets = []

    for line in output.split('\n'):
        if not line.strip() or 'listening on' in line or 'packets captured' in line:
            continue

        packet = {}

        # Try to extract IPs - common pattern: IP src > dst:
        ip_match = re.search(r'IP (\d+\.\d+\.\d+\.\d+)[\.\d]* > (\d+\.\d+\.\d+\.\d+)[\.\d]*', line)
        if ip_match:
            packet['src'] = ip_match.group(1)
            packet['dst'] = ip_match.group(2)

        # Detect protocol/port
        if '.53:' in line or '.53 ' in line or 'domain' in line.lower():
            packet['proto'] = 'DNS'
            # Try to extract query
            dns_match = re.search(r'A\? ([^\s]+)', line)
            if dns_match:
                packet['info'] = dns_match.group(1)
        elif '.80:' in line or '.80 ' in line:
            packet['proto'] = 'HTTP'
        elif '.443:' in line or '.443 ' in line:
            packet['proto'] = 'HTTPS'
        elif 'ARP' in line:
            packet['proto'] = 'ARP'
            arp_match = re.search(r'who-has (\S+)', line)
            if arp_match:
                packet['info'] = f"who-has {arp_match.group(1)}"
        elif 'ICMP' in line:
            packet['proto'] = 'ICMP'
        elif '.22:' in line:
            packet['proto'] = 'SSH'
        elif '.5353:' in line:
            packet['proto'] = 'mDNS'
        elif '.67:' in line or '.68:' in line:
            packet['proto'] = 'DHCP'
        else:
            # Try to get port
            port_match = re.search(r'\.(\d+):', line)
            if port_match:
                packet['proto'] = f"port {port_match.group(1)}"
            else:
                packet['proto'] = 'other'

        if packet.get('src') or packet.get('dst'):
            packets.append(packet)

    return packets

