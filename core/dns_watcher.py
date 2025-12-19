#!/usr/bin/env python3
"""
DNS Query Watcher
Monitors Pi-hole's FTL database for suspicious DNS queries
Feeds to spyware_detector for pattern analysis
"""
import os
import sys
import sqlite3
import json
import logging
import time
from datetime import datetime

# Add core to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from spyware_detector import analyze_dns_query, init_spyware_tables
except ImportError:
    # Fallback for standalone testing
    def analyze_dns_query(domain, mac, ip):
        return {'domain': domain, 'suspicious': False}
    def init_spyware_tables():
        pass

logger = logging.getLogger('netpet.dns_watcher')

# Pi-hole FTL database paths (check both container and host mounts)
PIHOLE_DB_PATHS = [
    '/home/phenomenaut/pihole/etc-pihole/pihole-FTL.db',
    '/opt/netpet/pihole/etc-pihole/pihole-FTL.db',
    '/etc/pihole/pihole-FTL.db'
]

NETPET_DB = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')

# Last processed query ID
LAST_QUERY_FILE = '/tmp/netpet_last_dns_query_id'


def find_pihole_db():
    """Find the Pi-hole FTL database"""
    for path in PIHOLE_DB_PATHS:
        if os.path.exists(path):
            return path
    return None


def get_last_query_id():
    """Get last processed query ID"""
    try:
        with open(LAST_QUERY_FILE, 'r') as f:
            return int(f.read().strip())
    except:
        return 0


def save_last_query_id(qid):
    """Save last processed query ID"""
    with open(LAST_QUERY_FILE, 'w') as f:
        f.write(str(qid))


def get_new_queries(db_path: str, since_id: int, limit: int = 1000):
    """Get new queries from Pi-hole FTL database"""
    conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # FTL schema: queries(id, timestamp, type, status, domain, client, forward, ...)
    cursor.execute("""
        SELECT id, timestamp, domain, client, type, status
        FROM queries
        WHERE id > ?
        ORDER BY id ASC
        LIMIT ?
    """, (since_id, limit))
    
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]


def process_queries():
    """Process new DNS queries"""
    db_path = find_pihole_db()
    if not db_path:
        logger.error("Pi-hole FTL database not found")
        return {'error': 'No Pi-hole database', 'processed': 0}
    
    last_id = get_last_query_id()
    queries = get_new_queries(db_path, last_id)
    
    if not queries:
        return {'processed': 0, 'suspicious': 0}
    
    suspicious_count = 0
    max_id = last_id
    
    for q in queries:
        domain = q.get('domain', '')
        client = q.get('client', '')
        
        # Analyze for suspicious patterns
        result = analyze_dns_query(domain, '', client)
        
        if result.get('suspicious'):
            suspicious_count += 1
            logger.warning(f"Suspicious DNS: {domain} from {client} - {result.get('flags')}")
        
        max_id = max(max_id, q.get('id', 0))
    
    save_last_query_id(max_id)
    
    return {
        'processed': len(queries),
        'suspicious': suspicious_count,
        'last_id': max_id
    }


def run_daemon():
    """Run as continuous watcher"""
    logger.info("DNS Watcher starting...")
    init_spyware_tables()
    
    while True:
        try:
            result = process_queries()
            if result.get('processed', 0) > 0:
                logger.info(f"Processed {result['processed']} queries, {result['suspicious']} suspicious")
        except Exception as e:
            logger.error(f"Error processing queries: {e}")
        
        time.sleep(60)  # Check every minute


if __name__ == '__main__':
    import argparse
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    
    parser = argparse.ArgumentParser(description='DNS Query Watcher')
    parser.add_argument('--daemon', action='store_true', help='Run as daemon')
    parser.add_argument('--once', action='store_true', help='Process once and exit')
    parser.add_argument('--test', action='store_true', help='Test Pi-hole connection')
    args = parser.parse_args()
    
    if args.daemon:
        run_daemon()
    elif args.once:
        result = process_queries()
        print(json.dumps(result, indent=2))
    elif args.test:
        db = find_pihole_db()
        print(f"Pi-hole DB: {db}")
        if db:
            queries = get_new_queries(db, 0, 5)
            print(f"Sample queries: {json.dumps(queries, indent=2)}")
    else:
        parser.print_help()

