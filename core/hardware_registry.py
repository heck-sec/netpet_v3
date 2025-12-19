#!/usr/bin/env python3
"""
NetPet Hardware Registry - Central hardware abstraction layer

This is THE source of truth for:
- What hardware is connected to each NetPet device
- What capabilities each hardware provides
- What packages are required for each hardware type
- Routing commands to the right device(s) across the fleet

Usage in commands:
    from core.hardware_registry import get_registry
    registry = get_registry()

    # Check if capability exists anywhere in fleet
    if registry.has_capability('zigbee_sniff'):
        hw = registry.get_best_for('zigbee_sniff')

    # Get all devices with WiFi scanning
    wifi_devices = registry.get_all_with('wifi_scan')

    # Auto-install packages for new hardware
    registry.ensure_packages('zigbee')
"""

import subprocess
import time
import json
import sqlite3
import os
from typing import Dict, List, Optional, Callable, Tuple
from pathlib import Path
from dataclasses import dataclass, field

# Database path
DB_PATH = os.getenv('NETPET_DB', '/opt/netpet/db/grimoire.db')


@dataclass
class HardwareDevice:
    """Represents a known hardware device"""
    name: str
    usb_id: str  # vendor:product
    device_type: str  # netpet, friend, pentest
    serial_pattern: Optional[str] = None  # Pattern in /dev/serial/by-id
    port_pattern: Optional[str] = None  # e.g., ttyUSB*, ttyACM*
    baud_rate: Optional[int] = None
    handler: Optional[str] = None  # Module path for handler
    capabilities: List[str] = field(default_factory=list)
    firmware_url: Optional[str] = None
    notes: Optional[str] = None


# ===== KNOWN HARDWARE REGISTRY =====
KNOWN_HARDWARE: Dict[str, HardwareDevice] = {
    # === NETPET HARDWARE ===
    "adafruit_ble_sniffer": HardwareDevice(
        name="Adafruit Bluefruit LE Sniffer (nRF51822)",
        usb_id="10c4:ea60",
        device_type="netpet",
        serial_pattern="Silicon_Labs_CP2102N",
        port_pattern="ttyUSB*",
        baud_rate=460800,
        handler="core.protocol_handlers.ble_handler",
        capabilities=["ble_pcap", "forensics", "wireshark"],
        notes="Packet capture only - use hci0 for scanning"
    ),
    "homeseer_zwave": HardwareDevice(
        name="HomeSeer Z-Wave Plus",
        usb_id="1a86:55d4",
        device_type="netpet",
        serial_pattern="1a86_USB_Single_Serial",
        port_pattern="ttyACM*",
        baud_rate=115200,
        handler="core.protocol_handlers.zwave_handler",
        capabilities=["zwave_control", "zwave_scan"],
        notes="Z-Wave 7.23 firmware, 908.42 MHz"
    ),
    "cc2531_zigbee": HardwareDevice(
        name="CC2531 Zigbee Dongle",
        usb_id="0451:16ae",
        device_type="netpet",
        handler="core.protocol_handlers.zigbee_handler",
        capabilities=["zigbee_scan", "zigbee_sniff"],
        firmware_url="https://github.com/Koenkk/Z-Stack-firmware",
        notes="KillerBee compatible, channels 11-26"
    ),
    "ublox_gps": HardwareDevice(
        name="u-blox 7 GPS/GNSS",
        usb_id="1546:01a7",
        device_type="netpet",
        serial_pattern="u-blox_AG",
        port_pattern="ttyACM*",
        baud_rate=9600,
        handler="core.gps_module",
        capabilities=["gps_location", "nmea"]
    ),
    "tplink_ub500": HardwareDevice(
        name="TP-Link UB500 Bluetooth 5.0",
        usb_id="2357:0604",
        device_type="netpet",
        handler="core.protocol_handlers.ble_handler",
        capabilities=["ble_scan", "ble_connect"]
    ),
    "ralink_rt5370": HardwareDevice(
        name="Ralink RT5370 WiFi Adapter",
        usb_id="148f:5370",
        device_type="netpet",
        capabilities=["wifi_scan", "monitor_mode", "injection"]
    ),
    "panda_pau09": HardwareDevice(
        name="Panda PAU09 (MediaTek MT7610U)",
        usb_id="0e8d:7610",
        device_type="netpet",
        capabilities=["wifi_scan", "monitor_mode", "5ghz", "injection"],
        notes="Requires firmware-misc-nonfree package"
    ),

    # === FRIEND/PENTEST DEVICES ===
    "flipper_zero": HardwareDevice(
        name="Flipper Zero",
        usb_id="0483:5740",
        device_type="friend",
        port_pattern="ttyACM*",
        baud_rate=115200,
        capabilities=["subghz", "rfid", "nfc", "ir", "ble"],
        notes="Multi-tool, CLI over serial"
    ),
    "flipper_zero_dfu": HardwareDevice(
        name="Flipper Zero (DFU Mode)",
        usb_id="0483:df11",
        device_type="friend",
        capabilities=["firmware_update"],
        notes="Firmware update mode"
    ),
    "hackrf_one": HardwareDevice(
        name="HackRF One",
        usb_id="1d50:6089",
        device_type="friend",
        capabilities=["sdr", "subghz", "1mhz_6ghz"],
        firmware_url="https://github.com/greatscottgadgets/hackrf",
        notes="1 MHz - 6 GHz SDR transceiver"
    ),
    "bruce_lilygo": HardwareDevice(
        name="Bruce (LilyGo T-Embed CC1101)",
        usb_id="303a:1001",  # ESP32-S3
        device_type="friend",
        port_pattern="ttyACM*",
        capabilities=["subghz", "wifi", "ble", "ir"],
        notes="ESP32-S3 with CC1101, WiFi attacks"
    ),
    "usb_army_knife": HardwareDevice(
        name="USB Army Knife (LilyGo T-Dongle)",
        usb_id="303a:1001",  # Also ESP32-S3
        device_type="friend",
        capabilities=["badusb", "wifi", "ble"],
        notes="ESP32-S3 USB HID attacks"
    ),
    "ubertooth_one": HardwareDevice(
        name="Ubertooth One",
        usb_id="1d50:6002",
        device_type="friend",
        capabilities=["ble_sniff", "bluetooth_classic"],
        notes="BLE and Bluetooth Classic sniffing"
    ),
    "yardstick_one": HardwareDevice(
        name="Yardstick One",
        usb_id="1d50:605b",
        device_type="friend",
        capabilities=["subghz", "300_928mhz"],
        notes="Sub-GHz transceiver for ISM bands"
    ),
    "rtlsdr": HardwareDevice(
        name="RTL-SDR",
        usb_id="0bda:2838",
        device_type="friend",
        capabilities=["sdr", "24mhz_1766mhz"],
        notes="Receive-only SDR dongle"
    ),
}


class HardwareRegistry:
    """Detect, manage, and wait for hardware devices"""

    def __init__(self):
        self.known_hardware = KNOWN_HARDWARE
        self._detected_cache: Dict[str, Dict] = {}
        self._last_scan = 0

    def detect_all(self, refresh: bool = False) -> Dict[str, Dict]:
        """Detect all known hardware devices"""
        if not refresh and self._detected_cache and (time.time() - self._last_scan) < 5:
            return self._detected_cache

        detected = {}
        usb_devices = self._get_usb_devices()
        serial_devices = self._get_serial_devices()

        for key, hw in self.known_hardware.items():
            status = self._check_device(hw, usb_devices, serial_devices)
            if status['detected']:
                detected[key] = {
                    'name': hw.name,
                    'type': hw.device_type,
                    'port': status.get('port'),
                    'capabilities': hw.capabilities,
                    'handler': hw.handler
                }

        self._detected_cache = detected
        self._last_scan = time.time()
        return detected

    def _get_usb_devices(self) -> List[str]:
        """Get all connected USB device IDs"""
        try:
            result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
            return result.stdout.strip().split('\n') if result.returncode == 0 else []
        except:
            return []

    def _get_serial_devices(self) -> Dict[str, str]:
        """Get serial devices by ID mapping"""
        serial_by_id = Path("/dev/serial/by-id")
        if not serial_by_id.exists():
            return {}

        devices = {}
        for link in serial_by_id.iterdir():
            try:
                devices[link.name] = str(link.resolve())
            except:
                pass
        return devices

    def _check_device(self, hw: HardwareDevice, usb_devices: List[str],
                      serial_devices: Dict[str, str]) -> Dict:
        """Check if a specific device is connected"""
        # Check USB ID
        usb_found = any(hw.usb_id.lower() in line.lower() for line in usb_devices)
        if not usb_found:
            return {'detected': False}

        # Find port if serial pattern specified
        port = None
        if hw.serial_pattern:
            for name, path in serial_devices.items():
                if hw.serial_pattern in name:
                    port = path
                    break

        # Fallback to port pattern
        if not port and hw.port_pattern:
            import glob
            matches = glob.glob(f"/dev/{hw.port_pattern}")
            if matches:
                port = matches[0]

        return {'detected': True, 'port': port}

    def wait_for_device(self, device_key: str = None, timeout: int = 60,
                        callback: Optional[Callable] = None) -> Optional[Dict]:
        """
        Wait for a new device to be plugged in

        Args:
            device_key: Specific device to wait for, or None for any new device
            timeout: Max seconds to wait
            callback: Function to call with status updates

        Returns:
            Device info dict or None if timeout
        """
        start_devices = set(self._get_usb_devices())
        start_time = time.time()

        if callback:
            callback(f"Waiting for {'device ' + device_key if device_key else 'any new device'}...")

        while time.time() - start_time < timeout:
            time.sleep(1)
            current_devices = set(self._get_usb_devices())
            new_devices = current_devices - start_devices

            if new_devices:
                # Something new connected
                self.detect_all(refresh=True)

                if device_key:
                    hw = self.known_hardware.get(device_key)
                    if hw and any(hw.usb_id.lower() in d.lower() for d in new_devices):
                        if callback:
                            callback(f"✅ {hw.name} detected!")
                        return self._detected_cache.get(device_key)
                else:
                    # Return first known device found
                    for key, hw in self.known_hardware.items():
                        if any(hw.usb_id.lower() in d.lower() for d in new_devices):
                            if callback:
                                callback(f"✅ {hw.name} detected!")
                            return {
                                'key': key,
                                'name': hw.name,
                                'type': hw.device_type,
                                'capabilities': hw.capabilities
                            }

                    # Unknown device
                    if callback:
                        callback(f"⚠️ Unknown device connected: {list(new_devices)[0]}")
                    return {'unknown': True, 'raw': list(new_devices)[0]}

        if callback:
            callback("⏱️ Timeout waiting for device")
        return None

    def get_for_command(self, command: str) -> List[str]:
        """Get preferred hardware for a specific command"""
        COMMAND_HARDWARE = {
            'ble': ['tplink_ub500', 'adafruit_ble_sniffer'],
            'ble_pcap': ['adafruit_ble_sniffer', 'ubertooth_one'],
            'zigbee': ['cc2531_zigbee'],
            'zwave': ['homeseer_zwave'],
            'wifi': ['mt7601u_wifi', 'mediatek_wifi'],
            'gps': ['ublox_gps'],
            'subghz': ['flipper_zero', 'hackrf_one', 'bruce_lilygo', 'yardstick_one'],
            'sdr': ['hackrf_one', 'rtlsdr'],
        }
        return COMMAND_HARDWARE.get(command, [])

    def get_available_for_command(self, command: str) -> List[Dict]:
        """Get available hardware that can handle a command"""
        preferred = self.get_for_command(command)
        detected = self.detect_all()

        available = []
        for key in preferred:
            if key in detected:
                available.append({
                    'key': key,
                    **detected[key]
                })
        return available

    # === DATABASE INTEGRATION (Fleet-wide queries) ===

    def get_db(self) -> sqlite3.Connection:
        """Get database connection"""
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

    def has_capability_in_fleet(self, capability: str) -> bool:
        """Check if ANY device in the fleet has this capability"""
        conn = self.get_db()
        cur = conn.cursor()
        cur.execute("""
            SELECT COUNT(*) FROM netpet_hardware
            WHERE status = 'active'
            AND capabilities LIKE ?
        """, (f'%{capability}%',))
        count = cur.fetchone()[0]
        conn.close()
        return count > 0

    def get_fleet_hardware_for(self, capability: str) -> List[Dict]:
        """Get ALL hardware across fleet with this capability"""
        conn = self.get_db()
        cur = conn.cursor()
        cur.execute("""
            SELECT h.*, n.nickname, n.tailscale_ip, n.local_ip, n.status as node_status
            FROM netpet_hardware h
            JOIN netpet_nodes n ON h.device_id = n.device_id
            WHERE h.status = 'active'
            AND h.capabilities LIKE ?
            ORDER BY n.is_master DESC, n.nickname
        """, (f'%{capability}%',))

        results = []
        for row in cur.fetchall():
            results.append({
                'id': row['id'],
                'device_id': row['device_id'],
                'usb_id': row['usb_id'],
                'name': row['name'],
                'short_name': row['short_name'],
                'protocol': row['protocol'],
                'port': row['port'],
                'interface': row['interface_name'],
                'capabilities': json.loads(row['capabilities']) if row['capabilities'] else [],
                'node': row['nickname'],
                'node_ip': row['tailscale_ip'] or row['local_ip'],
                'node_online': row['node_status'] == 'active'
            })
        conn.close()
        return results

    def get_best_hardware_for(self, capability: str, prefer_local: bool = True) -> Optional[Dict]:
        """Get the BEST hardware for a capability (prefers master/local)"""
        hardware = self.get_fleet_hardware_for(capability)
        if not hardware:
            return None

        # Filter to online nodes only
        online = [h for h in hardware if h['node_online']]
        if not online:
            return hardware[0]  # Return first even if offline

        # Prefer local (Potato) if available
        if prefer_local:
            local = [h for h in online if h['node'] == 'Potato']
            if local:
                return local[0]

        return online[0]

    # === PACKAGE MANAGEMENT ===

    PACKAGE_REQUIREMENTS = {
        'zigbee': {
            'apt': ['libusb-1.0-0-dev', 'python3-usb'],
            'pip': ['pyusb', 'killerbee'],
            'check': 'zbid',
        },
        'zwave': {
            'apt': ['python3-serial'],
            'pip': ['pyserial'],
            'check': None,
        },
        'subghz': {
            'apt': ['libusb-1.0-0-dev'],
            'pip': ['rfcat'],
            'check': 'rfcat',
        },
        'ble_pcap': {
            'apt': ['wireshark-common', 'tshark'],
            'pip': ['pyserial'],
            'check': 'tshark',
        },
        'wifi_monitor': {
            'apt': ['aircrack-ng', 'iw', 'wireless-tools'],
            'pip': [],
            'check': 'airmon-ng',
        },
        'gps': {
            'apt': ['gpsd', 'gpsd-clients'],
            'pip': ['gpsd-py3'],
            'check': 'gpsd',
        },
        'sdr': {
            'apt': ['hackrf', 'libhackrf-dev'],
            'pip': [],
            'check': 'hackrf_info',
        },
    }

    def check_packages_installed(self, protocol: str) -> Tuple[bool, List[str]]:
        """Check if required packages are installed for a protocol"""
        reqs = self.PACKAGE_REQUIREMENTS.get(protocol, {})
        missing = []

        # Check command exists
        check_cmd = reqs.get('check')
        if check_cmd:
            result = subprocess.run(['which', check_cmd], capture_output=True)
            if result.returncode != 0:
                missing.append(f"command:{check_cmd}")

        return len(missing) == 0, missing

    def install_packages(self, protocol: str, callback: Optional[Callable] = None) -> bool:
        """Install required packages for a protocol"""
        reqs = self.PACKAGE_REQUIREMENTS.get(protocol)
        if not reqs:
            return True

        if callback:
            callback(f"📦 Installing packages for {protocol}...")

        # Install apt packages
        apt_pkgs = reqs.get('apt', [])
        if apt_pkgs:
            cmd = ['sudo', 'apt-get', 'install', '-y'] + apt_pkgs
            result = subprocess.run(cmd, capture_output=True)
            if result.returncode != 0 and callback:
                callback(f"⚠️ apt install failed: {result.stderr.decode()[:100]}")

        # Install pip packages
        pip_pkgs = reqs.get('pip', [])
        if pip_pkgs:
            cmd = ['pip3', 'install'] + pip_pkgs
            result = subprocess.run(cmd, capture_output=True)
            if result.returncode != 0 and callback:
                callback(f"⚠️ pip install failed: {result.stderr.decode()[:100]}")

        if callback:
            callback(f"✅ Packages installed for {protocol}")
        return True


# Singleton instance
_registry = None

def get_registry() -> HardwareRegistry:
    """Get the hardware registry singleton"""
    global _registry
    if _registry is None:
        _registry = HardwareRegistry()
    return _registry


# CLI testing
if __name__ == "__main__":
    reg = get_registry()
    print("=== Detected Hardware ===")
    for key, info in reg.detect_all().items():
        print(f"  {info['name']} ({info['type']})")
        if info.get('port'):
            print(f"    Port: {info['port']}")
        print(f"    Capabilities: {', '.join(info['capabilities'])}")

