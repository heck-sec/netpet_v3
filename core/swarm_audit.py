#!/usr/bin/env python3
"""
Swarm Audit System - Daily vulnerability/port scanning across all nodes
Implements the A→B→C→A pattern where each node scans the next.

Goals:
- Track all open ports across all devices
- Detect new/changed services
- Identify blind spots and vulnerabilities
- Store results in grimoire.db for historical tracking
"""
import os
import sys
import sqlite3
import subprocess
import socket
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger('netpet.swarm.audit')

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')

# Known NetPet fleet - update IPs as devices change
FLEET = {
    'potato': {
        'name': 'Commander',
        'local': '192.168.1.199',
        'tailscale': '100.72.32.3',
        'wg': '10.77.0.1',
        'role': 'commander',
        'expected_ports': [22, 1880, 1883, 5055, 5678, 8888, 9000]
    },
    'scout': {
        'name': 'Spud',
        'local': '192.168.1.201',
        'tailscale': '100.124.57.29',
        'wg': '10.77.0.3',
        'role': 'scout',
        'expected_ports': [22, 1880, 1883, 5353, 9000, 9001]
    },
    'pizero': {
        'name': 'Pi Zero',
        'local': '192.168.1.83',
        'tailscale': '100.117.227.81',
        'wg': '10.77.0.2',
        'role': 'scout',
        'expected_ports': [22, 53, 80, 1883, 9000]
    }
}

# Audit ring: who scans who
AUDIT_RING = [
    ('potato', 'scout'),
    ('scout', 'pizero'),
    ('pizero', 'potato')
]


def get_db():
    return sqlite3.connect(DB_PATH)


def init_audit_tables():
    """Create audit tracking tables"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Port scan results
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS swarm_port_scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scanner_node TEXT NOT NULL,
            target_node TEXT NOT NULL,
            target_ip TEXT NOT NULL,
            scan_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            open_ports TEXT,  -- JSON array
            services TEXT,    -- JSON dict port:service
            os_fingerprint TEXT,
            scan_duration_sec REAL,
            unexpected_ports TEXT,  -- JSON array of ports not in expected list
            missing_ports TEXT,     -- JSON array of expected ports that are closed
            raw_output TEXT
        )
    """)
    
    # Vulnerability findings
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS swarm_vulnerabilities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id INTEGER REFERENCES swarm_port_scans(id),
            node TEXT NOT NULL,
            port INTEGER,
            severity TEXT,  -- critical, high, medium, low, info
            vuln_type TEXT,
            description TEXT,
            first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            resolved BOOLEAN DEFAULT 0,
            resolved_at TIMESTAMP
        )
    """)
    
    # Daily audit summary
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS swarm_audit_summary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_date DATE UNIQUE,
            nodes_scanned INTEGER,
            total_open_ports INTEGER,
            new_ports_found INTEGER,
            closed_ports INTEGER,
            vulnerabilities_found INTEGER,
            blind_spots TEXT,  -- JSON
            summary TEXT
        )
    """)
    
    conn.commit()
    conn.close()
    logger.info("Audit tables initialized")


def scan_ports(target_ip: str, quick: bool = True) -> Dict:
    """Scan ports on a target - uses nmap if available, falls back to socket"""
    result = {
        'open_ports': [],
        'services': {},
        'os_fingerprint': None,
        'duration': 0
    }
    
    start = datetime.now()
    
    # Try nmap first (more accurate)
    if subprocess.run(['which', 'nmap'], capture_output=True).returncode == 0:
        try:
            ports = '-F' if quick else '-p-'
            cmd = ['nmap', '-sT', ports, '--open', '-sV', '--version-light', target_ip]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            
            for line in proc.stdout.split('\n'):
                # Parse: 22/tcp open ssh OpenSSH 8.4
                if '/tcp' in line and 'open' in line:
                    parts = line.split()
                    port = int(parts[0].split('/')[0])
                    service = parts[2] if len(parts) > 2 else 'unknown'
                    version = ' '.join(parts[3:]) if len(parts) > 3 else ''
                    result['open_ports'].append(port)
                    result['services'][port] = {'service': service, 'version': version}
                    
        except Exception as e:
            logger.error(f"nmap scan failed: {e}")
    
    # Fallback to socket scan
    if not result['open_ports']:
        common_ports = [21, 22, 23, 25, 53, 80, 110, 143, 443, 445, 993, 995,
                       1880, 1883, 3306, 3389, 5055, 5353, 5432, 5678, 8080, 8443, 8888, 9000, 9001]
        for port in common_ports:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.settimeout(0.5)
                    if s.connect_ex((target_ip, port)) == 0:
                        result['open_ports'].append(port)
                        result['services'][port] = {'service': 'unknown', 'version': ''}
            except:
                pass
    
    result['duration'] = (datetime.now() - start).total_seconds()
    return result


def audit_target(scanner: str, target: str) -> Dict:
    """Perform full audit of a target node"""
    if target not in FLEET:
        return {'error': f'Unknown target: {target}'}

    node = FLEET[target]

    # Try IPs in order: local, tailscale, wireguard
    for ip_type in ['local', 'tailscale', 'wg']:
        ip = node.get(ip_type)
        if not ip:
            continue

        # Quick connectivity check
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(2)
                if s.connect_ex((ip, 22)) == 0:
                    logger.info(f"Scanning {target} via {ip_type}: {ip}")
                    scan = scan_ports(ip)

                    # Analyze findings
                    expected = set(node.get('expected_ports', []))
                    actual = set(scan['open_ports'])

                    unexpected = list(actual - expected)
                    missing = list(expected - actual)

                    # Store in database
                    conn = get_db()
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO swarm_port_scans
                        (scanner_node, target_node, target_ip, open_ports, services,
                         scan_duration_sec, unexpected_ports, missing_ports)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        scanner, target, ip,
                        json.dumps(scan['open_ports']),
                        json.dumps(scan['services']),
                        scan['duration'],
                        json.dumps(unexpected),
                        json.dumps(missing)
                    ))
                    conn.commit()
                    scan_id = cursor.lastrowid
                    conn.close()

                    return {
                        'scan_id': scan_id,
                        'target': target,
                        'ip': ip,
                        'ip_type': ip_type,
                        'open_ports': scan['open_ports'],
                        'services': scan['services'],
                        'unexpected': unexpected,
                        'missing': missing,
                        'duration': scan['duration']
                    }
        except Exception as e:
            logger.warning(f"Failed via {ip_type}: {e}")
            continue

    return {'error': f'Could not reach {target} on any IP'}


def run_daily_audit() -> Dict:
    """Run the full swarm audit (A→B→C→A)"""
    init_audit_tables()
    hostname = socket.gethostname().lower()

    # Find my audit target
    my_target = None
    for scanner, target in AUDIT_RING:
        if scanner in hostname or hostname in scanner:
            my_target = target
            break

    if not my_target:
        return {'error': f'Node {hostname} not in audit ring'}

    logger.info(f"Running audit: {hostname} → {my_target}")
    result = audit_target(hostname, my_target)

    # Generate summary
    if 'error' not in result:
        summary = f"✅ Audit of {my_target}: {len(result['open_ports'])} ports open"
        if result['unexpected']:
            summary += f"\n⚠️ Unexpected: {result['unexpected']}"
        if result['missing']:
            summary += f"\n❌ Missing expected: {result['missing']}"
    else:
        summary = f"❌ Audit failed: {result['error']}"

    return {**result, 'summary': summary}


def get_latest_audit(node: str) -> Optional[Dict]:
    """Get most recent audit results for a node"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM swarm_port_scans
        WHERE target_node = ?
        ORDER BY scan_timestamp DESC LIMIT 1
    """, (node,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    return {
        'scan_id': row[0],
        'scanner': row[1],
        'target': row[2],
        'ip': row[3],
        'timestamp': row[4],
        'open_ports': json.loads(row[5]) if row[5] else [],
        'services': json.loads(row[6]) if row[6] else {},
        'unexpected': json.loads(row[8]) if row[8] else [],
        'missing': json.loads(row[9]) if row[9] else []
    }


if __name__ == '__main__':
    import argparse
    logging.basicConfig(level=logging.INFO)

    parser = argparse.ArgumentParser(description='Swarm Audit System')
    parser.add_argument('--init', action='store_true', help='Initialize tables')
    parser.add_argument('--audit', action='store_true', help='Run daily audit')
    parser.add_argument('--scan', type=str, help='Scan specific node')
    parser.add_argument('--status', type=str, help='Get latest audit for node')
    args = parser.parse_args()

    if args.init:
        init_audit_tables()
        print("✅ Audit tables initialized")
    elif args.audit:
        result = run_daily_audit()
        print(json.dumps(result, indent=2))
    elif args.scan:
        hostname = socket.gethostname().lower()
        result = audit_target(hostname, args.scan)
        print(json.dumps(result, indent=2))
    elif args.status:
        result = get_latest_audit(args.status)
        print(json.dumps(result, indent=2) if result else "No audit found")
    else:
        parser.print_help()

