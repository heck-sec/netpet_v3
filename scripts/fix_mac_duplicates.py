#!/usr/bin/env python3
"""
Fix MAC Address Case Sensitivity Duplicates

This script:
1. Finds duplicate MACs (different cases)
2. Merges them keeping the best data
3. Normalizes all MACs to uppercase
4. Updates all related tables
"""

import sqlite3
import sys
from datetime import datetime

DB_PATH = "/opt/netpet/db/grimoire.db"

def get_duplicates(conn):
    """Find MACs that have duplicates with different cases"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT UPPER(mac) as mac_upper, COUNT(*) as count, GROUP_CONCAT(mac) as variants
        FROM devices
        GROUP BY UPPER(mac)
        HAVING COUNT(*) > 1
        ORDER BY count DESC
    """)
    return cursor.fetchall()

def merge_duplicate_devices(conn, mac_upper):
    """Merge all variants of a MAC address into one device"""
    cursor = conn.cursor()

    # Get all variants
    cursor.execute("SELECT * FROM devices WHERE UPPER(mac) = ?", (mac_upper,))
    variants = [dict(zip([col[0] for col in cursor.description], row)) for row in cursor.fetchall()]

    if len(variants) <= 1:
        return None

    print(f"\n  Merging {len(variants)} variants of {mac_upper}:")
    for v in variants:
        print(f"    - {v['mac']} (classification={v['classification']}, last_seen={v['last_seen']})")

    # Keep the device with most recent last_seen
    variants.sort(key=lambda x: x['last_seen'] or '', reverse=True)
    primary = variants[0]
    others = variants[1:]

    # Merge data: prefer non-null, non-'unknown' values from most recent
    merged = primary.copy()

    # Merge scan_count
    merged['scan_count'] = sum(v.get('scan_count', 0) or 0 for v in variants)

    # Prefer non-'unknown' classification
    for v in variants:
        if v.get('classification') and v['classification'] != 'unknown':
            merged['classification'] = v['classification']
            break

    # Prefer non-'unknown' device_type
    for v in variants:
        if v.get('device_type') and v['device_type'] != 'unknown':
            merged['device_type'] = v['device_type']
            break

    # Keep earliest first_seen
    first_seens = [v['first_seen'] for v in variants if v.get('first_seen')]
    if first_seens:
        merged['first_seen'] = min(first_seens)

    # Keep highest confidence
    confidences = [v.get('classification_confidence', 0) or 0 for v in variants]
    if confidences:
        merged['classification_confidence'] = max(confidences)

    # CRITICAL FIX: Delete duplicates FIRST, then update primary with normalized MAC
    # This avoids UNIQUE constraint violation

    # Step 1: Update references in other tables to point to primary device
    for other in others:
        # Update device_identifiers
        cursor.execute("""
            UPDATE device_identifiers
            SET device_id = ?
            WHERE device_id = ?
        """, (primary['id'], other['id']))

        # Update sightings
        cursor.execute("""
            UPDATE sightings
            SET device_id = ?, mac = ?
            WHERE device_id = ?
        """, (primary['id'], mac_upper, other['id']))

        # Update investigations
        cursor.execute("""
            UPDATE investigations
            SET device_id = ?, mac = ?
            WHERE device_id = ?
        """, (primary['id'], mac_upper, other['id']))

        # Update captures
        cursor.execute("""
            UPDATE captures
            SET device_id = ?, mac = ?
            WHERE device_id = ?
        """, (primary['id'], mac_upper, other['id']))

    # Step 2: Delete the duplicate devices (now safe since references are updated)
    for other in others:
        cursor.execute("DELETE FROM devices WHERE id = ?", (other['id'],))

    # Step 3: Now update primary device with merged data and normalized MAC
    cursor.execute("""
        UPDATE devices
        SET mac = ?, ip = ?, hostname = ?, vendor = ?, signal_strength = ?,
            protocol = ?, first_seen = ?, last_seen = ?, trust_level = ?,
            hp = ?, tags = ?, notes = ?, scan_count = ?, classification = ?,
            label = ?, note = ?, confidence = ?, oui = ?, location = ?,
            name = ?, owner = ?, uid = ?, device_type = ?, ownership = ?,
            purpose = ?, classification_confidence = ?, last_classified_at = ?,
            device_name = ?, name_source = ?, is_presence_indicator = ?
        WHERE id = ?
    """, (
        mac_upper,  # Normalized MAC
        merged.get('ip'), merged.get('hostname'), merged.get('vendor'),
        merged.get('signal_strength'), merged.get('protocol'), merged.get('first_seen'),
        merged.get('last_seen'), merged.get('trust_level'), merged.get('hp'),
        merged.get('tags'), merged.get('notes'), merged.get('scan_count'),
        merged.get('classification'), merged.get('label'), merged.get('note'),
        merged.get('confidence'), merged.get('oui'), merged.get('location'),
        merged.get('name'), merged.get('owner'), merged.get('uid'),
        merged.get('device_type'), merged.get('ownership'), merged.get('purpose'),
        merged.get('classification_confidence'), merged.get('last_classified_at'),
        merged.get('device_name'), merged.get('name_source'), merged.get('is_presence_indicator'),
        primary['id']
    ))

    print(f"  ✅ Merged into device ID {primary['id']} with MAC {mac_upper}")
    return primary['id']

def normalize_all_macs(conn):
    """Normalize all MAC addresses to uppercase"""
    cursor = conn.cursor()
    
    # Devices table
    cursor.execute("UPDATE devices SET mac = UPPER(mac)")
    devices_updated = cursor.rowcount
    
    # Sightings table
    cursor.execute("UPDATE sightings SET mac = UPPER(mac)")
    sightings_updated = cursor.rowcount
    
    # Device identifiers table
    cursor.execute("""
        UPDATE device_identifiers 
        SET identifier_value = UPPER(identifier_value)
        WHERE identifier_type = 'mac'
    """)
    identifiers_updated = cursor.rowcount
    
    print(f"\n✅ Normalized MACs:")
    print(f"   - Devices: {devices_updated}")
    print(f"   - Sightings: {sightings_updated}")
    print(f"   - Identifiers: {identifiers_updated}")

def main():
    print("🔧 NetPet MAC Address Duplicate Fixer")
    print("=" * 50)
    
    # Backup first
    print(f"\n📦 Creating backup...")
    import shutil
    backup_path = f"{DB_PATH}.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    shutil.copy2(DB_PATH, backup_path)
    print(f"✅ Backup created: {backup_path}")
    
    # Connect to database
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    try:
        # Find duplicates
        print(f"\n🔍 Searching for duplicate MACs...")
        duplicates = get_duplicates(conn)
        
        if not duplicates:
            print("✅ No duplicates found!")
            return
        
        print(f"\n⚠️  Found {len(duplicates)} MACs with duplicates:")
        for mac_upper, count, variants in duplicates:
            print(f"   - {mac_upper}: {count} variants ({variants})")
        
        # Ask for confirmation
        response = input(f"\n❓ Merge {len(duplicates)} duplicate MACs? [y/N]: ")
        if response.lower() != 'y':
            print("❌ Aborted")
            return
        
        # Merge duplicates
        print(f"\n🔄 Merging duplicates...")
        merged_count = 0
        for mac_upper, count, variants in duplicates:
            result = merge_duplicate_devices(conn, mac_upper)
            if result:
                merged_count += 1
        
        # Normalize all MACs
        normalize_all_macs(conn)
        
        # Commit changes
        conn.commit()
        
        print(f"\n✅ SUCCESS!")
        print(f"   - Merged {merged_count} duplicate MACs")
        print(f"   - All MACs normalized to uppercase")
        print(f"   - Backup saved to: {backup_path}")
        
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        conn.rollback()
        print("   Database rolled back - no changes made")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    finally:
        conn.close()

if __name__ == "__main__":
    main()

