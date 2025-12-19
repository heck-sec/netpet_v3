#!/usr/bin/env python3
"""
NetPet Passive Monitor
Continuously collects intelligence from passive sources (no active scanning)

SOURCES:
- Pi-hole DNS queries (what devices are talking to)
- mDNS/Avahi announcements (device self-identification)
- DHCP leases (new devices joining network)
- ARP cache (recent communications)

Uses:
- DeviceResolver for device identity (new/existing detection, MAC linking)
- classification_writer for safe classification writes (respects locks)

Runs in background, feeds grimoire.db
"""

import sys
import time
import sqlite3
from datetime import datetime
from pathlib import Path

# Add paths
sys.path.insert(0, '/opt/netpet')
sys.path.insert(0, str(Path(__file__).parent.parent / 'core'))

from intelligence_engine import IntelligenceEngine
from core.identity.device_resolver import resolve_device
from core.classification_writer import write_classification

DB_PATH = "/opt/netpet/db/grimoire.db"
COLLECTION_INTERVAL = 60  # Collect every 60 seconds

def upsert_device(conn: sqlite3.Connection, device: dict):
    """
    Insert or update device using DeviceResolver and classification_writer.
    """
    mac = device.get('mac')
    ip = device.get('ip')

    if not mac and not ip:
        return

    try:
        if mac:
            # Use DeviceResolver - handles new vs existing, MAC linking, profile assignment
            device_id, is_new = resolve_device(
                mac=mac,
                ip=ip,
                hostname=device.get('hostname'),
                vendor=device.get('vendor'),
                protocol='WiFi'
            )

            if is_new:
                # Initialize related tables for new devices
                cursor = conn.cursor()
                cursor.execute("INSERT OR IGNORE INTO device_details (device_id, hostname, purpose) VALUES (?, ?, ?)",
                              (device_id, device.get('hostname'), device.get('purpose')))
                cursor.execute("INSERT OR IGNORE INTO device_trust (device_id) VALUES (?)", (device_id,))
                cursor.execute("INSERT OR IGNORE INTO device_game_stats (device_id) VALUES (?)", (device_id,))
                conn.commit()
            else:
                # Update hostname/purpose for existing device
                if device.get('hostname') or device.get('purpose'):
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO device_details (device_id, hostname, purpose)
                        VALUES (?, ?, ?)
                        ON CONFLICT(device_id) DO UPDATE SET
                            hostname = COALESCE(excluded.hostname, device_details.hostname),
                            purpose = COALESCE(excluded.purpose, device_details.purpose),
                            updated_at = CURRENT_TIMESTAMP
                    """, (device_id, device.get('hostname'), device.get('purpose')))
                    conn.commit()

            # Write classification via classification_writer (respects locks, blocks 'unknown')
            device_type = device.get('device_type')
            if device_type and device_type.lower() != 'unknown':
                write_classification(
                    device_id=device_id,
                    device_type=device_type,
                    confidence=device.get('confidence', 0.0),
                    source='passive_monitor',
                    ownership=device.get('ownership')
                )

    except Exception as e:
        print(f"⚠️  Failed to upsert device: {e}")
        conn.rollback()

def log_dns_query(conn: sqlite3.Connection, query: dict):
    """Log DNS query for device intelligence"""
    cursor = conn.cursor()
    
    try:
        # Find device by IP
        cursor.execute("""
            SELECT id FROM devices WHERE ip = ?
        """, (query['ip'],))
        
        device = cursor.fetchone()
        
        if device:
            # Log query (create dns_queries table if needed)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS dns_queries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id INTEGER,
                    domain TEXT,
                    query_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (device_id) REFERENCES devices(id)
                )
            """)
            
            cursor.execute("""
                INSERT INTO dns_queries (device_id, domain, query_time)
                VALUES (?, ?, ?)
            """, (device[0], query['domain'], query['timestamp']))
            
            conn.commit()
    
    except Exception as e:
        print(f"⚠️  Failed to log DNS query: {e}")
        conn.rollback()

def main():
    """Main monitoring loop"""
    print("🔮 NetPet Passive Monitor starting...")
    print(f"📊 Collection interval: {COLLECTION_INTERVAL}s")
    print(f"💾 Database: {DB_PATH}\n")

    engine = IntelligenceEngine(DB_PATH)

    # Create dns_queries table on startup
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS dns_queries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id INTEGER,
                domain TEXT,
                query_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (device_id) REFERENCES devices(id)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_dns_device ON dns_queries(device_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_dns_time ON dns_queries(query_time)")
        conn.commit()
        conn.close()
        print("✅ DNS queries table ready\n")
    except Exception as e:
        print(f"⚠️  Failed to create dns_queries table: {e}\n")

    while True:
        try:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Collecting passive intelligence...")

            # Collect from all passive sources
            intel = engine.collect_passive_intel()

            # Process and update database
            conn = sqlite3.connect(DB_PATH)

            stats = {
                'dns': len(intel.get('dns', [])),
                'mdns': len(intel.get('mdns', [])),
                'dhcp': len(intel.get('dhcp', [])),
                'arp': len(intel.get('arp', []))
            }

            # Process devices from DHCP, mDNS, ARP
            devices = engine.process_intelligence({
                'mdns': intel.get('mdns', []),
                'dhcp': intel.get('dhcp', []),
                'arp': intel.get('arp', [])
            })

            for device in devices:
                upsert_device(conn, device)

            # Log DNS queries separately (only if we have DNS data)
            dns_logged = 0
            for query in intel.get('dns', []):
                try:
                    log_dns_query(conn, query)
                    dns_logged += 1
                except Exception as e:
                    print(f"⚠️  Failed to log DNS query: {e}")

            conn.close()

            print(f"✅ Collected: {stats['dns']} DNS, {stats['mdns']} mDNS, "
                  f"{stats['dhcp']} DHCP, {stats['arp']} ARP")
            print(f"📝 Processed {len(devices)} devices, logged {dns_logged} DNS queries\n")

            time.sleep(COLLECTION_INTERVAL)

        except KeyboardInterrupt:
            print("\n👋 Passive monitor stopped")
            break

        except Exception as e:
            print(f"❌ Error in monitoring loop: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(COLLECTION_INTERVAL)

if __name__ == "__main__":
    main()

