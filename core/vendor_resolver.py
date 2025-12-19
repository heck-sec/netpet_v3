"""
Vendor Resolver - Multi-signal vendor identification

Priority order:
1. User-set vendor (locked)
2. DHCP hostname inference (e.g., "iPhone" → "Apple")
3. OUI lookup (if MAC is globally administered)
4. None (not "Unknown")

RULE: Never return "Unknown" or any variant - return None if we don't know.
The caller decides what to display for None.
"""
import sqlite3
import re
from typing import Optional, Tuple
from core.oui_manager import lookup_vendor

DB_PATH = "/opt/netpet/db/grimoire.db"

# Hostname patterns → Vendor mapping
# These are STRONG signals - if hostname says "iPhone", it's Apple
HOSTNAME_VENDOR_MAP = {
    # Apple
    r'^iPhone': 'Apple',
    r'^iPad': 'Apple',
    r'^iPod': 'Apple',
    r'^MacBook': 'Apple',
    r'^iMac': 'Apple',
    r'^Mac-': 'Apple',
    r'^Macmini': 'Apple',
    r"'s-iPhone$": 'Apple',
    r"'s-iPad$": 'Apple',
    r"'s-MacBook": 'Apple',
    # Samsung
    r'^Galaxy': 'Samsung',
    r'^SM-[A-Z]': 'Samsung',  # Samsung model numbers
    # Google
    r'^Pixel': 'Google',
    r'^Chromecast': 'Google',
    r'^Google-': 'Google',
    # Amazon
    r'^Fire-': 'Amazon',
    r'^Echo-': 'Amazon',
    r'^amazon-': 'Amazon',
    # Microsoft
    r'^DESKTOP-': 'Microsoft',  # Windows hostname pattern
    r'^Surface': 'Microsoft',
    r'^Xbox': 'Microsoft',
    # Sonos
    r'^Sonos-': 'Sonos',
    # Roku
    r'^Roku': 'Roku',
    # NetPet devices (your own hardware)
    r'^lepotato': 'NetPet',
    r'^pizero': 'NetPet',
    r'^netpet': 'NetPet',
}


def is_locally_administered(mac: str) -> bool:
    """Check if MAC is locally administered (randomized)"""
    if not mac:
        return False
    mac_clean = mac.replace(':', '').replace('-', '').upper()
    if len(mac_clean) < 2:
        return False
    try:
        first_byte = int(mac_clean[:2], 16)
        return bool(first_byte & 0x02)  # Bit 1 = locally administered
    except ValueError:
        return False


def get_dhcp_hostname(mac: str) -> Optional[str]:
    """Get hostname from DHCP fingerprint table"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT hostname FROM dhcp_fingerprints WHERE mac = ? AND hostname IS NOT NULL AND hostname != ''",
            (mac.upper(),)
        )
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None


def infer_vendor_from_hostname(hostname: str) -> Optional[str]:
    """Infer vendor from hostname pattern"""
    if not hostname:
        return None
    for pattern, vendor in HOSTNAME_VENDOR_MAP.items():
        if re.search(pattern, hostname, re.IGNORECASE):
            return vendor
    return None


def resolve_vendor(mac: str, current_vendor: Optional[str] = None, is_locked: bool = False) -> Tuple[Optional[str], str]:
    """
    Resolve vendor for a MAC address using multiple signals.
    
    Returns:
        Tuple of (vendor_name, source)
        - vendor_name: "Apple", "Samsung", etc. or None
        - source: "user", "dhcp", "oui", or "none"
    
    NEVER returns "Unknown" - returns None instead.
    """
    # 1. User-set vendor takes priority
    if is_locked and current_vendor and current_vendor.lower() not in ('unknown', 'unknown locally administered', '(unknown: locally administered)'):
        return current_vendor, 'user'
    
    # 2. Try DHCP hostname inference (strongest signal for randomized MACs)
    dhcp_hostname = get_dhcp_hostname(mac)
    if dhcp_hostname:
        vendor = infer_vendor_from_hostname(dhcp_hostname)
        if vendor:
            return vendor, 'dhcp'
    
    # 3. Try OUI lookup (only useful for globally administered MACs)
    if not is_locally_administered(mac):
        oui_vendor = lookup_vendor(mac)
        if oui_vendor:
            return oui_vendor, 'oui'
    
    # 4. No vendor found
    return None, 'none'


def update_device_vendor(mac: str) -> bool:
    """
    Update a device's vendor in the database using best available signal.
    Only updates if we find a better vendor than what's there.
    
    Returns True if updated, False otherwise.
    """
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Get current state
        cursor.execute("""
            SELECT d.vendor, dc.is_locked 
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE d.mac = ?
        """, (mac.upper(),))
        row = cursor.fetchone()
        
        if not row:
            conn.close()
            return False
        
        current_vendor, is_locked = row[0], row[1] or False
        
        # Resolve best vendor
        new_vendor, source = resolve_vendor(mac, current_vendor, is_locked)
        
        # Skip if locked or no improvement
        if is_locked:
            conn.close()
            return False
        
        # Skip if current is already good
        bad_vendors = ('unknown', 'unknown locally administered', '(unknown: locally administered)', None, '')
        if current_vendor and current_vendor.lower() not in [v.lower() if v else '' for v in bad_vendors]:
            conn.close()
            return False
        
        # Update if we have a better vendor
        if new_vendor:
            cursor.execute("UPDATE devices SET vendor = ? WHERE mac = ?", (new_vendor, mac.upper()))
            conn.commit()
            conn.close()
            return True
        
        conn.close()
        return False
        
    except Exception as e:
        print(f"Error updating vendor: {e}")
        return False

