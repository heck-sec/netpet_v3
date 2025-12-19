#!/usr/bin/env python3
"""
Sync device_identifiers with devices table after scans

This ensures device_identifiers.last_seen stays in sync with devices.last_seen
Run this after every scan until we fully integrate device_linker into scan pipeline
"""

import sqlite3
import sys
from pathlib import Path

DB_PATH = Path("/opt/netpet/db/grimoire.db")


def sync_identifiers():
    """Sync device_identifiers.last_seen with devices.last_seen"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    try:
        # Update all device_identifiers to match their device's last_seen
        cursor = conn.execute("""
            UPDATE device_identifiers
            SET last_seen = (
                SELECT last_seen FROM devices WHERE id = device_identifiers.device_id
            ),
            seen_count = seen_count + 1
            WHERE device_id IN (
                SELECT id FROM devices 
                WHERE datetime(last_seen) > datetime('now', '-5 minutes')
            )
        """)
        
        updated = cursor.rowcount
        conn.commit()
        
        print(f"✅ Synced {updated} device identifiers")
        return True
        
    except Exception as e:
        print(f"❌ Error syncing identifiers: {e}", file=sys.stderr)
        return False
        
    finally:
        conn.close()


if __name__ == "__main__":
    success = sync_identifiers()
    sys.exit(0 if success else 1)

