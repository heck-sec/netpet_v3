#!/usr/bin/env python3
"""
NetPet Device Correlator
Groups raw signals (WiFi, BLE, ARP, probes) into physical devices.

Signals → Correlation Engine → Physical Devices

Correlation methods:
1. Vendor matching (same OUI = likely same manufacturer)
2. Timing correlation (signals seen within same time window)
3. DHCP fingerprint matching
4. Hostname patterns (iPhone-*, android-*, etc.)
5. User-defined links
"""

import sqlite3
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

DB_PATH = "/opt/netpet/db/grimoire.db"
OUI_PATH = "/opt/netpet/data/oui/manuf"

# Correlation confidence weights
WEIGHTS = {
    'same_vendor': 0.3,
    'timing_correlation': 0.4,
    'dhcp_match': 0.6,
    'hostname_pattern': 0.5,
    'user_linked': 1.0,
    'same_ip': 0.7,
}

# Known device patterns (hostname/BLE name → device type)
HOSTNAME_PATTERNS = {
    # Mobile devices
    r'iphone|ipad': 'mobile',
    r'android|galaxy.*s\d|pixel|oneplus|xiaomi|oppo|vivo': 'mobile',
    r'redmi|poco|realme|huawei.*p\d|honor': 'mobile',

    # Computers
    r'macbook|imac|mac-?mini|mac-?pro|mac-?studio': 'computer',
    r'desktop|workstation|pc-|laptop|thinkpad|xps|surface': 'computer',
    r'dell-|lenovo-|hp-.*pc|asus-.*pc': 'computer',

    # TVs and Media devices
    r'\[tv\]|smart-?tv|samsung.*series|lg.*tv|sony.*bravia': 'media',
    r'crystal.*uhd|qled|oled.*tv|webos|tizen': 'media',
    r'chromecast|roku|firestick|fire-?tv|appletv|apple-?tv': 'media',
    r'shield|nvidia.*shield|mi-?box|streaming': 'media',
    r'vizio|tcl|hisense|philips.*tv': 'media',

    # Smart speakers / Voice assistants
    r'echo|alexa|echo-?dot|echo-?show': 'smart_speaker',
    r'google-?home|nest-?hub|nest-?mini|nest-?audio': 'smart_speaker',
    r'homepod|home-?pod': 'smart_speaker',

    # Cameras / Security
    r'nest-?cam|ring-?cam|wyze-?cam|blink|arlo': 'camera',
    r'eufy|reolink|amcrest|hikvision|dahua': 'camera',
    r'doorbell|floodlight.*cam|security.*cam': 'camera',

    # Printers
    r'printer|print-?server|hp-?.*print|epson|canon|brother': 'printer',
    r'laserjet|deskjet|officejet|pixma|workforce': 'printer',

    # Gaming
    r'playstation|ps[345]|xbox|nintendo|switch': 'gaming',
    r'steam-?deck|steamdeck|oculus|quest|psvr': 'gaming',

    # AUDIO DEVICES (headphones, speakers, earbuds)
    r'jbl|harman': 'audio',
    r'bose|quietcomfort|soundlink|soundbar': 'audio',
    r'sony.*wh-|sony.*wf-|sony.*linkbuds|sony.*xb': 'audio',
    r'airpods|beats|powerbeats|solo.*pro|studio.*buds': 'audio',
    r'sennheiser|jabra|plantronics|poly': 'audio',
    r'buds|earbuds|headphone|headset|speaker': 'audio',
    r'tune.*bt|soundcore|anker.*speaker|ue.*boom': 'audio',
    r'marshall|skullcandy|audio-technica': 'audio',
    r'sonos|bowers.*wilkins|bang.*olufsen|b&o': 'audio',
    r'denon|yamaha.*speaker|bowers': 'audio',

    # Containers / Docker (check BEFORE wearables to avoid watchtower → wearable)
    r'docker-|container-|watchtower|portainer|dozzle': 'container',
    r'traefik|nginx-proxy|caddy|haproxy': 'container',
    r'mqtt|mosquitto|redis|postgres|mysql|mariadb': 'container',

    # Wearables (avoid false positives from watchtower, etc)
    r'fitbit|garmin|whoop|oura': 'wearable',
    r'mi.*band|galaxy.*watch|apple.*watch|amazfit': 'wearable',
    r'vivosmart|vivoactive|forerunner|fenix': 'wearable',
    r'smart-?watch|fitness.*band': 'wearable',

    # IoT / Smart Home
    r'bhyve|rachio|orbit|sprinkler': 'iot',
    r'nest-?thermostat|ecobee|honeywell.*therm': 'iot',
    r'hue|lifx|wemo|kasa|tapo|govee': 'iot',
    r'smartthings|hubitat|home-?assistant': 'iot',
    r'sonoff|shelly|tuya|zigbee|z-?wave': 'iot',
    r'roomba|roborock|eufy.*vac|vacuum': 'iot',
    r'smart-?plug|smart-?switch|smart-?lock': 'iot',
    r'esp[0-9]|esp32|esp8266|arduino|nodemcu': 'iot',

    # Network devices
    r'router|gateway|modem|access-?point|extender': 'network',
    r'unifi|ubiquiti|eero|orbi|velop|deco': 'network',
    r'switch|nas|synology|qnap|freenas|truenas': 'network',

    # Pentest / Security tools
    r'flipper|hackrf|yardstick|proxmark': 'pentest',
    r'kali|parrot|hak5|pineapple|lan-?turtle': 'pentest',
    r'bruce|meshtastic|lora|lilygo': 'pentest',
}

# Vendor patterns that indicate device type
VENDOR_DEVICE_TYPES = {
    # Major tech companies (generic - need hostname for specific type)
    'Apple': 'apple_device',
    'Samsung': 'samsung_device',
    'Google': 'google_device',
    'Amazon': 'amazon_device',

    # SBCs and IoT platforms
    'Raspberry': 'sbc',
    'Libre Computer': 'sbc',  # Le Potato
    'Pine64': 'sbc',
    'Orange Pi': 'sbc',
    'Espressif': 'iot',
    'Texas Instruments': 'iot',
    'Nordic': 'iot',
    'Silicon Labs': 'iot',

    # Audio brands
    'Harman': 'audio',  # JBL parent company
    'Bose': 'audio',
    'Beats': 'audio',
    'Sennheiser': 'audio',
    'Jabra': 'audio',
    'Sonos': 'audio',
    'Bang & Olufsen': 'audio',
    'Skullcandy': 'audio',
    'JBL': 'audio',

    # Gaming
    'Sony Interactive': 'gaming',  # PlayStation
    'Microsoft': 'gaming',  # Xbox (but also computers...)
    'Nintendo': 'gaming',
    'Valve': 'gaming',  # Steam Deck

    # Cameras/Security
    'Wyze': 'camera',
    'Ring': 'camera',
    'Arlo': 'camera',
    'Eufy': 'camera',
    'Hikvision': 'camera',
    'Dahua': 'camera',

    # Network equipment
    'Ubiquiti': 'network',
    'Netgear': 'network',
    'TP-Link': 'network',
    'Linksys': 'network',
    'ASUS': 'network',
    'Cisco': 'network',
    'Aruba': 'network',

    # Printers
    'HP Inc': 'printer',
    'Hewlett Packard': 'printer',
    'Canon': 'printer',
    'Epson': 'printer',
    'Brother': 'printer',
    'Xerox': 'printer',

    # Pentest tools
    'Flipper Devices': 'pentest',
    'Great Scott': 'pentest',  # HackRF
    'Hak5': 'pentest',
}


class DeviceCorrelator:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.oui_cache = {}
        self._load_oui()
    
    def _load_oui(self):
        """Load OUI vendor lookup."""
        oui_path = Path(OUI_PATH)
        if oui_path.exists():
            with open(oui_path) as f:
                for line in f:
                    if line.startswith('#') or not line.strip():
                        continue
                    parts = line.split('\t')
                    if len(parts) >= 2:
                        self.oui_cache[parts[0].upper()] = parts[1].strip()
    
    def get_vendor(self, mac: str) -> Optional[str]:
        """Get vendor from MAC address."""
        mac_clean = mac.upper().replace(':', '').replace('-', '')[:6]
        # Try full OUI first, then shorter prefixes
        for length in [6, 7, 8, 9]:
            prefix = mac_clean[:length] if length <= len(mac_clean) else mac_clean
            if prefix in self.oui_cache:
                return self.oui_cache[prefix]
        return None
    
    def _get_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def correlate_signals(self, time_window_minutes: int = 5):
        """
        Main correlation loop. Groups signals seen in same time window
        with matching characteristics into physical devices.
        """
        conn = self._get_db()
        cur = conn.cursor()
        
        # Get recent uncorrelated signals from all sources
        cutoff = (datetime.now() - timedelta(minutes=time_window_minutes)).isoformat()
        
        signals = []
        
        # ARP signals (highest confidence - they're on our network)
        cur.execute("""
            SELECT 'arp' as type, mac, ip, vendor, hostname, seen_at 
            FROM arp_scans WHERE seen_at > ? ORDER BY seen_at DESC
        """, (cutoff,))
        signals.extend([dict(r) for r in cur.fetchall()])
        
        # WiFi signals  
        cur.execute("""
            SELECT 'wifi' as type, mac, NULL as ip, vendor, ssid as hostname, seen_at
            FROM wifi_scans WHERE seen_at > ? ORDER BY seen_at DESC
        """, (cutoff,))
        signals.extend([dict(r) for r in cur.fetchall()])
        
        # BLE signals
        cur.execute("""
            SELECT 'ble' as type, mac, NULL as ip, NULL as vendor, name as hostname, seen_at
            FROM ble_sightings WHERE seen_at > ? ORDER BY seen_at DESC
        """, (cutoff,))
        signals.extend([dict(r) for r in cur.fetchall()])
        
        # Probe requests
        cur.execute("""
            SELECT 'probe' as type, mac, NULL as ip, vendor, ssid_probed as hostname, seen_at
            FROM probe_requests WHERE seen_at > ? ORDER BY seen_at DESC  
        """, (cutoff,))
        signals.extend([dict(r) for r in cur.fetchall()])
        
        # Group by MAC first (exact matches)
        mac_groups = {}
        for sig in signals:
            mac = sig['mac'].upper().replace(':', '')
            if mac not in mac_groups:
                mac_groups[mac] = []
            mac_groups[mac].append(sig)
        
        # For each unique MAC, find or create a device
        for mac, sigs in mac_groups.items():
            self._process_signal_group(conn, mac, sigs)

        conn.commit()
        conn.close()

    def _process_signal_group(self, conn, mac_normalized: str, signals: list):
        """Process a group of signals with the same MAC."""
        cur = conn.cursor()

        # Format MAC with colons
        mac = ':'.join(mac_normalized[i:i+2] for i in range(0, 12, 2))
        uid = mac_normalized[-4:].upper()

        # Check if device already exists
        cur.execute("""
            SELECT d.id, d.is_physical FROM devices d
            WHERE UPPER(REPLACE(d.mac, ':', '')) = ?
        """, (mac_normalized,))
        existing = cur.fetchone()

        # Gather info from signals
        vendor = None
        hostname = None
        ip = None
        signal_types = set()

        for sig in signals:
            signal_types.add(sig['type'])
            if sig.get('vendor') and not vendor:
                vendor = sig['vendor']
            if sig.get('hostname') and not hostname:
                hostname = sig['hostname']
            if sig.get('ip') and not ip:
                ip = sig['ip']

        # If no vendor from signal, lookup from OUI
        if not vendor:
            vendor = self.get_vendor(mac)

        # Determine if this should be a "physical" device
        # Physical = on our network (ARP) OR user-classified OR high confidence
        is_physical = 1 if 'arp' in signal_types else 0

        now = datetime.now().isoformat()

        if existing:
            device_id = existing['id']
            # Update existing device
            cur.execute("""
                UPDATE devices SET
                    ip = COALESCE(?, ip),
                    vendor = COALESCE(?, vendor),
                    last_seen = ?,
                    is_physical = CASE WHEN ? = 1 THEN 1 ELSE is_physical END
                WHERE id = ?
            """, (ip, vendor, now, is_physical, device_id))
        else:
            # Create new device
            cur.execute("""
                INSERT INTO devices (mac, uid, ip, vendor, is_physical, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (mac, uid, ip, vendor, is_physical, now, now))
            device_id = cur.lastrowid

            # Create classification entry
            device_type = self._infer_device_type(vendor, hostname)
            cur.execute("""
                INSERT OR IGNORE INTO device_classifications
                (device_id, device_type, confidence, classified_by)
                VALUES (?, ?, 0.3, 'correlator')
            """, (device_id, device_type))

        # Record signal identifiers
        for sig_type in signal_types:
            cur.execute("""
                INSERT INTO device_identifiers
                (device_id, identifier_type, identifier_value, last_seen, seen_count)
                VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(identifier_type, identifier_value) DO UPDATE SET
                    last_seen = excluded.last_seen,
                    seen_count = seen_count + 1
            """, (device_id, sig_type + '_mac', mac, now))

    def _infer_device_type(self, vendor: str, hostname: str) -> Optional[str]:
        """Infer device type from vendor and hostname."""
        # Check hostname patterns
        if hostname:
            hostname_lower = hostname.lower()
            for pattern, dtype in HOSTNAME_PATTERNS.items():
                if re.search(pattern, hostname_lower):
                    return dtype

        # Check vendor patterns
        if vendor:
            for vendor_key, dtype in VENDOR_DEVICE_TYPES.items():
                if vendor_key.lower() in vendor.lower():
                    return dtype

        return None

    def get_physical_devices(self, include_offline: bool = False) -> list:
        """Get only physical devices (not raw signals)."""
        conn = self._get_db()
        cur = conn.cursor()

        if include_offline:
            cur.execute("""
                SELECT d.*, dc.device_type, dc.confidence
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                WHERE d.is_physical = 1
                ORDER BY d.last_seen DESC
            """)
        else:
            # Online = seen in last 10 minutes
            cutoff = (datetime.now() - timedelta(minutes=10)).isoformat()
            cur.execute("""
                SELECT d.*, dc.device_type, dc.confidence
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                WHERE d.is_physical = 1 AND d.last_seen > ?
                ORDER BY d.last_seen DESC
            """, (cutoff,))

        devices = [dict(r) for r in cur.fetchall()]
        conn.close()
        return devices


def run_correlation():
    """Run correlation cycle."""
    correlator = DeviceCorrelator()
    correlator.correlate_signals(time_window_minutes=60)
    print(f"Correlation complete. Physical devices: {len(correlator.get_physical_devices(include_offline=True))}")


if __name__ == '__main__':
    run_correlation()

