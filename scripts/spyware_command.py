#!/usr/bin/env python3
"""
NetPet /spyware Command
Scan for corporate surveillance and malware on your network.
"""

from typing import List, Callable
import sqlite3


def handle_spyware_command(args: List[str], send_msg: Callable, get_db: Callable):
    """
    /spyware - Scan for corporate surveillance software
    
    Usage:
        /spyware              → Show help
        /spyware scan         → Run full scan
        /spyware quick        → Quick network check
        /spyware history      → Show past scans
        /spyware domains      → List known surveillance domains
        /spyware add <domain> → Add custom domain to watch
    """
    
    if not args:
        send_msg(
            "🕵️ <b>Spyware Detection</b>\n\n"
            "<code>/spyware scan</code> - Full scan (personal devices)\n"
            "<code>/spyware quick</code> - Quick network check\n"
            "<code>/spyware history</code> - Past scan results\n"
            "<code>/spyware domains</code> - Watched domains\n"
            "<code>/spyware add &lt;domain&gt;</code> - Add domain\n\n"
            "<i>Detects: MDM, employee monitoring, keyloggers, screen recording</i>"
        )
        return
    
    subcommand = args[0].lower()
    
    if subcommand == 'scan':
        handle_full_scan(send_msg, get_db)
    elif subcommand == 'quick':
        handle_quick_scan(send_msg, get_db)
    elif subcommand == 'history':
        handle_history(send_msg, get_db)
    elif subcommand == 'domains':
        handle_domains(send_msg, get_db)
    elif subcommand == 'add' and len(args) > 1:
        handle_add_domain(args[1], send_msg, get_db)
    else:
        send_msg("❌ Unknown subcommand. Use /spyware for help.")


def handle_full_scan(send_msg: Callable, get_db: Callable):
    """Run full spyware scan."""
    send_msg("🔍 Running full spyware scan...\n<i>This may take a minute</i>")
    
    try:
        from scripts.spyware_detector import run_full_scan, log_scan_results
        
        results = run_full_scan()
        log_scan_results(results)
        
        if results['summary']['total_alerts'] == 0:
            send_msg(
                "✅ <b>All Clear!</b>\n\n"
                "No spyware indicators detected.\n\n"
                f"Scanned:\n"
                f"  • DNS queries: ✅\n"
                f"  • Network connections: ✅\n"
                f"  • Personal devices: ✅"
            )
            return
        
        # Build alert message
        msg = f"🚨 <b>Spyware Scan Results</b>\n\n"
        msg += f"Found <b>{results['summary']['total_alerts']}</b> issues:\n"
        
        if results['summary']['critical'] > 0:
            msg += f"  🔴 Critical: {results['summary']['critical']}\n"
        if results['summary']['high'] > 0:
            msg += f"  🟠 High: {results['summary']['high']}\n"
        if results['summary']['medium'] > 0:
            msg += f"  🟡 Medium: {results['summary']['medium']}\n"
        
        msg += "\n<b>Alerts:</b>\n"
        for alert in results['alerts'][:10]:
            severity_emoji = {'critical': '🔴', 'high': '🟠', 'medium': '🟡'}.get(alert.get('severity'), '⚪')
            msg += f"{severity_emoji} {alert['message']}\n"
        
        if len(results['alerts']) > 10:
            msg += f"\n<i>...and {len(results['alerts']) - 10} more</i>"
        
        send_msg(msg)
        
    except ImportError as e:
        send_msg(f"❌ Spyware detector not available: {e}")
    except Exception as e:
        send_msg(f"❌ Scan error: {e}")


def handle_quick_scan(send_msg: Callable, get_db: Callable):
    """Quick network connection check."""
    try:
        from scripts.spyware_detector import check_network_connections, SURVEILLANCE_DOMAINS
        
        alerts = check_network_connections()
        
        if not alerts:
            send_msg(
                "✅ <b>Quick Scan Clear</b>\n\n"
                f"No active connections to {len(SURVEILLANCE_DOMAINS)} known surveillance domains."
            )
        else:
            msg = f"🚨 <b>Found {len(alerts)} suspicious connections!</b>\n\n"
            for alert in alerts[:5]:
                msg += f"• {alert['message']}\n"
            send_msg(msg)
            
    except Exception as e:
        send_msg(f"❌ Quick scan error: {e}")


def handle_history(send_msg: Callable, get_db: Callable):
    """Show scan history."""
    conn = get_db()
    
    try:
        cursor = conn.execute("""
            SELECT timestamp, total_alerts, critical_count, high_count
            FROM spyware_scans
            ORDER BY timestamp DESC
            LIMIT 10
        """)
        
        rows = cursor.fetchall()
        
        if not rows:
            send_msg("📊 No scan history yet.\n\nRun <code>/spyware scan</code> to start.")
            return
        
        msg = "📊 <b>Spyware Scan History</b>\n\n"
        for row in rows:
            status = "✅" if row['total_alerts'] == 0 else "🚨"
            msg += f"{status} {row['timestamp'][:16]}\n"
            msg += f"   Alerts: {row['total_alerts']} (🔴{row['critical_count']} 🟠{row['high_count']})\n"
        
        send_msg(msg)
        
    except sqlite3.OperationalError:
        send_msg("📊 No scan history yet.\n\nRun <code>/spyware scan</code> to start.")
    finally:
        conn.close()


def handle_domains(send_msg: Callable, get_db: Callable):
    """Show watched surveillance domains."""
    from scripts.spyware_detector import SURVEILLANCE_DOMAINS
    
    msg = "🕵️ <b>Watched Surveillance Domains</b>\n\n"
    
    # Group by category
    categories = {
        'MDM': ['jamf', 'kandji', 'mosyle', 'airwatch', 'intune', 'meraki'],
        'Monitoring': ['hubstaff', 'teramind', 'activtrak', 'veriato', 'time-doctor'],
        'Corporate': ['microsoft.com', 'google.com', 'apple.com']
    }
    
    msg += f"<b>{len(SURVEILLANCE_DOMAINS)} domains tracked</b>\n\n"
    msg += "<i>Examples:</i>\n"
    for domain in SURVEILLANCE_DOMAINS[:15]:
        msg += f"  • {domain}\n"
    
    if len(SURVEILLANCE_DOMAINS) > 15:
        msg += f"  <i>...and {len(SURVEILLANCE_DOMAINS) - 15} more</i>"
    
    send_msg(msg)


def handle_add_domain(domain: str, send_msg: Callable, get_db: Callable):
    """Add custom surveillance domain."""
    # For now just acknowledge - would need to persist to file/db
    send_msg(
        f"📝 Domain noted: <code>{domain}</code>\n\n"
        f"<i>Custom domains not yet persisted. Add to spyware_detector.py SURVEILLANCE_DOMAINS list.</i>"
    )

