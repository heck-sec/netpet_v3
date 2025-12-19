"""
NetPet /scan command - Security scanning suite

Usage:
    /scan <uid|ip>           → Quick port scan
    /scan vuln <uid|ip>      → Vulnerability scan (nmap --script vuln)
    /scan ports <uid|ip>     → Detailed port scan
    /scan os <uid|ip>        → OS fingerprinting
    /scan full <uid|ip>      → Full security audit
    /scan nuclei <url>       → Nuclei vulnerability scan
"""

import sqlite3
import subprocess
import json
import re
from datetime import datetime
from typing import List, Dict, Optional, Callable

DB_PATH = "/opt/netpet/db/grimoire.db"


def handle_scan_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /scan command"""
    if not args:
        _show_help(send_msg)
        return

    subcommand = args[0].lower()

    # Check if first arg is a subcommand or a target
    if subcommand in ['vuln', 'ports', 'os', 'full', 'nuclei', 'help']:
        if subcommand == 'help':
            _show_help(send_msg)
            return
        if len(args) < 2:
            send_msg(f"❌ Usage: /scan {subcommand} &lt;target&gt;")
            return
        target = args[1]
        scan_type = subcommand
    else:
        # First arg is the target, default to quick scan
        target = args[0]
        scan_type = 'quick'

    # Resolve target to IP
    ip = _resolve_target(target, get_db)
    if not ip:
        send_msg(f"❌ Could not resolve target: {target}\n\nTry IP address or device UID")
        return

    send_msg(f"🔍 Starting {scan_type} scan on {ip}...")

    if scan_type == 'quick':
        _quick_scan(ip, target, send_msg, get_db)
    elif scan_type == 'vuln':
        _vuln_scan(ip, target, send_msg, get_db)
    elif scan_type == 'ports':
        _port_scan(ip, target, send_msg, get_db)
    elif scan_type == 'os':
        _os_scan(ip, target, send_msg, get_db)
    elif scan_type == 'full':
        _full_scan(ip, target, send_msg, get_db)
    elif scan_type == 'nuclei':
        _nuclei_scan(target, send_msg, get_db)  # nuclei takes URL directly


def _show_help(send_msg: Callable):
    send_msg(
        "🔍 <b>Security Scanner</b>\n\n"
        "<b>Quick scans:</b>\n"
        "/scan &lt;uid|ip&gt; - Port scan\n"
        "/scan ports &lt;uid|ip&gt; - Detailed ports\n"
        "/scan os &lt;uid|ip&gt; - OS fingerprint\n\n"
        "<b>Vulnerability:</b>\n"
        "/scan vuln &lt;uid|ip&gt; - Nmap vulns\n"
        "/scan nuclei &lt;url&gt; - Web vulns\n"
        "/scan full &lt;uid|ip&gt; - Full audit\n\n"
        "<i>Accepts UID (4 char) or IP address</i>"
    )


def _resolve_target(target: str, get_db: Callable) -> Optional[str]:
    """Resolve UID or IP to scannable IP address"""
    # Check if already an IP
    if re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', target):
        return target

    # Try to resolve UID from database
    conn = get_db()
    if not conn:
        return None

    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Try UID lookup
    cursor.execute("""
        SELECT ip FROM devices
        WHERE UPPER(uid) = UPPER(?) AND ip IS NOT NULL
    """, (target,))
    row = cursor.fetchone()

    if row and row['ip']:
        conn.close()
        return row['ip']

    # Try MAC lookup
    clean_mac = target.replace(':', '').replace('-', '').upper()
    cursor.execute("""
        SELECT ip FROM devices
        WHERE REPLACE(REPLACE(UPPER(mac), ':', ''), '-', '') = ? AND ip IS NOT NULL
    """, (clean_mac,))
    row = cursor.fetchone()
    conn.close()

    if row and row['ip']:
        return row['ip']

    return None


def _quick_scan(ip: str, target: str, send_msg: Callable, get_db: Callable):
    """Quick nmap scan - top 100 ports"""
    try:
        result = subprocess.run(
            ['nmap', '-F', '--open', ip],
            capture_output=True, text=True, timeout=60
        )
        output = result.stdout

        # Parse results
        ports = _parse_nmap_ports(output)

        if ports:
            msg = f"🔓 <b>Open Ports on {ip}</b>\n\n"
            for port in ports:
                msg += f"• <code>{port['port']}/{port['proto']}</code> {port['service']}\n"
            msg += f"\n<i>Use /scan vuln {target} for vulnerabilities</i>"
        else:
            msg = f"✅ No open ports found on {ip}\n\n<i>Device may be firewalled or offline</i>"

        _save_scan_result(ip, 'quick', {'ports': ports}, get_db)
        send_msg(msg)

    except subprocess.TimeoutExpired:
        send_msg(f"⏱️ Scan timed out for {ip}")
    except Exception as e:
        send_msg(f"❌ Scan failed: {e}")


def _port_scan(ip: str, target: str, send_msg: Callable, get_db: Callable):
    """Detailed port scan with service versions"""
    try:
        result = subprocess.run(
            ['nmap', '-sV', '--open', '-p-', '--max-retries', '1', ip],
            capture_output=True, text=True, timeout=300
        )
        output = result.stdout
        ports = _parse_nmap_ports(output)

        if ports:
            msg = f"🔓 <b>Port Scan: {ip}</b>\n\n"
            for port in ports:
                version = port.get('version', '')
                msg += f"<code>{port['port']}/{port['proto']}</code> {port['service']}"
                if version:
                    msg += f"\n   └─ {version}"
                msg += "\n"
        else:
            msg = f"✅ No open ports on {ip}"

        _save_scan_result(ip, 'ports', {'ports': ports}, get_db)
        send_msg(msg)

    except subprocess.TimeoutExpired:
        send_msg(f"⏱️ Full port scan timed out\n\nTry /scan {target} for quick scan")
    except Exception as e:
        send_msg(f"❌ Scan failed: {e}")


def _vuln_scan(ip: str, target: str, send_msg: Callable, get_db: Callable):
    """Vulnerability scan using nmap scripts"""
    send_msg(f"⏳ Running vulnerability scan on {ip}...\nThis may take several minutes.")

    try:
        result = subprocess.run(
            ['nmap', '-sV', '--script', 'vuln', '--open', ip],
            capture_output=True, text=True, timeout=600
        )
        output = result.stdout

        vulns = _parse_nmap_vulns(output)
        ports = _parse_nmap_ports(output)

        msg = f"🛡️ <b>Vulnerability Scan: {ip}</b>\n\n"

        if vulns:
            msg += f"⚠️ <b>{len(vulns)} vulnerabilities found</b>\n\n"
            for v in vulns[:5]:  # Limit display
                severity = "🔴" if "VULNERABLE" in v.get('state', '') else "🟡"
                msg += f"{severity} <b>{v.get('name', 'Unknown')}</b>\n"
                if v.get('cve'):
                    msg += f"   CVE: {v['cve']}\n"
                if v.get('description'):
                    desc = v['description'][:100] + "..." if len(v.get('description', '')) > 100 else v.get('description', '')
                    msg += f"   {desc}\n"
                msg += "\n"

            if len(vulns) > 5:
                msg += f"<i>...and {len(vulns) - 5} more</i>\n"
        else:
            msg += "✅ No known vulnerabilities detected\n"

        if ports:
            msg += f"\n<b>Open ports:</b> {', '.join([str(p['port']) for p in ports])}"

        _save_scan_result(ip, 'vuln', {'vulns': vulns, 'ports': ports}, get_db)
        send_msg(msg)

    except subprocess.TimeoutExpired:
        send_msg(f"⏱️ Vuln scan timed out (10min limit)")
    except Exception as e:
        send_msg(f"❌ Scan failed: {e}")


def _os_scan(ip: str, target: str, send_msg: Callable, get_db: Callable):
    """OS fingerprinting scan"""
    try:
        result = subprocess.run(
            ['nmap', '-O', '--osscan-guess', ip],
            capture_output=True, text=True, timeout=120
        )
        output = result.stdout

        # Parse OS info
        os_info = []
        for line in output.split('\n'):
            if 'OS:' in line or 'Running:' in line or 'OS details:' in line:
                os_info.append(line.strip())
            elif 'Aggressive OS guesses:' in line:
                os_info.append(line.strip())

        msg = f"🖥️ <b>OS Detection: {ip}</b>\n\n"
        if os_info:
            for info in os_info:
                msg += f"• {info}\n"
        else:
            msg += "Could not determine OS\n<i>Device may block fingerprinting</i>"

        _save_scan_result(ip, 'os', {'os_info': os_info}, get_db)
        send_msg(msg)

    except subprocess.TimeoutExpired:
        send_msg(f"⏱️ OS scan timed out")
    except Exception as e:
        send_msg(f"❌ Scan failed: {e}")


def _full_scan(ip: str, target: str, send_msg: Callable, get_db: Callable):
    """Full security audit - ports + OS + vulns"""
    send_msg(f"🔒 Starting full security audit on {ip}...\nThis will take several minutes.")

    try:
        result = subprocess.run(
            ['nmap', '-sV', '-O', '--script', 'vuln', '--open', '-p-', '--max-retries', '1', ip],
            capture_output=True, text=True, timeout=900
        )
        output = result.stdout

        vulns = _parse_nmap_vulns(output)
        ports = _parse_nmap_ports(output)

        # Risk assessment
        risk_score = len(vulns) * 10 + len(ports) * 2
        if risk_score > 50:
            risk_emoji = "🔴"
            risk_level = "HIGH"
        elif risk_score > 20:
            risk_emoji = "🟠"
            risk_level = "MEDIUM"
        else:
            risk_emoji = "🟢"
            risk_level = "LOW"

        msg = f"🔒 <b>Security Audit: {ip}</b>\n\n"
        msg += f"{risk_emoji} Risk Level: <b>{risk_level}</b>\n\n"
        msg += f"📊 <b>Summary</b>\n"
        msg += f"• Open ports: {len(ports)}\n"
        msg += f"• Vulnerabilities: {len(vulns)}\n\n"

        if ports:
            msg += f"<b>Services:</b>\n"
            for p in ports[:5]:
                msg += f"• {p['port']}/{p['proto']} {p['service']}\n"
            if len(ports) > 5:
                msg += f"<i>...and {len(ports) - 5} more</i>\n"

        if vulns:
            msg += f"\n<b>Vulnerabilities:</b>\n"
            for v in vulns[:3]:
                msg += f"⚠️ {v.get('name', 'Unknown')}\n"
            if len(vulns) > 3:
                msg += f"<i>...and {len(vulns) - 3} more</i>\n"

        _save_scan_result(ip, 'full', {'vulns': vulns, 'ports': ports, 'risk_score': risk_score}, get_db)
        send_msg(msg)

    except subprocess.TimeoutExpired:
        send_msg(f"⏱️ Full audit timed out (15min limit)")
    except Exception as e:
        send_msg(f"❌ Scan failed: {e}")


def _nuclei_scan(url: str, send_msg: Callable, get_db: Callable):
    """Web vulnerability scan using nuclei"""
    # Ensure URL has protocol
    if not url.startswith('http'):
        url = f"https://{url}"

    try:
        result = subprocess.run(
            ['nuclei', '-u', url, '-severity', 'medium,high,critical', '-silent', '-json'],
            capture_output=True, text=True, timeout=300
        )

        findings = []
        for line in result.stdout.strip().split('\n'):
            if line:
                try:
                    finding = json.loads(line)
                    findings.append(finding)
                except:
                    pass

        msg = f"🌐 <b>Web Scan: {url}</b>\n\n"

        if findings:
            msg += f"⚠️ <b>{len(findings)} issues found</b>\n\n"
            for f in findings[:5]:
                sev = f.get('info', {}).get('severity', 'unknown')
                sev_emoji = {'critical': '🔴', 'high': '🟠', 'medium': '🟡'}.get(sev, '⚪')
                msg += f"{sev_emoji} {f.get('info', {}).get('name', 'Unknown')}\n"
                msg += f"   {sev.upper()} | {f.get('matched-at', url)}\n\n"
        else:
            msg += "✅ No medium+ vulnerabilities found"

        _save_scan_result(url, 'nuclei', {'findings': findings}, get_db)
        send_msg(msg)

    except subprocess.TimeoutExpired:
        send_msg(f"⏱️ Nuclei scan timed out")
    except FileNotFoundError:
        send_msg("❌ Nuclei not installed\n\nInstall: go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest")
    except Exception as e:
        send_msg(f"❌ Scan failed: {e}")


# Helper functions for parsing nmap output

def _parse_nmap_ports(output: str) -> List[Dict]:
    """Parse open ports from nmap output"""
    ports = []
    for line in output.split('\n'):
        # Match lines like: 22/tcp open ssh OpenSSH 8.9p1
        match = re.match(r'^(\d+)/(tcp|udp)\s+open\s+(\S+)\s*(.*)?', line)
        if match:
            ports.append({
                'port': int(match.group(1)),
                'proto': match.group(2),
                'service': match.group(3),
                'version': match.group(4).strip() if match.group(4) else ''
            })
    return ports


def _parse_nmap_vulns(output: str) -> List[Dict]:
    """Parse vulnerability info from nmap --script vuln output"""
    vulns = []
    current_vuln = None

    for line in output.split('\n'):
        # Detect vulnerability script output
        if '| ' in line:
            # Check for vulnerability name/CVE
            if 'VULNERABLE' in line or 'CVE-' in line:
                if current_vuln:
                    vulns.append(current_vuln)
                current_vuln = {'name': '', 'cve': '', 'description': '', 'state': ''}

                if 'VULNERABLE' in line:
                    current_vuln['state'] = 'VULNERABLE'

                # Extract CVE if present
                cve_match = re.search(r'(CVE-\d{4}-\d+)', line)
                if cve_match:
                    current_vuln['cve'] = cve_match.group(1)

            elif current_vuln:
                # Add to description
                clean_line = line.replace('|', '').strip()
                if clean_line and not clean_line.startswith('_'):
                    if not current_vuln['name'] and len(clean_line) < 60:
                        current_vuln['name'] = clean_line
                    else:
                        current_vuln['description'] += clean_line + ' '

    if current_vuln:
        vulns.append(current_vuln)

    return vulns


def _save_scan_result(target: str, scan_type: str, results: Dict, get_db: Callable):
    """Save scan results to database"""
    try:
        conn = get_db()
        if not conn:
            return

        cursor = conn.cursor()

        # Create table if not exists
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS security_scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target TEXT NOT NULL,
                scan_type TEXT NOT NULL,
                results TEXT,
                scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            INSERT INTO security_scans (target, scan_type, results)
            VALUES (?, ?, ?)
        """, (target, scan_type, json.dumps(results)))

        conn.commit()
        conn.close()
    except Exception:
        pass  # Don't fail the scan if DB save fails

