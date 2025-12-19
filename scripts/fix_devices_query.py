#!/usr/bin/env python3
"""Fix the get_your_network_devices functions to exclude containers"""
import re

# Read the backup file (pre-corruption)
with open("/opt/netpet/scripts/telegram_bot.py.bak_before_container_fix", "r") as f:
    content = f.read()

# New fixed function for get_your_network_devices
new_func1 = '''def get_your_network_devices(limit: int = 10, offset: int = 0) -> List[Dict]:
    """Get devices classified as personal, infrastructure, or netpet (EXCLUDES containers)"""
    conn = get_db_connection()
    if not conn:
        return []

    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    # Use normalized schema - EXCLUDE containers from default view
    cursor.execute("""
        SELECT d.*, dd.hostname, dd.custom_name, dd.model,
               dc.device_type, dc.ownership, dc.confidence,
               dt.trust_status, dt.trust_level
        FROM devices d
        LEFT JOIN device_details dd ON d.id = dd.device_id
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_trust dt ON d.id = dt.device_id
        WHERE (dc.ownership IN ('personal', 'infrastructure', 'netpet')
           OR dc.device_type IN ('personal', 'netpet', 'router', 'network')
           OR dt.trust_status IN ('personal', 'adopted', 'friend'))
           AND (dc.device_type IS NULL OR dc.device_type NOT IN ('container', 'docker'))
        ORDER BY d.last_seen DESC
        LIMIT ? OFFSET ?
    """, (limit, offset))
    devices = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return devices'''

# New fixed function for get_your_network_device_count
new_count = '''def get_your_network_device_count() -> int:
    """Count devices in your network (EXCLUDES containers)"""
    conn = get_db_connection()
    if not conn:
        return 0

    cursor = conn.cursor()
    # Use normalized schema - EXCLUDE containers
    cursor.execute("""
        SELECT COUNT(*) as count FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_trust dt ON d.id = dt.device_id
        WHERE (dc.ownership IN ('personal', 'infrastructure', 'netpet')
           OR dc.device_type IN ('personal', 'netpet', 'router', 'network')
           OR dt.trust_status IN ('personal', 'adopted', 'friend'))
           AND (dc.device_type IS NULL OR dc.device_type NOT IN ('container', 'docker'))
    """)
    count = cursor.fetchone()[0]
    conn.close()
    return count'''

# Replace get_your_network_devices
pattern1 = r"def get_your_network_devices\(limit: int = 10, offset: int = 0\) -> List\[Dict\]:.*?conn\.close\(\)\s+return devices"
match1 = re.search(pattern1, content, re.DOTALL)
if match1:
    content = content[:match1.start()] + new_func1 + content[match1.end():]
    print(f"✅ Replaced get_your_network_devices (was {match1.end()-match1.start()} chars)")
else:
    print("❌ Could not find get_your_network_devices")

# Replace get_your_network_device_count 
pattern2 = r"def get_your_network_device_count\(\) -> int:.*?conn\.close\(\)\s+return count"
match2 = re.search(pattern2, content, re.DOTALL)
if match2:
    content = content[:match2.start()] + new_count + content[match2.end():]
    print(f"✅ Replaced get_your_network_device_count (was {match2.end()-match2.start()} chars)")
else:
    print("❌ Could not find get_your_network_device_count")

# Write the fixed file
with open("/opt/netpet/scripts/telegram_bot.py", "w") as f:
    f.write(content)

print("\n✅ Fixed file written to /opt/netpet/scripts/telegram_bot.py")

