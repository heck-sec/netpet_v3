"""
OUI Manager - MAC Address Vendor Lookup
Queries the oui_lookup table in grimoire.db
"""
import sqlite3
import os
from typing import Optional

class OUIManager:
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self._check_database()

    def _check_database(self):
        """Check if OUI database exists"""
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"OUI database not found at {self.db_path}")

    def lookup(self, mac: str) -> Optional[str]:
        """
        Look up vendor name from MAC address
        
        Args:
            mac: MAC address (any format: AA:BB:CC:DD:EE:FF or AA-BB-CC-DD-EE-FF)
        
        Returns:
            Vendor name or None if not found
        """
        if not mac:
            return None
        
        # Clean MAC address
        mac_clean = mac.replace(':', '').replace('-', '').replace('.', '').upper()
        if len(mac_clean) < 6:
            return None

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Try different prefix lengths (6, 7, 9 chars for 24, 28, 36-bit OUIs)
            for length in [6, 7, 9]:
                prefix = mac_clean[:length]
                cursor.execute("SELECT full_name FROM oui_lookup WHERE prefix = ?", (prefix,))
                result = cursor.fetchone()

                if result and result[0] != '00:00:00':  # Skip special entry
                    conn.close()
                    return result[0]

            conn.close()
            return None

        except Exception as e:
            print(f"Error looking up OUI: {e}")
            return None
    
    def lookup_batch(self, macs: list) -> dict:
        """
        Look up multiple MAC addresses at once
        
        Args:
            macs: List of MAC addresses
        
        Returns:
            Dictionary mapping MAC to vendor name
        """
        results = {}
        for mac in macs:
            vendor = self.lookup(mac)
            results[mac] = vendor
        return results
    
    def get_stats(self) -> dict:
        """Get OUI database statistics"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("SELECT COUNT(*) FROM oui_lookup")
            total = cursor.fetchone()[0]

            conn.close()

            return {
                'total_entries': total,
                'database_path': self.db_path
            }
        except Exception as e:
            return {'error': str(e)}


# Singleton instance
_oui_manager = None

def get_oui_manager() -> OUIManager:
    """Get singleton OUI manager instance"""
    global _oui_manager
    if _oui_manager is None:
        _oui_manager = OUIManager()
    return _oui_manager


def lookup_vendor(mac: str) -> Optional[str]:
    """Quick lookup function"""
    try:
        manager = get_oui_manager()
        return manager.lookup(mac)
    except Exception:
        return None


if __name__ == "__main__":
    # Test
    manager = OUIManager()
    
    test_macs = [
        "A8:40:F8:A7:D6:01",
        "88:A2:9E:18:46:FF",
        "00:11:22:33:44:55"
    ]
    
    print("OUI Manager Test")
    print("=" * 50)
    
    for mac in test_macs:
        vendor = manager.lookup(mac)
        print(f"{mac} -> {vendor or 'Unknown'}")
    
    print("\nDatabase Stats:")
    stats = manager.get_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")
