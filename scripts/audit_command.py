"""
NetPet Audit Command - Security audit for personal devices
/audit <uid|ip> - Run security audit on device
/audit network - Audit entire network
/audit quick - Quick security check
"""
import subprocess
import re
import json
from typing import List, Callable, Any
from datetime import datetime


def handle_audit_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Main handler for /audit command"""
    if not args:
        return _show_help(send_msg)

    target = args[0].lower()

    if target == 'network':
        return _audit_network(send_msg, get_db)
    elif target == 'quick':
        return _quick_audit(send_msg, get_db)
    elif target == 'help':
        return _show_help(send_msg)
    else:
        return _audit_device(send_msg, get_db, args[0])


def _show_help(send_msg: Callable):
    """Show audit command help"""
    send_msg(
        "🔐 <b>Audit Commands</b>\n\n"
        "/audit &lt;uid|ip&gt; - Full device audit\n"
        "/audit network - Network-wide audit\n"
        "/audit quick - Quick security check\n"
    )


def _audit_device(send_msg: Callable, get_db: Callable, target: str):
    """Run security audit on a specific device"""
    send_msg(f"🔐 <b>Auditing {target}...</b>\n<i>Running security checks</i>")

    # Resolve target to IP
    ip = target
    device_name = target
    mac = None

    if get_db:
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT uid, ip, mac, hostname, vendor FROM devices
                WHERE UPPER(uid) = UPPER(?) OR UPPER(mac) = UPPER(?) OR ip = ?
            """, (target, target, target))
            device = cursor.fetchone()
            conn.close()
            if device:
                device_name = device[0] or device[3] or target
                ip = device[1]
                mac = device[2]
        except:
            pass

    if not ip or not re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', ip):
        send_msg(f"❌ Could not resolve {target} to IP address")
        return

    findings = []
    score = 100

    # 1. Port scan
    try:
        result = subprocess.run(
            ['nmap', '-sT', '--open', '-T4', '-p', '1-1024,3389,5900,8080,8443', ip],
            capture_output=True, text=True, timeout=60
        )

        open_ports = []
        for line in result.stdout.split('\n'):
            match = re.match(r'^(\d+)/(tcp|udp)\s+open\s+(\S+)', line)
            if match:
                port, proto, service = match.groups()
                open_ports.append((int(port), service))

        # Check risky ports
        risky_ports = {
            21: ('FTP', 'Unencrypted file transfer'),
            23: ('Telnet', 'Unencrypted remote access'),
            3389: ('RDP', 'Windows remote desktop exposed'),
            5900: ('VNC', 'Remote desktop exposed'),
            8080: ('HTTP-Alt', 'Unencrypted web server'),
        }

        for port, service in open_ports:
            if port in risky_ports:
                name, risk = risky_ports[port]
                findings.append(('HIGH', f"⚠️ Port {port} ({name}): {risk}"))
                score -= 15
            elif port not in [22, 80, 443]:  # Common safe ports
                findings.append(('LOW', f"ℹ️ Port {port} ({service}) open"))
                score -= 2

    except subprocess.TimeoutExpired:
        findings.append(('INFO', "⏱️ Port scan timed out"))
    except Exception as e:
        findings.append(('INFO', f"Port scan error: {e}"))

    # 2. OS detection
    try:
        result = subprocess.run(
            ['nmap', '-O', '--osscan-guess', ip],
            capture_output=True, text=True, timeout=30
        )

        os_match = re.search(r'Running[: ]+(.+)', result.stdout)
        if os_match:
            os_info = os_match.group(1).strip()
            findings.append(('INFO', f"🖥️ OS: {os_info}"))

            # Check for old OS
            if any(old in os_info.lower() for old in ['windows 7', 'windows xp', 'vista']):
                findings.append(('HIGH', "⚠️ Outdated OS - security risk"))
                score -= 20

    except:
        pass

    # 3. MAC vendor check
    if mac:
        # Check for MAC randomization
        first_byte = int(mac.split(':')[0], 16)
        if first_byte & 0x02:  # Locally administered bit
            findings.append(('INFO', "🔄 MAC randomization detected (privacy+)"))
            score += 5

    # Build report
    msg = f"🔐 <b>Security Audit: {device_name}</b>\n"
    msg += f"IP: {ip}\n"
    if mac:
        msg += f"MAC: {mac}\n"
    msg += "\n"

    # Score indicator
    if score >= 80:
        grade = "🟢 GOOD"
    elif score >= 60:
        grade = "🟡 FAIR"
    elif score >= 40:
        grade = "🟠 POOR"
    else:
        grade = "🔴 CRITICAL"

    msg += f"<b>Security Score:</b> {max(0, score)}/100 {grade}\n\n"

    if findings:
        msg += "<b>Findings:</b>\n"
        for severity, finding in findings[:10]:
            msg += f"{finding}\n"
    else:
        msg += "✅ No issues found\n"

    send_msg(msg)


def _quick_audit(send_msg: Callable, get_db: Callable):
    """Quick network security check"""
    send_msg("🔐 <b>Quick Security Audit...</b>")

    findings = []

    # 1. Check for common vulnerable ports on network
    try:
        result = subprocess.run(
            ['nmap', '-sT', '-T4', '-p', '21,23,3389,5900,8080', '192.168.1.0/24', '--open'],
            capture_output=True, text=True, timeout=120
        )

        vulnerable = []
        current_host = None
        for line in result.stdout.split('\n'):
            host_match = re.search(r'Nmap scan report for (\S+)', line)
            if host_match:
                current_host = host_match.group(1)
            port_match = re.match(r'^(\d+)/(tcp|udp)\s+open', line)
            if port_match and current_host:
                vulnerable.append((current_host, port_match.group(1)))

        if vulnerable:
            findings.append(f"⚠️ Found {len(vulnerable)} risky open ports:")
            for host, port in vulnerable[:5]:
                findings.append(f"  • {host}:{port}")
        else:
            findings.append("✅ No common vulnerable ports found")

    except subprocess.TimeoutExpired:
        findings.append("⏱️ Network scan timed out")
    except Exception as e:
        findings.append(f"Scan error: {e}")

    # 2. Check DNS configuration
    try:
        result = subprocess.run(['cat', '/etc/resolv.conf'], capture_output=True, text=True)
        if '192.168.1.83' in result.stdout or '100.117' in result.stdout:
            findings.append("✅ Using private DNS (Pi-hole)")
        elif '8.8.8.8' in result.stdout or '1.1.1.1' in result.stdout:
            findings.append("⚠️ Using public DNS (not private)")
    except:
        pass

    msg = "🔐 <b>Quick Audit Results</b>\n\n"
    for f in findings:
        msg += f"{f}\n"

    send_msg(msg)


def _audit_network(send_msg: Callable, get_db: Callable):
    """Audit entire network"""
    send_msg("🔐 <b>Network Audit...</b>\n<i>This may take a few minutes</i>")

    findings = []
    device_scores = []

    # Get all known devices from database
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT uid, ip, hostname FROM devices WHERE ip IS NOT NULL LIMIT 20")
        devices = cursor.fetchall()
        conn.close()
    except:
        devices = []

    # Quick scan each device
    for uid, ip, hostname in devices[:10]:
        if not ip:
            continue

        score = 100
        device_findings = []

        try:
            result = subprocess.run(
                ['nmap', '-sT', '-T4', '-p', '21,23,3389,5900', '--open', ip],
                capture_output=True, text=True, timeout=15
            )

            for line in result.stdout.split('\n'):
                if re.match(r'^\d+/(tcp|udp)\s+open', line):
                    score -= 20
                    device_findings.append("risky port")

        except:
            pass

        name = hostname or uid or ip
        device_scores.append((name[:15], score, device_findings))

    # Build report
    msg = "🔐 <b>Network Security Audit</b>\n\n"

    if device_scores:
        msg += f"<b>Devices Scanned:</b> {len(device_scores)}\n\n"

        for name, score, issues in sorted(device_scores, key=lambda x: x[1])[:10]:
            if score >= 80:
                emoji = "🟢"
            elif score >= 50:
                emoji = "🟡"
            else:
                emoji = "🔴"
            msg += f"{emoji} {name}: {score}/100\n"

        avg_score = sum(s[1] for s in device_scores) / len(device_scores)
        msg += f"\n<b>Average Score:</b> {int(avg_score)}/100"
    else:
        msg += "No devices found in database"

    send_msg(msg)

