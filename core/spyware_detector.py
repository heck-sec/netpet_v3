#!/usr/bin/env python3
"""
NetPet Spyware Detection System
Based on SWARM_ADVANCED_SPYWARE_DETECTION.md

Detects threats through:
- Time-based correlation (beacon patterns)
- DNS intelligence (exfiltration via DNS)
- Network flow fingerprinting
- Behavioral anomaly detection
"""
import os
import sqlite3
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from collections import defaultdict
import math

logger = logging.getLogger('netpet.spyware')

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')

# Suspicious patterns
SUSPICIOUS_DNS_PATTERNS = [
    r'^[a-z0-9]{32,}\..*$',  # Very long random subdomains (likely encoded data)
    r'.*\.(ru|cn|kp|ir)\.$',  # High-risk TLDs
    r'.*update.*\.(xyz|top|club|gq)$',  # Fake update domains
]

# Whitelist - known safe patterns (reverse DNS, Apple, Google, Amazon infra)
WHITELIST_PATTERNS = [
    r'.*\.in-addr\.arpa$',  # Reverse DNS
    r'.*\.ip6\.arpa$',  # IPv6 reverse DNS
    r'.*\._dns-sd\._udp\..*',  # DNS service discovery
    r'.*\.apple\.com$',
    r'.*\.apple-dns\.net$',
    r'.*\.icloud\.com$',
    r'.*\.googleapis\.com$',
    r'.*\.googlevideo\.com$',
    r'.*\.gstatic\.com$',
    r'.*\.amazon\.com$',
    r'.*\.amazonaws\.com$',
    r'.*\.cloudfront\.net$',
    r'.*\.azure\.com$',
    r'.*\.microsoft\.com$',
    r'.*\.playstation\.net$',
    r'.*\.akadns\.net$',
    r'.*\.fastly\.net$',
    r'.*\.adobess\.com$',
    r'.*\.intercom\.io$',
]

# Known C2 patterns
BEACON_INTERVALS = [60, 300, 600, 900, 1800, 3600]  # Common malware intervals


def get_db():
    return sqlite3.connect(DB_PATH)


def init_spyware_tables():
    """Create spyware detection tables"""
    conn = get_db()
    cursor = conn.cursor()
    
    # DNS query log for pattern analysis
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS dns_queries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            source_ip TEXT,
            source_mac TEXT,
            query_domain TEXT,
            query_type TEXT,
            response_ip TEXT,
            entropy_score REAL,
            is_suspicious BOOLEAN DEFAULT 0,
            flags TEXT
        )
    """)
    
    # Network flow baselines
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS flow_baselines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_mac TEXT UNIQUE,
            device_name TEXT,
            avg_packet_size REAL,
            avg_packets_per_hour REAL,
            common_ports TEXT,  -- JSON
            common_destinations TEXT,  -- JSON
            typical_hours TEXT,  -- JSON array of active hours
            baseline_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            samples INTEGER DEFAULT 0
        )
    """)
    
    # Detected anomalies
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS spyware_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            device_mac TEXT,
            device_ip TEXT,
            alert_type TEXT,  -- beacon, dns_exfil, behavior_change, etc.
            severity TEXT,  -- critical, high, medium, low
            description TEXT,
            evidence TEXT,  -- JSON
            acknowledged BOOLEAN DEFAULT 0,
            resolved BOOLEAN DEFAULT 0
        )
    """)
    
    # Beacon tracking
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS beacon_candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_mac TEXT,
            destination TEXT,
            port INTEGER,
            first_seen TIMESTAMP,
            last_seen TIMESTAMP,
            connection_times TEXT,  -- JSON array of timestamps
            avg_interval REAL,
            interval_variance REAL,
            is_beacon BOOLEAN DEFAULT 0,
            samples INTEGER DEFAULT 0
        )
    """)
    
    conn.commit()
    conn.close()
    logger.info("Spyware detection tables initialized")


def calculate_entropy(s: str) -> float:
    """Calculate Shannon entropy of a string (high = random/encrypted)"""
    if not s:
        return 0.0
    freq = defaultdict(int)
    for c in s.lower():
        freq[c] += 1
    entropy = 0.0
    for count in freq.values():
        p = count / len(s)
        entropy -= p * math.log2(p)
    return entropy


def analyze_dns_query(domain: str, source_mac: str, source_ip: str) -> Dict:
    """Analyze a DNS query for suspicious patterns"""
    result = {
        'domain': domain,
        'entropy': calculate_entropy(domain.split('.')[0]),
        'suspicious': False,
        'flags': []
    }

    # Check whitelist first - skip known safe domains
    for pattern in WHITELIST_PATTERNS:
        if re.match(pattern, domain, re.IGNORECASE):
            return result  # Known safe, skip analysis

    # Check entropy (random subdomains often > 4.0 for real exfil)
    if result['entropy'] > 4.0:
        result['suspicious'] = True
        result['flags'].append('high_entropy')

    # Check against suspicious patterns
    for pattern in SUSPICIOUS_DNS_PATTERNS:
        if re.match(pattern, domain, re.IGNORECASE):
            result['suspicious'] = True
            result['flags'].append(f'pattern:{pattern[:20]}')

    # Check subdomain count (deep nesting > 6 = suspicious)
    parts = domain.split('.')
    if len(parts) > 6:
        result['suspicious'] = True
        result['flags'].append('deep_subdomain')
    
    # Store in database
    if result['suspicious']:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO dns_queries 
            (source_ip, source_mac, query_domain, entropy_score, is_suspicious, flags)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (source_ip, source_mac, domain, result['entropy'], 1, json.dumps(result['flags'])))
        conn.commit()
        conn.close()
    
    return result


def track_beacon(device_mac: str, destination: str, port: int, timestamp: datetime = None):
    """Track potential beacon behavior"""
    if timestamp is None:
        timestamp = datetime.now()

    conn = get_db()
    cursor = conn.cursor()

    # Check if we're already tracking this connection
    cursor.execute("""
        SELECT id, connection_times, samples FROM beacon_candidates
        WHERE device_mac = ? AND destination = ? AND port = ?
    """, (device_mac, destination, port))
    row = cursor.fetchone()

    if row:
        # Update existing
        times = json.loads(row[1]) if row[1] else []
        times.append(timestamp.isoformat())
        times = times[-100:]  # Keep last 100 samples

        # Calculate interval stats
        if len(times) >= 3:
            intervals = []
            for i in range(1, len(times)):
                t1 = datetime.fromisoformat(times[i-1])
                t2 = datetime.fromisoformat(times[i])
                intervals.append((t2 - t1).total_seconds())

            avg_interval = sum(intervals) / len(intervals)
            variance = sum((x - avg_interval) ** 2 for x in intervals) / len(intervals)

            # Low variance + regular interval = likely beacon
            is_beacon = variance < (avg_interval * 0.1) ** 2 and avg_interval in range(30, 7200)

            cursor.execute("""
                UPDATE beacon_candidates
                SET connection_times = ?, last_seen = ?, avg_interval = ?,
                    interval_variance = ?, is_beacon = ?, samples = ?
                WHERE id = ?
            """, (json.dumps(times), timestamp, avg_interval, variance, is_beacon, len(times), row[0]))

            if is_beacon and len(times) >= 10:
                # Create alert
                cursor.execute("""
                    INSERT INTO spyware_alerts
                    (device_mac, alert_type, severity, description, evidence)
                    VALUES (?, 'beacon', 'high', ?, ?)
                """, (
                    device_mac,
                    f'Potential beacon to {destination}:{port} every {int(avg_interval)}s',
                    json.dumps({'destination': destination, 'port': port, 'interval': avg_interval})
                ))
    else:
        # New tracking
        cursor.execute("""
            INSERT INTO beacon_candidates
            (device_mac, destination, port, first_seen, last_seen, connection_times, samples)
            VALUES (?, ?, ?, ?, ?, ?, 1)
        """, (device_mac, destination, port, timestamp, timestamp, json.dumps([timestamp.isoformat()])))

    conn.commit()
    conn.close()


def get_suspicious_devices() -> List[Dict]:
    """Get devices with active spyware alerts"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT device_mac, COUNT(*) as alert_count,
               GROUP_CONCAT(DISTINCT alert_type) as alert_types,
               MAX(timestamp) as last_alert
        FROM spyware_alerts
        WHERE resolved = 0
        GROUP BY device_mac
        ORDER BY alert_count DESC
    """)
    rows = cursor.fetchall()
    conn.close()

    return [
        {'mac': r[0], 'alerts': r[1], 'types': r[2], 'last': r[3]}
        for r in rows
    ]


def get_beacons() -> List[Dict]:
    """Get confirmed beacon candidates"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT device_mac, destination, port, avg_interval, samples, last_seen
        FROM beacon_candidates
        WHERE is_beacon = 1
        ORDER BY last_seen DESC
    """)
    rows = cursor.fetchall()
    conn.close()

    return [
        {'mac': r[0], 'dest': r[1], 'port': r[2], 'interval': r[3], 'samples': r[4], 'last': r[5]}
        for r in rows
    ]


if __name__ == '__main__':
    import argparse
    logging.basicConfig(level=logging.INFO)

    parser = argparse.ArgumentParser(description='Spyware Detection System')
    parser.add_argument('--init', action='store_true', help='Initialize tables')
    parser.add_argument('--dns', type=str, help='Analyze DNS query')
    parser.add_argument('--beacons', action='store_true', help='Show beacon candidates')
    parser.add_argument('--alerts', action='store_true', help='Show active alerts')
    args = parser.parse_args()

    if args.init:
        init_spyware_tables()
        print("✅ Spyware detection tables initialized")
    elif args.dns:
        result = analyze_dns_query(args.dns, 'test', '127.0.0.1')
        print(json.dumps(result, indent=2))
    elif args.beacons:
        beacons = get_beacons()
        print(json.dumps(beacons, indent=2))
    elif args.alerts:
        devices = get_suspicious_devices()
        print(json.dumps(devices, indent=2))
    else:
        parser.print_help()

