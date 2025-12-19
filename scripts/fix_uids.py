#!/usr/bin/env python3
"""
Fix UIDs for all devices in the database
UID = last 4 characters of MAC address (uppercase hex)
"""

import sqlite3

DB_PATH = "/opt/netpet/db/grimoire.db"

def fix_uids():
    """Update all devices with proper UIDs"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get all devices
    cursor.execute("SELECT mac FROM devices")
    devices = cursor.fetchall()
    
    updated = 0
    for (mac,) in devices:
        if mac and len(mac) >= 4:
            # UID = last 4 chars of MAC (without colons)
            uid = mac.replace(':', '').replace('-', '')[-4:].upper()
            cursor.execute("UPDATE devices SET uid = ? WHERE mac = ?", (uid, mac))
            updated += 1
    
    conn.commit()
    conn.close()
    
    print(f"✅ Updated {updated} device UIDs")

if __name__ == "__main__":
    fix_uids()

