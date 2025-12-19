"""
NetPet Device Filter - Identifies NetPet fleet devices in scans

This module provides functions to check if a MAC/IP/hostname belongs to 
a NetPet device, so they can be filtered from regular device lists or
automatically classified as 'netpet' type.
"""

import sqlite3
from typing import Optional, Dict, Set
from functools import lru_cache

DB_PATH = '/opt/netpet/db/grimoire.db'

# Cache for NetPet signals (refreshed every 5 minutes via TTL)
_signal_cache: Dict[str, str] = {}
_cache_time: float = 0
CACHE_TTL = 300  # 5 minutes


def get_netpet_signals(db_path: str = DB_PATH) -> Dict[str, str]:
    """
    Get all known NetPet device signals (MACs, IPs, hostnames).
    
    Returns:
        Dict mapping signal_value (uppercase) -> device_id
    """
    import time
    global _signal_cache, _cache_time
    
    # Return cached if fresh
    if _signal_cache and (time.time() - _cache_time) < CACHE_TTL:
        return _signal_cache
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT signal_value, device_id FROM netpet_signals
        """)
        
        signals = {}
        for value, device_id in cursor.fetchall():
            signals[value.upper()] = device_id
        
        # Also add local IPs and Tailscale IPs from netpet_nodes
        cursor.execute("""
            SELECT device_id, local_ip, tailscale_ip, mac_eth, mac_wifi, mac_ble, hostname
            FROM netpet_nodes
        """)
        
        for row in cursor.fetchall():
            device_id = row[0]
            for value in row[1:]:
                if value:
                    signals[value.upper()] = device_id
        
        conn.close()
        
        _signal_cache = signals
        _cache_time = time.time()
        return signals
        
    except Exception as e:
        print(f"Error loading NetPet signals: {e}")
        return {}


def is_netpet_device(mac: str = None, ip: str = None, hostname: str = None,
                    db_path: str = DB_PATH) -> Optional[str]:
    """
    Check if a device is a NetPet device.
    
    Args:
        mac: MAC address to check
        ip: IP address to check
        hostname: Hostname to check
        db_path: Path to grimoire.db
        
    Returns:
        device_id if it's a NetPet device, None otherwise
    """
    signals = get_netpet_signals(db_path)
    
    if mac and mac.upper() in signals:
        return signals[mac.upper()]
    if ip and ip.upper() in signals:
        return signals[ip.upper()]
    if hostname and hostname.upper() in signals:
        return signals[hostname.upper()]
    
    return None


def get_netpet_macs(db_path: str = DB_PATH) -> Set[str]:
    """Get all MAC addresses belonging to NetPet devices."""
    signals = get_netpet_signals(db_path)
    macs = set()
    
    for signal in signals.keys():
        # MAC addresses have colons and are 17 chars (XX:XX:XX:XX:XX:XX)
        if ':' in signal and len(signal) == 17:
            macs.add(signal)
    
    return macs


def get_netpet_ips(db_path: str = DB_PATH) -> Set[str]:
    """Get all IP addresses belonging to NetPet devices."""
    signals = get_netpet_signals(db_path)
    ips = set()
    
    for signal in signals.keys():
        # IPs have dots and no colons
        if '.' in signal and ':' not in signal:
            ips.add(signal)
    
    return ips


def filter_netpet_devices(devices: list, db_path: str = DB_PATH) -> list:
    """
    Filter out NetPet devices from a list of scanned devices.
    
    Args:
        devices: List of device dicts with 'mac', 'ip', or 'hostname' keys
        db_path: Path to grimoire.db
        
    Returns:
        Filtered list without NetPet devices
    """
    netpet_macs = get_netpet_macs(db_path)
    netpet_ips = get_netpet_ips(db_path)
    
    filtered = []
    for device in devices:
        mac = device.get('mac', '').upper()
        ip = device.get('ip', '').upper()
        
        if mac in netpet_macs or ip in netpet_ips:
            continue  # Skip NetPet device
        
        filtered.append(device)
    
    return filtered


def clear_cache():
    """Clear the signal cache (call after updating netpet_signals table)."""
    global _signal_cache, _cache_time
    _signal_cache = {}
    _cache_time = 0

