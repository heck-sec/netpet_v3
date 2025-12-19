"""
OSINT Command Handler for NetPet Telegram Bot
Extracted from telegram_bot.py for modularity

Usage:
    from scripts.osint_command import handle_osint_command
    handle_osint_command(args, send_msg, get_investigator)

Commands:
    /osint ip <ip>         - IP intelligence (Shodan + GeoIP)
    /osint domain <domain> - Domain WHOIS + DNS + tech
    /osint email <email>   - Email intelligence (breach check)
    /osint phone <number>  - Phone number OSINT
    /osint username <name> - Username search across sites
    /osint subdomain <dom> - Subdomain enumeration
    /osint tech <url>      - Technology detection
    /osint headers <url>   - Security headers check
    /osint ports <ip>      - Quick port scan
    /osint search <query>  - General OSINT guidance
"""
from typing import List, Callable, Optional, Any
import subprocess
import socket
import json


def handle_osint_command(
    args: List[str],
    send_msg: Callable[[str], None],
    get_investigator: Callable
):
    """Handle /osint <subcommand> <target>"""

    if not args:
        send_msg(
            "🔍 <b>OSINT Commands</b>\n\n"
            "<b>Passive Recon:</b>\n"
            "/osint ip &lt;ip&gt; - IP intel (Shodan + GeoIP)\n"
            "/osint domain &lt;domain&gt; - WHOIS + DNS\n"
            "/osint email &lt;email&gt; - Email breach check\n"
            "/osint phone &lt;number&gt; - Phone lookup\n"
            "/osint username &lt;name&gt; - Find accounts\n"
            "/osint subdomain &lt;domain&gt; - Subdomain enum\n\n"
            "<b>Active Recon:</b>\n"
            "/osint tech &lt;url&gt; - Tech detection\n"
            "/osint headers &lt;url&gt; - Security headers\n"
            "/osint ports &lt;ip&gt; - Quick port scan\n\n"
            "<b>Research:</b>\n"
            "/osint search &lt;query&gt; - OSINT guidance\n\n"
            "<i>💡 Use /privacy for corporate alternatives</i>"
        )
        return

    subcommand = args[0].lower()

    # Commands that need a target
    needs_target = ['ip', 'domain', 'email', 'phone', 'username', 'subdomain', 'tech', 'headers', 'ports']

    if subcommand in needs_target and len(args) < 2:
        send_msg(f"❌ Usage: /osint {subcommand} &lt;target&gt;")
        return

    target = args[1] if len(args) > 1 else None

    try:
        investigator = get_investigator()

        if subcommand == 'ip':
            _handle_ip(target, send_msg, investigator)
        elif subcommand == 'domain':
            _handle_domain(target, send_msg)
        elif subcommand == 'email':
            _handle_email(target, send_msg)
        elif subcommand == 'phone':
            _handle_phone(target, send_msg)
        elif subcommand == 'username' or subcommand == 'user':
            _handle_username(target, send_msg)
        elif subcommand == 'subdomain':
            _handle_subdomain(target, send_msg)
        elif subcommand == 'tech':
            _handle_tech(target, send_msg)
        elif subcommand == 'headers':
            _handle_headers(target, send_msg)
        elif subcommand == 'ports':
            _handle_ports(target, send_msg)
        elif subcommand == 'search':
            _handle_search(' '.join(args[1:]) if len(args) > 1 else '', send_msg)
        else:
            send_msg(f"❌ Unknown OSINT subcommand: {subcommand}\nUse /osint for help")

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _handle_ip(target: str, send_msg: Callable, investigator: Any):
    """IP intelligence lookup"""
    send_msg(f"🔍 Gathering intelligence on <code>{target}</code>...")

    result = investigator.investigate_ip(target)

    message = f"🔍 <b>IP Intelligence</b>\n\n<b>Target:</b> <code>{target}</code>\n\n"

    # GeoIP info
    geo = result.get('geolocation', {})
    if geo and not geo.get('error'):
        if geo.get('country'):
            message += f"<b>Location:</b>\n"
            message += f"• Country: {geo.get('country', 'Unknown')}\n"
            if geo.get('city'):
                message += f"• City: {geo.get('city')}\n"
            if geo.get('latitude') and geo.get('longitude'):
                message += f"• Coords: {geo['latitude']:.4f}, {geo['longitude']:.4f}\n"
            message += "\n"

    # Shodan info
    shodan = result.get('shodan', {})
    if shodan.get('found'):
        message += f"<b>Shodan Data:</b>\n"
        if shodan.get('org'):
            message += f"• Org: {shodan['org']}\n"
        if shodan.get('isp'):
            message += f"• ISP: {shodan['isp']}\n"
        if shodan.get('ports'):
            ports_str = ', '.join(map(str, shodan['ports'][:10]))
            message += f"• Open Ports: {ports_str}\n"
        if shodan.get('vulns'):
            message += f"• Vulnerabilities: {len(shodan['vulns'])}\n"
        if shodan.get('hostnames'):
            message += f"• Hostnames: {', '.join(shodan['hostnames'][:3])}\n"
    elif not shodan.get('available', True):
        message += f"\n💡 {shodan.get('message', 'Shodan not available')}\n"

    send_msg(message)


def _handle_domain(target: str, send_msg: Callable):
    """Domain WHOIS and DNS lookup"""
    import socket
    import subprocess

    send_msg(f"🔍 Looking up domain <code>{target}</code>...")

    message = f"🔍 <b>Domain Intelligence</b>\n\n<b>Domain:</b> <code>{target}</code>\n\n"

    # DNS lookup
    try:
        ip = socket.gethostbyname(target)
        message += f"<b>DNS:</b>\n• A Record: <code>{ip}</code>\n\n"
    except:
        message += f"<b>DNS:</b> Unable to resolve\n\n"

    # WHOIS lookup
    try:
        whois_result = subprocess.run(['whois', target], capture_output=True, text=True, timeout=10)
        if whois_result.returncode == 0:
            whois_lines = whois_result.stdout.split('\n')
            registrar = created = expires = None
            for line in whois_lines:
                if 'Registrar:' in line:
                    registrar = line.split(':', 1)[1].strip()
                elif 'Creation Date:' in line or 'Created:' in line:
                    created = line.split(':', 1)[1].strip()[:10]
                elif 'Expir' in line:
                    expires = line.split(':', 1)[1].strip()[:10]
            message += f"<b>WHOIS:</b>\n"
            if registrar:
                message += f"• Registrar: {registrar}\n"
            if created:
                message += f"• Created: {created}\n"
            if expires:
                message += f"• Expires: {expires}\n"
    except:
        message += f"<b>WHOIS:</b> Lookup failed\n"

    send_msg(message)


def _handle_email(target: str, send_msg: Callable):
    """Email intelligence with breach checking"""
    message = f"🔍 <b>Email Intelligence</b>\n\n<b>Email:</b> <code>{target}</code>\n\n"

    if '@' in target:
        local_part, domain = target.split('@')
        message += f"<b>Domain:</b> {domain}\n"

        # Domain check
        try:
            socket.gethostbyname(domain)
            message += f"• Domain Status: ✅ Active\n"
        except:
            message += f"• Domain Status: ❌ Invalid/Unreachable\n"

        # Known provider analysis
        provider_info = {
            'gmail.com': ('Google', '⚠️ Corporate surveillance'),
            'googlemail.com': ('Google', '⚠️ Corporate surveillance'),
            'yahoo.com': ('Yahoo/Verizon', '⚠️ Major breaches, tracking'),
            'hotmail.com': ('Microsoft', '⚠️ Telemetry, corporate'),
            'outlook.com': ('Microsoft', '⚠️ Telemetry, corporate'),
            'icloud.com': ('Apple', '⚠️ Walled garden, can be locked'),
            'protonmail.com': ('Proton', '✅ E2E encrypted, Swiss'),
            'proton.me': ('Proton', '✅ E2E encrypted, Swiss'),
            'tutanota.com': ('Tutanota', '✅ E2E encrypted, German'),
            'tutamail.com': ('Tutanota', '✅ E2E encrypted, German'),
            'pm.me': ('Proton', '✅ E2E encrypted, Swiss'),
            'simplelogin.co': ('SimpleLogin/Proton', '✅ Alias service'),
            'anonaddy.me': ('AnonAddy', '✅ Alias service'),
            'duck.com': ('DuckDuckGo', '✅ Privacy email aliases'),
            'mozmail.com': ('Firefox Relay', '✅ Privacy aliases'),
        }

        if domain.lower() in provider_info:
            provider, status = provider_info[domain.lower()]
            message += f"• Provider: {provider}\n"
            message += f"• Privacy: {status}\n"

        message += f"\n<b>🔗 Check Breaches:</b>\n"
        message += f"• <a href='https://haveibeenpwned.com/account/{target}'>HaveIBeenPwned</a>\n"
        message += f"• <a href='https://dehashed.com/search?query={target}'>DeHashed</a>\n"

        message += f"\n<b>🔍 Find Accounts:</b>\n"
        message += f"• <code>/osint username {local_part}</code>\n"

        message += f"\n💡 <b>Privacy Tip:</b> Use email aliases!\n"
        message += f"• SimpleLogin (Proton): simplelogin.io\n"
        message += f"• AnonAddy: anonaddy.com\n"
        message += f"• Firefox Relay: relay.firefox.com"
    else:
        message += "❌ Invalid email format"

    send_msg(message)


def _handle_phone(target: str, send_msg: Callable):
    """Phone number OSINT using phonenumbers library"""
    message = f"📱 <b>Phone Intelligence</b>\n\n"

    # Clean the number
    phone = target.replace(' ', '').replace('-', '').replace('(', '').replace(')', '').replace('.', '')
    if not phone.startswith('+'):
        # Assume US if no country code
        if len(phone) == 10:
            phone = '+1' + phone
        elif len(phone) == 11 and phone.startswith('1'):
            phone = '+' + phone

    message += f"<b>Number:</b> <code>{phone}</code>\n\n"

    try:
        import phonenumbers
        from phonenumbers import geocoder, carrier, timezone

        parsed = phonenumbers.parse(phone)

        # Validation
        is_valid = phonenumbers.is_valid_number(parsed)
        is_possible = phonenumbers.is_possible_number(parsed)

        message += f"<b>Valid:</b> {'✅ Yes' if is_valid else '❌ No'}\n"

        if is_valid or is_possible:
            # Country
            country = geocoder.description_for_number(parsed, 'en')
            if country:
                message += f"<b>Location:</b> {country}\n"

            # Carrier
            carrier_name = carrier.name_for_number(parsed, 'en')
            if carrier_name:
                message += f"<b>Carrier:</b> {carrier_name}\n"

            # Timezone
            tz_list = timezone.time_zones_for_number(parsed)
            if tz_list:
                message += f"<b>Timezone:</b> {', '.join(list(tz_list)[:2])}\n"

            # Number type
            num_type = phonenumbers.number_type(parsed)
            type_names = {
                0: '📱 Mobile', 1: '☎️ Landline', 2: '📱/☎️ Mobile or Landline',
                3: '📞 Toll-free', 4: '💰 Premium rate', 5: '💵 Shared cost',
                6: '📡 VoIP', 7: '👤 Personal', 8: '📟 Pager', 10: '📞 Unknown'
            }
            message += f"<b>Type:</b> {type_names.get(num_type, 'Unknown')}\n"

            # Format variations
            message += f"\n<b>Formats:</b>\n"
            message += f"• E164: <code>{phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)}</code>\n"
            message += f"• International: <code>{phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)}</code>\n"

        message += f"\n<b>🔍 More OSINT:</b>\n"
        message += f"• <a href='https://www.truecaller.com/search/{phone.replace('+', '')}'>Truecaller</a>\n"
        message += f"• <a href='https://sync.me/search/?number={phone}'>Sync.me</a>\n"

    except ImportError:
        message += "⚠️ phonenumbers library not installed\n"
        message += "Install with: pip3 install phonenumbers"
    except Exception as e:
        message += f"❌ Error parsing: {e}"

    send_msg(message)


def _handle_username(target: str, send_msg: Callable):
    """Username search across social platforms"""
    import shutil

    username = target.strip().lower()
    message = f"👤 <b>Username Search</b>\n\n<b>Target:</b> <code>{username}</code>\n\n"

    # Quick links to common platforms
    platforms = [
        ('Twitter/X', f'https://twitter.com/{username}'),
        ('GitHub', f'https://github.com/{username}'),
        ('Instagram', f'https://instagram.com/{username}'),
        ('Reddit', f'https://reddit.com/user/{username}'),
        ('LinkedIn', f'https://linkedin.com/in/{username}'),
        ('TikTok', f'https://tiktok.com/@{username}'),
        ('YouTube', f'https://youtube.com/@{username}'),
        ('Mastodon', f'https://mastodon.social/@{username}'),
        ('Keybase', f'https://keybase.io/{username}'),
        ('HackerOne', f'https://hackerone.com/{username}'),
    ]

    message += "<b>🔗 Direct Links:</b>\n"
    for name, url in platforms:
        message += f"• <a href='{url}'>{name}</a>\n"

    message += f"\n<b>🔍 Search Tools:</b>\n"
    message += f"• <a href='https://whatsmyname.app/?q={username}'>WhatsMyName</a>\n"
    message += f"• <a href='https://namechk.com/'>Namechk</a>\n"
    message += f"• <a href='https://instantusername.com/#/{username}'>InstantUsername</a>\n"

    # Try sherlock if available
    if shutil.which('sherlock'):
        message += f"\n💡 Run full search: <code>sherlock {username}</code>"

    message += f"\n\n<b>🛡️ Privacy Note:</b>\n"
    message += "Use different usernames for different contexts!\n"
    message += "Never reuse usernames across sensitive accounts."

    send_msg(message)


def _handle_search(query: str, send_msg: Callable):
    """General OSINT search guidance"""
    send_msg(
        f"🔍 <b>OSINT Search</b>\n\n"
        f"<b>Query:</b> {query}\n\n"
        f"💡 <b>Recommended Tools:</b>\n"
        f"• Google Dorking: site: inurl: filetype:\n"
        f"• Shodan: shodan.io\n"
        f"• Censys: search.censys.io\n"
        f"• theHarvester\n"
        f"• SpiderFoot\n\n"
        f"<b>Google Dorks:</b>\n"
        f"• <code>site:{query} filetype:pdf</code>\n"
        f"• <code>site:{query} inurl:admin</code>\n"
        f"• <code>site:{query} ext:sql|bak|log</code>\n\n"
        f"<i>Use /research target {query} to track this target</i>"
    )


def _handle_subdomain(domain: str, send_msg: Callable):
    """Subdomain enumeration"""
    import shutil

    # Clean domain
    domain = domain.lower().replace('https://', '').replace('http://', '').rstrip('/')

    send_msg(f"🔍 Enumerating subdomains for <code>{domain}</code>...")

    subdomains = []

    # Try subfinder
    if shutil.which('subfinder'):
        try:
            result = subprocess.run(
                ['subfinder', '-d', domain, '-silent'],
                capture_output=True, text=True, timeout=120
            )
            subdomains = [s.strip() for s in result.stdout.split('\n') if s.strip()]
        except Exception as e:
            send_msg(f"⚠️ Subfinder error: {e}")
    else:
        send_msg("⚠️ subfinder not installed. Install with: go install -v github.com/projectdiscovery/subfinder/v2/cmd/subfinder@latest")
        return

    if not subdomains:
        send_msg(f"No subdomains found for {domain}")
        return

    msg = f"🌐 <b>Subdomains for {domain}</b>\n\n"
    msg += f"<b>Found:</b> {len(subdomains)}\n\n"

    for sub in subdomains[:30]:
        msg += f"• {sub}\n"

    if len(subdomains) > 30:
        msg += f"\n<i>... +{len(subdomains) - 30} more</i>"

    msg += f"\n\n💡 Track this target: <code>/research target {domain}</code>"

    send_msg(msg)


def _handle_tech(target: str, send_msg: Callable):
    """Technology detection"""
    import shutil
    import requests

    # Normalize URL
    if not target.startswith('http'):
        target = f'https://{target}'

    send_msg(f"🔍 Detecting technologies on <code>{target}</code>...")

    results = {'server': None, 'tech': [], 'headers': {}}

    # Get headers first
    try:
        resp = requests.get(target, timeout=10, allow_redirects=True, verify=False)
        results['headers'] = dict(resp.headers)
        results['server'] = resp.headers.get('Server')

        # Check for common tech indicators
        headers = str(resp.headers).lower()
        body = resp.text.lower()[:10000]

        tech_indicators = {
            'Next.js': ['x-nextjs', '__next', '_next/static'],
            'React': ['react', 'reactdom'],
            'Vue.js': ['vue.js', '__vue__'],
            'Angular': ['ng-version', 'angular'],
            'WordPress': ['wp-content', 'wordpress'],
            'Cloudflare': ['cloudflare', 'cf-ray'],
            'AWS': ['awselb', 'x-amz'],
            'Vercel': ['vercel', 'x-vercel'],
            'Nginx': ['nginx'],
            'Apache': ['apache'],
        }

        for tech, indicators in tech_indicators.items():
            if any(ind in headers or ind in body for ind in indicators):
                results['tech'].append(tech)

    except Exception as e:
        send_msg(f"❌ Error fetching {target}: {e}")
        return

    # Try whatweb if available
    if shutil.which('whatweb'):
        try:
            result = subprocess.run(
                ['whatweb', '--color=never', '-a', '3', target],
                capture_output=True, text=True, timeout=30
            )
            results['whatweb'] = result.stdout[:500]
        except:
            pass

    msg = f"🔧 <b>Technology Stack</b>\n\n"
    msg += f"<b>Target:</b> {target}\n\n"

    if results['server']:
        msg += f"<b>Server:</b> {results['server']}\n"

    if results['tech']:
        msg += f"<b>Detected:</b>\n"
        for t in results['tech']:
            msg += f"  • {t}\n"
        msg += "\n"

    # Security headers check
    security_headers = ['Strict-Transport-Security', 'Content-Security-Policy',
                        'X-Frame-Options', 'X-Content-Type-Options']
    missing = [h for h in security_headers if h not in results['headers']]

    if missing:
        msg += f"<b>⚠️ Missing Security Headers:</b>\n"
        for h in missing[:4]:
            msg += f"  • {h}\n"

    send_msg(msg)


def _handle_headers(target: str, send_msg: Callable):
    """Security headers analysis"""
    import requests

    if not target.startswith('http'):
        target = f'https://{target}'

    send_msg(f"🔍 Checking security headers on <code>{target}</code>...")

    try:
        resp = requests.get(target, timeout=10, allow_redirects=True, verify=False)
        headers = resp.headers

        msg = f"🔒 <b>Security Headers Analysis</b>\n\n"
        msg += f"<b>Target:</b> {target}\n"
        msg += f"<b>Status:</b> {resp.status_code}\n\n"

        security_checks = {
            'Strict-Transport-Security': ('🔒 HSTS', True),
            'Content-Security-Policy': ('🛡️ CSP', True),
            'X-Frame-Options': ('🖼️ Clickjacking', True),
            'X-Content-Type-Options': ('📄 MIME Sniffing', True),
            'X-XSS-Protection': ('🚫 XSS Filter', False),  # Deprecated but still checked
            'Referrer-Policy': ('🔗 Referrer', True),
            'Permissions-Policy': ('🎛️ Permissions', True),
        }

        present = []
        missing = []

        for header, (label, important) in security_checks.items():
            if header in headers:
                value = headers[header][:50]
                present.append(f"✅ {label}: <code>{value}</code>")
            elif important:
                missing.append(f"❌ {label}: Missing")

        if present:
            msg += "<b>Present:</b>\n"
            for p in present:
                msg += f"  {p}\n"
            msg += "\n"

        if missing:
            msg += "<b>Missing (Security Risk):</b>\n"
            for m in missing:
                msg += f"  {m}\n"

        # Score
        score = len(present) / len(security_checks) * 100
        grade = 'A' if score >= 80 else 'B' if score >= 60 else 'C' if score >= 40 else 'D' if score >= 20 else 'F'
        msg += f"\n<b>Security Score:</b> {grade} ({score:.0f}%)"

        send_msg(msg)

    except Exception as e:
        send_msg(f"❌ Error: {e}")


def _handle_ports(target: str, send_msg: Callable):
    """Quick port scan"""
    import shutil

    # Extract IP/hostname
    target = target.replace('https://', '').replace('http://', '').split('/')[0].split(':')[0]

    send_msg(f"🔍 Quick port scan on <code>{target}</code>...")

    # Try to resolve if hostname
    try:
        ip = socket.gethostbyname(target)
        if ip != target:
            send_msg(f"📍 Resolved to: {ip}")
    except:
        ip = target

    open_ports = []

    # Try naabu (fast) first
    if shutil.which('naabu'):
        try:
            result = subprocess.run(
                ['naabu', '-host', ip, '-top-ports', '100', '-silent'],
                capture_output=True, text=True, timeout=60
            )
            for line in result.stdout.split('\n'):
                if ':' in line:
                    port = line.split(':')[-1].strip()
                    if port.isdigit():
                        open_ports.append(int(port))
        except Exception as e:
            send_msg(f"⚠️ naabu error: {e}")

    # Fallback to socket scan for common ports
    if not open_ports:
        common_ports = [21, 22, 23, 25, 53, 80, 110, 143, 443, 445, 993, 995, 3306, 3389, 5432, 8080, 8443]
        for port in common_ports:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(0.5)
                    if s.connect_ex((ip, port)) == 0:
                        open_ports.append(port)
            except:
                pass

    if not open_ports:
        send_msg(f"🛡️ No open ports found on {target} (top 100)")
        return

    # Comprehensive service mapping
    services = {
        # Standard services
        20: 'FTP-Data', 21: 'FTP', 22: 'SSH', 23: 'Telnet', 25: 'SMTP',
        53: 'DNS', 67: 'DHCP', 68: 'DHCP', 69: 'TFTP', 80: 'HTTP',
        88: 'Kerberos', 110: 'POP3', 111: 'RPC', 119: 'NNTP', 123: 'NTP',
        135: 'MS-RPC', 137: 'NetBIOS', 138: 'NetBIOS', 139: 'NetBIOS',
        143: 'IMAP', 161: 'SNMP', 162: 'SNMP-Trap', 179: 'BGP',
        389: 'LDAP', 443: 'HTTPS', 445: 'SMB', 464: 'Kerberos',
        465: 'SMTPS', 500: 'IKE/VPN', 513: 'rlogin', 514: 'syslog/rsh',
        515: 'LPD', 520: 'RIP', 523: 'IBM-DB2', 548: 'AFP',
        554: 'RTSP', 587: 'Submission', 593: 'MS-RPC', 631: 'CUPS/IPP',
        636: 'LDAPS', 873: 'rsync', 902: 'VMware', 990: 'FTPS',
        993: 'IMAPS', 995: 'POP3S', 1080: 'SOCKS', 1194: 'OpenVPN',
        1433: 'MSSQL', 1434: 'MSSQL-Browser', 1521: 'Oracle',
        1701: 'L2TP', 1723: 'PPTP', 1883: 'MQTT', 2049: 'NFS',
        2121: 'FTP-Alt', 2181: 'Zookeeper', 2375: 'Docker',
        2376: 'Docker-TLS', 3000: 'Dev-Server', 3128: 'Squid',
        3268: 'AD-GC', 3269: 'AD-GC-SSL', 3306: 'MySQL', 3389: 'RDP',
        4000: 'Dev-Server', 4369: 'EPMD', 4443: 'HTTPS-Alt',
        5000: 'UPnP/Flask', 5001: 'Synology', 5009: 'Apple-AirPort',
        5051: 'ITA-Agent', 5060: 'SIP', 5061: 'SIP-TLS',
        5101: 'Talarian', 5190: 'AIM/ICQ', 5222: 'XMPP',
        5353: 'mDNS', 5357: 'WSD', 5432: 'PostgreSQL', 5555: 'ADB',
        5672: 'AMQP', 5900: 'VNC', 5984: 'CouchDB', 5985: 'WinRM',
        5986: 'WinRM-SSL', 6000: 'X11', 6379: 'Redis',
        6443: 'Kubernetes', 6646: 'McAfee', 6667: 'IRC',
        7001: 'WebLogic', 7002: 'WebLogic-SSL', 7070: 'RealServer',
        8000: 'HTTP-Alt', 8008: 'HTTP-Alt', 8080: 'HTTP-Proxy',
        8081: 'HTTP-Alt', 8088: 'HTTP-Alt', 8443: 'HTTPS-Alt',
        8888: 'HTTP-Alt', 8883: 'MQTT-SSL', 9000: 'PHP-FPM',
        9001: 'Tor-Control', 9042: 'Cassandra', 9090: 'Prometheus',
        9092: 'Kafka', 9200: 'Elasticsearch', 9300: 'Elasticsearch',
        10000: 'Webmin', 10250: 'Kubelet', 11211: 'Memcached',
        15672: 'RabbitMQ', 27017: 'MongoDB', 28017: 'MongoDB-Web',
        # Dynamic/Private ports (common high ports)
        49152: 'Dynamic', 49153: 'Dynamic', 49154: 'Dynamic',
        49155: 'Dynamic', 49156: 'Dynamic', 49157: 'Dynamic',
    }

    msg = f"🔓 <b>Open Ports on {target}</b>\n\n"

    for port in sorted(open_ports):
        service = services.get(port, 'Unknown')
        msg += f"  • {port}: {service}\n"

    msg += f"\n<b>Total:</b> {len(open_ports)} open ports"
    msg += f"\n\n💡 Deep scan: <code>/scan ports {target}</code>"

    send_msg(msg)

