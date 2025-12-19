"""
Web Investigation Command Handler for NetPet Telegram Bot
Extracted from telegram_bot.py for modularity

Usage:
    from scripts.web_command import handle_web_command
    handle_web_command(args, send_msg, get_investigator)
"""
from typing import List, Callable, Optional, Any


def handle_web_command(
    args: List[str],
    send_msg: Callable[[str], None],
    get_investigator: Callable
):
    """Handle /web <subcommand> <target> [options]"""
    
    if not args:
        send_msg(
            "🌐 <b>Web Investigation Commands</b>\n\n"
            "/web scan &lt;url&gt; - Quick fingerprint\n"
            "/web tech &lt;url&gt; - Technology detection\n"
            "/web dirs &lt;url&gt; - Directory brute force\n"
            "/web vulns &lt;url&gt; - Vulnerability scan\n"
            "/web headers &lt;url&gt; - Security headers check\n"
            "/web ssl &lt;url&gt; - SSL/TLS analysis\n\n"
            "<i>⚠️ Only scan targets you own or have permission to test!</i>"
        )
        return

    subcommand = args[0].lower()

    if len(args) < 2:
        send_msg(f"❌ Usage: /web {subcommand} &lt;url&gt;")
        return

    target = args[1]

    # Normalize URL
    if not target.startswith('http'):
        target = f'http://{target}'

    try:
        investigator = get_investigator()
        if not investigator:
            send_msg("❌ Web investigator not available")
            return

        if subcommand in ['scan', 'tech']:
            _handle_tech_scan(target, send_msg, investigator)
        elif subcommand == 'dirs':
            _handle_dir_scan(target, send_msg, investigator)
        elif subcommand == 'vulns':
            _handle_vuln_scan(target, send_msg, investigator)
        elif subcommand == 'headers':
            _handle_headers(target, send_msg)
        elif subcommand == 'ssl':
            _handle_ssl(target, send_msg, investigator)
        else:
            send_msg(f"❌ Unknown web subcommand: {subcommand}")

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _handle_tech_scan(target: str, send_msg: Callable, investigator: Any):
    """Technology fingerprinting"""
    send_msg(f"🌐 Scanning <code>{target}</code>...")

    result = investigator.investigate_web(target, {
        'tech_fingerprint': True, 'dir_scan': False, 'vuln_scan': False, 'ssl_test': False
    })

    tech = result.get('tech_stack', {})
    if tech.get('error'):
        send_msg(f"❌ Scan failed: {tech['error']}")
        return

    message = f"🌐 <b>Web Technology Scan</b>\n\n<b>Target:</b> {target}\n\n"
    if tech.get('server'):
        message += f"<b>Server:</b> {tech['server']}\n"
    if tech.get('cms'):
        message += f"<b>CMS:</b> {tech['cms']}\n"
    if tech.get('frameworks'):
        message += f"<b>Frameworks:</b> {', '.join(tech['frameworks'])}\n"
    if tech.get('languages'):
        message += f"<b>Languages:</b> {', '.join(tech['languages'])}\n"

    send_msg(message)


def _handle_dir_scan(target: str, send_msg: Callable, investigator: Any):
    """Directory brute force"""
    send_msg(f"🌐 Scanning directories on <code>{target}</code>...\n<i>⚠️ This may take several minutes!</i>")

    result = investigator.investigate_web(target, {
        'tech_fingerprint': False, 'dir_scan': True, 'vuln_scan': False, 'ssl_test': False
    })

    dirs = result.get('directories', [])
    if not dirs or (len(dirs) == 1 and dirs[0].get('error')):
        error = dirs[0].get('error', 'No directories found') if dirs else 'No directories found'
        send_msg(f"❌ {error}")
        return

    message = f"🌐 <b>Directory Scan Results</b>\n\n<b>Target:</b> {target}\n<b>Found:</b> {len(dirs)} paths\n\n"
    for item in dirs[:20]:
        path = item.get('path', item.get('url', ''))
        status = item.get('status', '200')
        size = item.get('size', 0)
        message += f"• <code>{path}</code> [{status}] ({size}B)\n"

    if len(dirs) > 20:
        message += f"\n... and {len(dirs) - 20} more"

    send_msg(message)


def _handle_vuln_scan(target: str, send_msg: Callable, investigator: Any):
    """Vulnerability scanning"""
    send_msg(f"🌐 Vulnerability scanning <code>{target}</code>...\n<i>⚠️ This may take 5-10 minutes!</i>")

    result = investigator.investigate_web(target, {
        'tech_fingerprint': False, 'dir_scan': False, 'vuln_scan': True, 'ssl_test': False
    })

    vulns = result.get('vulnerabilities', [])
    if not vulns:
        send_msg(f"✅ No vulnerabilities found on {target}")
        return

    message = f"⚠️ <b>Vulnerability Scan Results</b>\n\n<b>Target:</b> {target}\n<b>Found:</b> {len(vulns)} issues\n\n"
    for vuln in vulns[:10]:
        severity = vuln.get('severity', 'Unknown')
        title = vuln.get('title', 'Unknown')
        message += f"• [{severity}] {title}\n"

    if len(vulns) > 10:
        message += f"\n... and {len(vulns) - 10} more"

    send_msg(message)


def _handle_headers(target: str, send_msg: Callable):
    """Security headers check"""
    send_msg(f"🌐 Checking security headers on <code>{target}</code>...")

    import requests
    try:
        response = requests.get(target, timeout=10, allow_redirects=True)
        headers = response.headers

        message = f"🌐 <b>Security Headers</b>\n\n<b>Target:</b> {target}\n<b>Status:</b> {response.status_code}\n\n"

        security_headers = {
            'Strict-Transport-Security': '🔒 HSTS',
            'Content-Security-Policy': '🛡️ CSP',
            'X-Frame-Options': '🖼️ Frame Options',
            'X-Content-Type-Options': '📄 Content Type',
            'X-XSS-Protection': '🚫 XSS Protection',
            'Referrer-Policy': '🔗 Referrer Policy'
        }

        for header, label in security_headers.items():
            if header in headers:
                message += f"✅ {label}: <code>{headers[header][:50]}</code>\n"
            else:
                message += f"❌ {label}: Missing\n"

        send_msg(message)
    except Exception as e:
        send_msg(f"❌ Failed to fetch headers: {e}")


def _handle_ssl(target: str, send_msg: Callable, investigator: Any):
    """SSL/TLS analysis"""
    if not target.startswith('https'):
        send_msg("❌ SSL/TLS analysis requires HTTPS URL")
        return

    send_msg(f"🌐 Analyzing SSL/TLS on <code>{target}</code>...")

    result = investigator.investigate_web(target, {
        'tech_fingerprint': False, 'dir_scan': False, 'vuln_scan': False, 'ssl_test': True
    })

    ssl_info = result.get('ssl_info', {})
    if ssl_info.get('error'):
        send_msg(f"❌ SSL analysis failed: {ssl_info['error']}")
        return

    message = f"🔒 <b>SSL/TLS Analysis</b>\n\n<b>Target:</b> {target}\n\n"
    if ssl_info.get('protocols'):
        message += f"<b>Protocols:</b> {', '.join(ssl_info['protocols'])}\n"
    if ssl_info.get('ciphers'):
        message += f"<b>Ciphers:</b> {len(ssl_info['ciphers'])} supported\n"
    if ssl_info.get('vulnerabilities'):
        message += f"\n⚠️ <b>Vulnerabilities:</b>\n"
        for vuln in ssl_info['vulnerabilities'][:5]:
            message += f"• {vuln}\n"

    send_msg(message)

