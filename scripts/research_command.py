#!/usr/bin/env python3
"""
NetPet Research Command Handler
Bug Bounty / OSINT / Vulnerability Research

Commands:
    /research                     → Dashboard
    /research target <domain>     → Add target
    /research targets             → List targets
    /research recon <id>          → Run reconnaissance
    /research cve <cve-id>        → Track CVE
    /research cves                → List tracked CVEs
    /research check <cve> [id]    → Check targets for CVE
    /research finding <id> <title>→ Log finding
    /research findings [id]       → List findings
    /research report <id>         → Generate report
"""
import os
import sys
from typing import List, Callable

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_research_command(args: List[str], send_message: Callable, get_db: Callable) -> None:
    """Handle /research command and subcommands"""
    try:
        from core.research_engine import ResearchEngine
        engine = ResearchEngine(DB_PATH)
    except ImportError as e:
        send_message(f"❌ Research engine not available: {e}")
        return

    if not args:
        _show_dashboard(engine, send_message)
        return

    subcommand = args[0].lower()
    sub_args = args[1:]

    if subcommand in ['target', 'add']:
        _handle_target_add(sub_args, engine, send_message)
    elif subcommand in ['targets', 'list']:
        _handle_targets_list(sub_args, engine, send_message)
    elif subcommand == 'recon':
        _handle_recon(sub_args, engine, send_message)
    elif subcommand == 'cve':
        _handle_cve(sub_args, engine, send_message)
    elif subcommand == 'cves':
        _handle_cves_list(engine, send_message)
    elif subcommand == 'check':
        _handle_cve_check(sub_args, engine, send_message)
    elif subcommand == 'finding':
        _handle_finding_add(sub_args, engine, send_message)
    elif subcommand == 'findings':
        _handle_findings_list(sub_args, engine, send_message)
    elif subcommand == 'report':
        _handle_report(sub_args, engine, send_message)
    elif subcommand == 'assets':
        _handle_assets(sub_args, engine, send_message)
    else:
        send_message(f"❌ Unknown subcommand: {subcommand}\nUse /research for help")


def _show_dashboard(engine, send_message: Callable) -> None:
    """Show research dashboard"""
    targets = engine.list_targets()
    active = [t for t in targets if t['status'] == 'active']
    cves = engine.get_tracked_cves()
    findings = engine.get_findings()
    
    new_findings = len([f for f in findings if f['status'] == 'new'])
    paid = sum(f.get('bounty_amount', 0) or 0 for f in findings if f['status'] == 'paid')
    
    msg = "🎯 <b>Research Dashboard</b>\n\n"
    
    msg += "<b>📊 Stats</b>\n"
    msg += f"• Active targets: {len(active)}\n"
    msg += f"• CVEs tracked: {len(cves)}\n"
    msg += f"• Total findings: {len(findings)}\n"
    msg += f"• New findings: {new_findings}\n"
    msg += f"• Bounties earned: ${paid:.2f}\n\n"
    
    # Tools status
    tools = engine.tools
    available = [t for t, v in tools.items() if v]
    missing = [t for t, v in tools.items() if not v]
    
    msg += "<b>🔧 Tools</b>\n"
    if available:
        msg += f"✅ Available: {', '.join(available)}\n"
    if missing:
        msg += f"❌ Missing: {', '.join(missing)}\n"
    msg += "\n"
    
    msg += "<b>📋 Commands</b>\n"
    msg += "/research target &lt;domain&gt; - Add target\n"
    msg += "/research targets - List all targets\n"
    msg += "/research recon &lt;id&gt; - Run recon\n"
    msg += "/research cve &lt;CVE-ID&gt; - Track CVE\n"
    msg += "/research cves - List tracked CVEs\n"
    msg += "/research check &lt;CVE&gt; - Check targets\n"
    msg += "/research finding &lt;id&gt; &lt;title&gt; - Log finding\n"
    msg += "/research findings - List findings\n"
    
    send_message(msg)


def _handle_target_add(args: List[str], engine, send_message: Callable) -> None:
    """Add a research target"""
    if not args:
        send_message("❌ Usage: /research target &lt;domain&gt; [name] [-p platform] [-u program_url]")
        return
    
    domain = args[0].lower().replace('https://', '').replace('http://', '').rstrip('/')
    name = None
    platform = None
    program_url = None
    
    # Parse flags
    i = 1
    while i < len(args):
        if args[i] == '-p' and i + 1 < len(args):
            platform = args[i + 1]
            i += 2
        elif args[i] == '-u' and i + 1 < len(args):
            program_url = args[i + 1]
            i += 2
        elif not name:
            name = args[i]
            i += 1
        else:
            i += 1
    
    target_id = engine.add_target(domain, name=name, program_url=program_url, platform=platform)
    
    msg = f"✅ <b>Target Added</b>\n\n"
    msg += f"<b>ID:</b> {target_id}\n"
    msg += f"<b>Domain:</b> {domain}\n"
    if name:
        msg += f"<b>Name:</b> {name}\n"
    if platform:
        msg += f"<b>Platform:</b> {platform}\n"
    msg += f"\n💡 Run <code>/research recon {target_id}</code> to start reconnaissance"
    
    send_message(msg)


def _handle_targets_list(args: List[str], engine, send_message: Callable) -> None:
    """List research targets"""
    status = args[0] if args else None
    targets = engine.list_targets(status=status)
    
    if not targets:
        send_message("No research targets found. Add one with /research target &lt;domain&gt;")
        return
    
    msg = "🎯 <b>Research Targets</b>\n\n"
    
    for t in targets[:20]:
        status_emoji = '🟢' if t['status'] == 'active' else '⏸️' if t['status'] == 'paused' else '📁'
        priority_emoji = '🔴' if t['priority'] == 1 else '🟡' if t['priority'] == 2 else '🟢'
        
        msg += f"{status_emoji} <b>[{t['id']}]</b> {t['domain']}\n"
        if t['program_name'] or t['platform']:
            msg += f"   {t.get('platform', '')} {t.get('program_name', '')}\n"
        msg += f"   {priority_emoji} Findings: {t['findings_count']} | ${t['bounties_earned']:.0f}\n\n"
    
    if len(targets) > 20:
        msg += f"<i>... and {len(targets) - 20} more</i>\n"

    send_message(msg)


def _handle_recon(args: List[str], engine, send_message: Callable) -> None:
    """Run reconnaissance on a target"""
    if not args:
        send_message("❌ Usage: /research recon &lt;target_id&gt; [-f for full]")
        return

    target_id = args[0]
    full_mode = '-f' in args or '-a' in args

    target = engine.get_target(target_id)
    if not target:
        send_message(f"❌ Target not found: {target_id}")
        return

    send_message(f"🔍 Starting recon on <b>{target['domain']}</b>...\n<i>This may take a few minutes</i>")

    results = engine.run_recon(target['id'], full=full_mode)

    if results.get('error'):
        send_message(f"❌ Recon failed: {results['error']}")
        return

    msg = f"✅ <b>Recon Complete: {target['domain']}</b>\n\n"

    if results['subdomains']:
        msg += f"<b>🌐 Subdomains:</b> {len(results['subdomains'])}\n"
        for sub in results['subdomains'][:10]:
            msg += f"  • {sub}\n"
        if len(results['subdomains']) > 10:
            msg += f"  <i>... +{len(results['subdomains']) - 10} more</i>\n"
        msg += "\n"

    if results['alive_hosts']:
        msg += f"<b>🟢 Alive Hosts:</b> {len(results['alive_hosts'])}\n"
        for host in results['alive_hosts'][:10]:
            status = host.get('status', '?')
            title = host.get('title', '')[:30] if host.get('title') else ''
            msg += f"  • [{status}] {host['url']}"
            if title:
                msg += f" - {title}"
            msg += "\n"

            # Show detected tech
            if host.get('tech'):
                msg += f"    Tech: {', '.join(host['tech'][:5])}\n"
        msg += "\n"

    if results.get('errors'):
        msg += f"<b>⚠️ Errors:</b>\n"
        for err in results['errors']:
            msg += f"  • {err}\n"

    msg += f"\n💡 View assets: <code>/research assets {target['id']}</code>"

    send_message(msg)


def _handle_cve(args: List[str], engine, send_message: Callable) -> None:
    """Track a CVE"""
    if not args:
        send_message(
            "❌ Usage: /research cve &lt;CVE-ID&gt; [title]\n\n"
            "Example: /research cve CVE-2025-55182 React2Shell RCE"
        )
        return

    cve_id = args[0].upper()
    if not cve_id.startswith('CVE-'):
        cve_id = f'CVE-{cve_id}'

    title = ' '.join(args[1:]) if len(args) > 1 else None

    cve_db_id = engine.track_cve(cve_id, title=title)

    msg = f"✅ <b>CVE Tracked</b>\n\n"
    msg += f"<b>CVE:</b> {cve_id}\n"
    if title:
        msg += f"<b>Title:</b> {title}\n"
    msg += f"\n💡 Check targets: <code>/research check {cve_id}</code>"

    send_message(msg)


def _handle_cves_list(engine, send_message: Callable) -> None:
    """List tracked CVEs"""
    cves = engine.get_tracked_cves()

    if not cves:
        send_message("No CVEs tracked. Add one with /research cve &lt;CVE-ID&gt;")
        return

    msg = "🛡️ <b>Tracked CVEs</b>\n\n"

    for cve in cves[:20]:
        severity_emoji = {'critical': '🔴', 'high': '🟠', 'medium': '🟡', 'low': '🟢'}.get(
            (cve.get('severity') or '').lower(), '⚪')

        msg += f"{severity_emoji} <b>{cve['cve_id']}</b>\n"
        if cve.get('title'):
            msg += f"   {cve['title']}\n"
        msg += f"   Checked: {cve['targets_checked']} | Vuln: {cve['targets_vulnerable']}\n\n"

    send_message(msg)


def _handle_cve_check(args: List[str], engine, send_message: Callable) -> None:
    """Check targets for a CVE"""
    if not args:
        send_message("❌ Usage: /research check &lt;CVE-ID&gt; [target_id]")
        return

    cve_id = args[0].upper()
    if not cve_id.startswith('CVE-'):
        cve_id = f'CVE-{cve_id}'

    target_id = int(args[1]) if len(args) > 1 and args[1].isdigit() else None

    send_message(f"🔍 Checking targets for {cve_id}...")

    results = engine.check_cve(cve_id, target_id)

    if results.get('error'):
        send_message(f"❌ {results['error']}")
        return

    msg = f"🛡️ <b>CVE Check: {cve_id}</b>\n\n"
    msg += f"Targets checked: {results['checked']}\n\n"

    if results['vulnerable']:
        msg += f"🔴 <b>VULNERABLE ({len(results['vulnerable'])}):</b>\n"
        for domain in results['vulnerable'][:10]:
            msg += f"  • {domain}\n"
        msg += "\n"

    if results['safe']:
        msg += f"🟢 <b>Safe ({len(results['safe'])}):</b>\n"
        for domain in results['safe'][:5]:
            msg += f"  • {domain}\n"
        msg += "\n"

    if results['unknown']:
        msg += f"⚪ <b>Unknown ({len(results['unknown'])}):</b>\n"
        for domain in results['unknown'][:5]:
            msg += f"  • {domain}\n"

    send_message(msg)


def _handle_finding_add(args: List[str], engine, send_message: Callable) -> None:
    """Add a finding"""
    if len(args) < 2:
        send_message(
            "❌ Usage: /research finding &lt;target_id&gt; &lt;title&gt; [-s severity] [-t type]\n\n"
            "Severity: critical, high, medium, low, info\n"
            "Type: vuln, info, recon, miscconfig\n\n"
            "Example: /research finding 1 SQL Injection in login -s high"
        )
        return

    target_id = args[0]
    target = engine.get_target(target_id)
    if not target:
        send_message(f"❌ Target not found: {target_id}")
        return

    # Parse args
    title_parts = []
    severity = 'medium'
    finding_type = 'vuln'

    i = 1
    while i < len(args):
        if args[i] == '-s' and i + 1 < len(args):
            severity = args[i + 1].lower()
            i += 2
        elif args[i] == '-t' and i + 1 < len(args):
            finding_type = args[i + 1].lower()
            i += 2
        else:
            title_parts.append(args[i])
            i += 1

    title = ' '.join(title_parts)

    finding_id = engine.add_finding(
        target['id'], title, finding_type=finding_type, severity=severity
    )

    severity_emoji = {'critical': '🔴', 'high': '🟠', 'medium': '🟡', 'low': '🟢', 'info': '🔵'}.get(severity, '⚪')

    msg = f"✅ <b>Finding Logged</b>\n\n"
    msg += f"<b>ID:</b> {finding_id}\n"
    msg += f"<b>Target:</b> {target['domain']}\n"
    msg += f"<b>Title:</b> {title}\n"
    msg += f"<b>Severity:</b> {severity_emoji} {severity.upper()}\n"
    msg += f"<b>Type:</b> {finding_type}\n"
    msg += f"\n💡 Update: <code>/research update {finding_id} -d description</code>"

    send_message(msg)


def _handle_findings_list(args: List[str], engine, send_message: Callable) -> None:
    """List findings"""
    target_id = int(args[0]) if args and args[0].isdigit() else None
    status = args[1] if len(args) > 1 else None

    findings = engine.get_findings(target_id=target_id, status=status)

    if not findings:
        send_message("No findings yet. Log one with /research finding &lt;target_id&gt; &lt;title&gt;")
        return

    msg = "🔍 <b>Research Findings</b>\n\n"

    for f in findings[:15]:
        severity_emoji = {'critical': '🔴', 'high': '🟠', 'medium': '🟡', 'low': '🟢', 'info': '🔵'}.get(
            (f.get('severity') or '').lower(), '⚪')
        status_emoji = {'new': '🆕', 'verified': '✅', 'reported': '📤', 'accepted': '✨',
                        'paid': '💰', 'duplicate': '🔄', 'invalid': '❌'}.get(f['status'], '❓')

        msg += f"{severity_emoji} <b>[{f['id']}]</b> {f['title'][:40]}\n"
        msg += f"   {status_emoji} {f['status']} | {f['domain']}\n"
        if f.get('bounty_amount'):
            msg += f"   💰 ${f['bounty_amount']:.0f}\n"
        msg += "\n"

    if len(findings) > 15:
        msg += f"<i>... and {len(findings) - 15} more</i>\n"

    send_message(msg)


def _handle_report(args: List[str], engine, send_message: Callable) -> None:
    """Generate a finding report"""
    if not args:
        send_message("❌ Usage: /research report &lt;finding_id&gt;")
        return

    finding_id = int(args[0]) if args[0].isdigit() else None
    if not finding_id:
        send_message("❌ Invalid finding ID")
        return

    findings = engine.get_findings()
    finding = next((f for f in findings if f['id'] == finding_id), None)

    if not finding:
        send_message(f"❌ Finding #{finding_id} not found")
        return

    # Generate report template
    msg = f"📝 <b>Bug Bounty Report Template</b>\n\n"
    msg += f"<b>Title:</b> {finding['title']}\n"
    msg += f"<b>Severity:</b> {finding['severity'].upper()}\n"
    msg += f"<b>Target:</b> {finding['domain']}\n\n"

    msg += "<b>Summary:</b>\n"
    msg += f"{finding.get('description') or '[Add description]'}\n\n"

    msg += "<b>Steps to Reproduce:</b>\n"
    msg += f"{finding.get('reproduction_steps') or '1. [Step 1]'}\n\n"

    msg += "<b>Impact:</b>\n"
    msg += "[Describe the security impact]\n\n"

    if finding.get('cve_id'):
        msg += f"<b>CVE:</b> {finding['cve_id']}\n\n"

    msg += "<b>Remediation:</b>\n"
    msg += "[Suggested fix]\n"

    send_message(msg)


def _handle_assets(args: List[str], engine, send_message: Callable) -> None:
    """List recon assets for a target"""
    if not args:
        send_message("❌ Usage: /research assets &lt;target_id&gt; [type]")
        return

    target_id = int(args[0]) if args[0].isdigit() else None
    asset_type = args[1] if len(args) > 1 else None

    if not target_id:
        target = engine.get_target(args[0])
        if target:
            target_id = target['id']
        else:
            send_message(f"❌ Target not found: {args[0]}")
            return

    assets = engine.get_assets(target_id, asset_type=asset_type)

    if not assets:
        send_message(f"No assets found. Run /research recon {target_id}")
        return

    msg = f"🌐 <b>Recon Assets</b>\n\n"

    # Group by type
    by_type = {}
    for a in assets:
        t = a['asset_type']
        if t not in by_type:
            by_type[t] = []
        by_type[t].append(a)

    for asset_type, items in by_type.items():
        msg += f"<b>{asset_type.upper()} ({len(items)})</b>\n"
        for item in items[:10]:
            status_emoji = {'alive': '🟢', 'dead': '🔴', 'interesting': '⭐'}.get(item['status'], '⚪')
            interesting = '⭐' if item.get('interesting') else ''
            msg += f"  {status_emoji} {item['value'][:50]} {interesting}\n"
            if item.get('tech_fingerprint'):
                try:
                    import json
                    tech = json.loads(item['tech_fingerprint'])
                    if tech:
                        msg += f"     Tech: {', '.join(tech[:3])}\n"
                except:
                    pass
        if len(items) > 10:
            msg += f"  <i>... +{len(items) - 10} more</i>\n"
        msg += "\n"

    send_message(msg)
