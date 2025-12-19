#!/usr/bin/env python3
"""
NetPet Spyware/Malware Detection Framework
Scans network for corporate surveillance, hidden processes, suspicious behavior.

TARGETS:
- Corporate MDM (Mobile Device Management) 
- Employee monitoring software
- Hidden tracking/telemetry
- Suspicious network connections
- Known spyware signatures
"""

import sqlite3
import subprocess
import re
import json
import os
from datetime import datetime
from typing import List, Dict, Optional
import requests

DB_PATH = "/opt/netpet/db/grimoire.db"
SIGNATURES_PATH = "/opt/netpet/data/spyware_signatures.json"

# Known corporate surveillance domains/IPs
SURVEILLANCE_DOMAINS = [
    # MDM Providers
    "jamf.com", "kandji.io", "mosyle.com", "airwatch.com",
    "maas360.com", "mobileiron.com", "meraki.cisco.com",
    # Employee Monitoring
    "hubstaff.com", "time-doctor.com", "teramind.co",
    "activtrak.com", "veriato.com", "interguard.com",
    "workpuls.com", "desktime.com", "controlio.net",
    # Screen Recording / Keyloggers
    "screenrecord.io", "kickidler.com", "spytech-web.com",
    # Location Tracking
    "geofencing.com", "radar.io", "foursquare.com/enterprise",
    # Microsoft Intune / Google Workspace MDM
    "manage.microsoft.com", "devicemanagement.microsoft.com",
    "admin.google.com",
    # Apple MDM
    "mdmenrollment.apple.com", "identity.apple.com",
]

# Suspicious process names (Mac/Linux)
SUSPICIOUS_PROCESSES = [
    # MDM Agents
    "jamf", "kandji", "mosyle", "airwatchd", "awcmd",
    "intuneagent", "microsoft_intune", "meraki_agent",
    # Screen Monitoring
    "hubstaff", "timedoctor", "activtrak", "teramind",
    "veriato", "interguard", "controlio", "workpuls",
    # Keyloggers
    "keylogger", "kextd", "inputmon",
    # Hidden recorders  
    "screenrecord", "avrecord", "audiocap",
    # Remote access
    "teamviewer", "anydesk", "logmein", "bomgar",
]

# Known spyware app bundle IDs (macOS)
SPYWARE_BUNDLE_IDS = [
    "com.jamf.*", "com.kandji.*", "com.mosyle.*",
    "com.airwatch.*", "com.vmware.airwatch.*",
    "com.microsoft.intune.*", "com.hubstaff.*",
    "com.teramind.*", "com.activtrak.*",
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def check_dns_queries() -> List[Dict]:
    """Check recent DNS queries for surveillance domains."""
    alerts = []
    conn = get_db()
    
    # Check if we have DNS logging table
    try:
        cursor = conn.execute("""
            SELECT query_domain, client_ip, timestamp 
            FROM dns_queries 
            WHERE timestamp > datetime('now', '-24 hours')
        """)
        
        for row in cursor:
            domain = row['query_domain'].lower()
            for spy_domain in SURVEILLANCE_DOMAINS:
                if spy_domain in domain:
                    alerts.append({
                        'type': 'dns_surveillance',
                        'severity': 'high',
                        'domain': domain,
                        'client_ip': row['client_ip'],
                        'timestamp': row['timestamp'],
                        'message': f"🕵️ Surveillance domain detected: {domain}"
                    })
    except sqlite3.OperationalError:
        # DNS logging not set up yet
        pass
    
    conn.close()
    return alerts


def check_network_connections() -> List[Dict]:
    """Check active network connections for suspicious destinations."""
    alerts = []
    
    try:
        # Get active connections
        result = subprocess.run(
            ['ss', '-tunp'],
            capture_output=True, text=True, timeout=10
        )
        
        for line in result.stdout.split('\n'):
            for spy_domain in SURVEILLANCE_DOMAINS:
                if spy_domain in line.lower():
                    alerts.append({
                        'type': 'active_connection',
                        'severity': 'critical',
                        'connection': line.strip(),
                        'message': f"🚨 Active connection to surveillance: {spy_domain}"
                    })
    except Exception as e:
        pass  # ss might not be available
    
    return alerts


def check_device_connections(device_ip: str) -> List[Dict]:
    """Scan a device for surveillance connections (requires nmap)."""
    alerts = []

    try:
        # Quick port scan for MDM/monitoring ports
        mdm_ports = "80,443,5223,5228,8443,2195,2196"  # APNs, MDM common ports
        result = subprocess.run(
            ['nmap', '-p', mdm_ports, '--open', device_ip],
            capture_output=True, text=True, timeout=30
        )

        # Check for MDM-related services
        if 'apple' in result.stdout.lower() or '5223' in result.stdout:
            alerts.append({
                'type': 'mdm_port',
                'severity': 'medium',
                'device_ip': device_ip,
                'message': f"📱 Possible MDM connection on {device_ip}"
            })
    except Exception:
        pass

    return alerts


def scan_personal_devices() -> List[Dict]:
    """Scan all personal devices for spyware indicators."""
    alerts = []
    conn = get_db()

    # Get personal devices
    cursor = conn.execute("""
        SELECT d.id, d.mac, d.ip, dd.custom_name, dc.device_type
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_trust dt ON d.id = dt.device_id
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        WHERE dt.trust_level = 'personal'
        AND d.ip IS NOT NULL
    """)

    for device in cursor:
        device_alerts = check_device_connections(device['ip'])
        for alert in device_alerts:
            alert['device_name'] = device['custom_name'] or device['mac']
            alert['device_id'] = device['id']
        alerts.extend(device_alerts)

    conn.close()
    return alerts


def run_full_scan() -> Dict:
    """Run complete spyware scan."""
    results = {
        'timestamp': datetime.now().isoformat(),
        'alerts': [],
        'scanned': {
            'dns_queries': False,
            'network_connections': False,
            'personal_devices': False
        }
    }

    # Check DNS
    dns_alerts = check_dns_queries()
    results['alerts'].extend(dns_alerts)
    results['scanned']['dns_queries'] = True

    # Check active connections
    conn_alerts = check_network_connections()
    results['alerts'].extend(conn_alerts)
    results['scanned']['network_connections'] = True

    # Scan personal devices
    device_alerts = scan_personal_devices()
    results['alerts'].extend(device_alerts)
    results['scanned']['personal_devices'] = True

    # Summary
    results['summary'] = {
        'total_alerts': len(results['alerts']),
        'critical': len([a for a in results['alerts'] if a.get('severity') == 'critical']),
        'high': len([a for a in results['alerts'] if a.get('severity') == 'high']),
        'medium': len([a for a in results['alerts'] if a.get('severity') == 'medium']),
    }

    return results


def log_scan_results(results: Dict):
    """Log scan results to database."""
    conn = get_db()

    # Ensure table exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS spyware_scans (
            id INTEGER PRIMARY KEY,
            timestamp TEXT,
            total_alerts INTEGER,
            critical_count INTEGER,
            high_count INTEGER,
            results_json TEXT
        )
    """)

    conn.execute("""
        INSERT INTO spyware_scans (timestamp, total_alerts, critical_count, high_count, results_json)
        VALUES (?, ?, ?, ?, ?)
    """, (
        results['timestamp'],
        results['summary']['total_alerts'],
        results['summary']['critical'],
        results['summary']['high'],
        json.dumps(results)
    ))

    conn.commit()
    conn.close()


# Telegram notification
def send_alert(message: str):
    """Send alert to Telegram."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")

    if token and chat_id:
        try:
            requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": message, "parse_mode": "HTML"},
                timeout=10
            )
        except Exception:
            pass


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--scan":
        print("🕵️ Running spyware scan...")
        results = run_full_scan()
        log_scan_results(results)

        if results['summary']['total_alerts'] > 0:
            msg = f"🚨 <b>Spyware Scan Alert</b>\n\n"
            msg += f"Found {results['summary']['total_alerts']} issues:\n"
            msg += f"  🔴 Critical: {results['summary']['critical']}\n"
            msg += f"  🟠 High: {results['summary']['high']}\n"
            msg += f"  🟡 Medium: {results['summary']['medium']}\n\n"

            for alert in results['alerts'][:5]:  # Top 5
                msg += f"• {alert['message']}\n"

            send_alert(msg)
            print(msg)
        else:
            print("✅ No spyware indicators detected")
    else:
        print("Usage: spyware_detector.py --scan")

