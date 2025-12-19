#!/usr/bin/env python3
"""
Import OUI (MAC Vendor) data from manuf file to SQLite database
Run once to populate the oui_lookup table
"""

import sqlite3
import sys
from pathlib import Path

def create_oui_table(db_path: str):
    """Create the oui_lookup table"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Drop existing table if it exists
    cursor.execute("DROP TABLE IF EXISTS oui_lookup")
    
    # Create new table
    cursor.execute("""
        CREATE TABLE oui_lookup (
            prefix TEXT PRIMARY KEY,
            short_name TEXT,
            full_name TEXT
        )
    """)
    
    # Create index for fast lookups
    cursor.execute("CREATE INDEX idx_oui_prefix ON oui_lookup(prefix)")
    
    conn.commit()
    conn.close()
    print("✅ Created oui_lookup table")

def parse_manuf_file(manuf_path: str):
    """Parse the manuf file and yield (prefix, short_name, full_name) tuples"""
    with open(manuf_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            line = line.strip()
            
            # Skip comments and empty lines
            if not line or line.startswith('#'):
                continue
            
            # Split by tabs/spaces
            parts = line.split(None, 2)  # Split on whitespace, max 3 parts
            
            if len(parts) >= 2:
                prefix = parts[0].replace(':', '').replace('-', '').upper()
                short_name = parts[1]
                full_name = parts[2] if len(parts) > 2 else short_name
                
                yield (prefix, short_name, full_name)

def import_oui_data(db_path: str, manuf_path: str):
    """Import OUI data from manuf file to database"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    count = 0
    batch = []
    batch_size = 1000
    
    print(f"📡 Reading {manuf_path}...")
    
    for entry in parse_manuf_file(manuf_path):
        batch.append(entry)
        count += 1
        
        # Insert in batches for performance
        if len(batch) >= batch_size:
            cursor.executemany(
                "INSERT OR REPLACE INTO oui_lookup (prefix, short_name, full_name) VALUES (?, ?, ?)",
                batch
            )
            conn.commit()
            batch = []
            print(f"  Imported {count} entries...", end='\r')
    
    # Insert remaining entries
    if batch:
        cursor.executemany(
            "INSERT OR REPLACE INTO oui_lookup (prefix, short_name, full_name) VALUES (?, ?, ?)",
            batch
        )
        conn.commit()
    
    conn.close()
    print(f"\n✅ Imported {count} OUI entries to database")

def verify_import(db_path: str):
    """Verify the import worked"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM oui_lookup")
    count = cursor.fetchone()[0]
    
    # Test a known MAC (Apple)
    cursor.execute("SELECT full_name FROM oui_lookup WHERE prefix = ?", ('94A990',))
    result = cursor.fetchone()
    
    conn.close()
    
    print(f"\n📊 Verification:")
    print(f"  Total entries: {count}")
    if result:
        print(f"  Test lookup (94:A9:90): {result[0]}")
    else:
        print(f"  ⚠️  Test lookup failed")
    
    return count > 0

def main():
    db_path = "/opt/netpet/db/grimoire.db"
    manuf_path = "/opt/netpet/data/oui/manuf"
    
    # Check if files exist
    if not Path(db_path).exists():
        print(f"❌ Database not found: {db_path}")
        sys.exit(1)
    
    if not Path(manuf_path).exists():
        print(f"❌ Manuf file not found: {manuf_path}")
        sys.exit(1)
    
    print("🚀 Starting OUI import...")
    print(f"  Database: {db_path}")
    print(f"  Manuf file: {manuf_path}\n")
    
    # Create table
    create_oui_table(db_path)
    
    # Import data
    import_oui_data(db_path, manuf_path)
    
    # Verify
    if verify_import(db_path):
        print("\n✅ OUI import complete!")
    else:
        print("\n❌ Import verification failed")
        sys.exit(1)

if __name__ == "__main__":
    main()
