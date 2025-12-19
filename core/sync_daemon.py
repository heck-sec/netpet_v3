#!/usr/bin/env python3
"""
NetPet Sync Daemon
Runs as systemd service to keep nodes synchronized

Sync Strategy:
- Potato is MASTER (authoritative)
- Scouts PUSH scan results to Master
- Scouts PULL device registry from Master
- Sync happens every 15 minutes via MQTT
"""
import os
import sys
import json
import sqlite3
import logging
import socket
import paho.mqtt.client as mqtt
from datetime import datetime
from typing import Dict, List

logger = logging.getLogger('netpet.sync')

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')
MQTT_BROKER = os.environ.get('MQTT_BROKER', '100.72.32.3')
MQTT_PORT = 1883

# Tables scouts push TO master
PUSH_TABLES = ['sightings', 'wifi_scans', 'ble_scans', 'beacon_candidates', 'dns_queries']

# Tables scouts pull FROM master
PULL_TABLES = ['devices', 'device_metadata', 'user_profiles', 'presence_devices', 'locations']


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_hostname():
    return socket.gethostname().lower()


def get_recent_changes(table: str, since_hours: int = 1) -> List[Dict]:
    """Get rows changed in last N hours"""
    conn = get_db()
    cursor = conn.cursor()
    
    # Check table exists
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
    if not cursor.fetchone():
        return []
    
    # Try common timestamp columns
    for ts_col in ['timestamp', 'created_at', 'last_seen', 'updated_at']:
        try:
            cursor.execute(f"""
                SELECT * FROM {table} 
                WHERE {ts_col} > datetime('now', '-{since_hours} hours')
                LIMIT 1000
            """)
            rows = cursor.fetchall()
            if rows:
                return [dict(row) for row in rows]
        except:
            continue
    
    # Fallback: get last 100 rows
    try:
        cursor.execute(f"SELECT * FROM {table} ORDER BY rowid DESC LIMIT 100")
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
    except:
        return []


def publish_sync(client: mqtt.Client, table: str, data: List[Dict]):
    """Publish table data to MQTT for master to receive"""
    hostname = get_hostname()
    topic = f"netpet/sync/{hostname}/{table}"
    payload = json.dumps({
        'node': hostname,
        'table': table,
        'timestamp': datetime.now().isoformat(),
        'rows': data
    })
    client.publish(topic, payload, qos=1)
    logger.info(f"Published {len(data)} rows to {topic}")


def on_connect(client, userdata, flags, rc):
    logger.info(f"Connected to MQTT broker: {rc}")
    hostname = get_hostname()
    # Subscribe to sync responses from master
    client.subscribe(f"netpet/sync/master/{hostname}/#")
    client.subscribe("netpet/sync/master/broadcast/#")


def on_message(client, userdata, msg):
    """Handle incoming sync data from master"""
    try:
        data = json.loads(msg.payload)
        table = data.get('table')
        rows = data.get('rows', [])
        
        if not table or not rows:
            return
            
        logger.info(f"Received {len(rows)} rows for {table}")
        
        # Merge into local database
        conn = get_db()
        cursor = conn.cursor()
        
        for row in rows:
            # Use INSERT OR REPLACE for idempotent sync
            cols = ', '.join(row.keys())
            placeholders = ', '.join(['?' for _ in row])
            try:
                cursor.execute(f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({placeholders})", 
                             list(row.values()))
            except Exception as e:
                logger.warning(f"Failed to insert row: {e}")
        
        conn.commit()
        conn.close()
        
    except Exception as e:
        logger.error(f"Sync message error: {e}")


def run_sync_cycle(client: mqtt.Client):
    """Run one sync cycle - push local changes to master"""
    hostname = get_hostname()
    
    if 'potato' in hostname or 'lepotato' in hostname:
        # Master doesn't push, only receives
        logger.info("Master node - skipping push")
        return
    
    for table in PUSH_TABLES:
        data = get_recent_changes(table)
        if data:
            publish_sync(client, table, data)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    client = mqtt.Client(f"netpet-sync-{get_hostname()}")
    client.on_connect = on_connect
    client.on_message = on_message
    
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
    except Exception as e:
        logger.error(f"Cannot connect to MQTT: {e}")
        sys.exit(1)
    
    client.loop_start()
    
    # Run sync every 15 minutes
    import time
    while True:
        run_sync_cycle(client)
        time.sleep(900)  # 15 minutes


if __name__ == '__main__':
    main()

