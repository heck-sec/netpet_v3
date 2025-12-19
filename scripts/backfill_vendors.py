#!/usr/bin/env python3
"""
Backfill vendor names for all devices in grimoire.db
Uses vendor_resolver for multi-signal vendor identification (DHCP hostname + OUI)

IMPORTANT: This script NEVER writes "Unknown" variants to the database.
If vendor cannot be determined, it leaves the field as-is or NULL.
"""

import sqlite3
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, '/opt/netpet')

# Bad vendor values that should be cleared
BAD_VENDORS = ['Unknown', 'Unknown locally administered', '(Unknown: locally administered)',
               'None', '', 'null', 'unknown']

def backfill_vendors(db_path: str = "/opt/netpet/db/grimoire.db"):
    """Update all devices with proper vendor names using multi-signal resolution"""

    print("🔄 Backfilling vendor information for all devices...")
    print("=" * 60)

    # Try to use vendor_resolver (multi-signal), fall back to OUI only
    try:
        from core.vendor_resolver import resolve_vendor
        use_resolver = True
        print("✅ Using vendor_resolver (DHCP hostname + OUI)")
    except ImportError:
        from core.oui_manager import OUIManager
        oui_mgr = OUIManager()
        use_resolver = False
        print("⚠️ Using OUI-only lookup (vendor_resolver not available)")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Get all devices - only process those with bad or missing vendors
    cursor.execute("""
        SELECT id, mac, vendor FROM devices
        WHERE vendor IS NULL OR vendor IN (?, ?, ?, ?, ?, ?, ?)
    """, BAD_VENDORS)
    devices = cursor.fetchall()

    print(f"📊 Found {len(devices)} devices needing vendor lookup\n")

    updated = 0
    skipped = 0

    for device_id, mac, current_vendor in devices:
        # Look up vendor
        if use_resolver:
            vendor, source = resolve_vendor(mac)
        else:
            vendor = oui_mgr.lookup(mac)
            source = 'oui'

        if vendor:
            # Update with resolved vendor
            cursor.execute(
                "UPDATE devices SET vendor = ? WHERE id = ?",
                (vendor, device_id)
            )
            print(f"✅ {mac}: '{current_vendor}' → '{vendor}' (via {source})")
            updated += 1
        else:
            # No vendor found - leave as NULL, don't write "Unknown"
            if current_vendor in BAD_VENDORS:
                cursor.execute(
                    "UPDATE devices SET vendor = NULL WHERE id = ?",
                    (device_id,)
                )
                print(f"🔧 {mac}: Cleared bad vendor '{current_vendor}' → NULL")
                updated += 1
            else:
                skipped += 1

    conn.commit()
    conn.close()

    print("\n" + "=" * 60)
    print(f"✅ Updated: {updated}")
    print(f"⏭️  Skipped: {skipped} (no vendor found, left as-is)")
    print(f"📊 Total processed: {len(devices)}")
    print("\n🎉 Backfill complete!")

if __name__ == "__main__":
    backfill_vendors()

