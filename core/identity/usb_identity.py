"""
USB Identity Module - Read USB serial numbers

USB serial numbers NEVER change - they are the perfect anchor for hardware friends.
"""
import subprocess
from typing import Optional, Dict, List
import logging

logger = logging.getLogger(__name__)


# =============================================================================
# DEVICE FAMILIES - Group variants of the same device type
# is_friend=True means these are playable pentest tools with /play commands
# is_friend=False means these are hardware peripherals (use /hardware)
# =============================================================================
DEVICE_FAMILIES = {
    # =========== FRIENDS (Playable pentest tools) ===========
    'flipper': {
        'emoji': '🐬',
        'category': 'multi-tool',
        'is_friend': True,
        'capabilities': ['subghz', 'nfc', 'rfid', 'ir', 'ble', 'gpio', 'badusb'],
        'variants': {
            'zero': {'name': 'Flipper Zero', 'generation': 1},
            'one': {'name': 'Flipper One', 'generation': 2},  # Future
        }
    },
    'hackrf': {
        'emoji': '📡',
        'category': 'sdr',
        'is_friend': True,
        'capabilities': ['subghz', 'rf_tx', 'rf_rx', 'spectrum'],
        'variants': {
            'one': {'name': 'HackRF One', 'has_portapack': False},
            'portapack': {'name': 'HackRF PortaPack', 'has_portapack': True},
            'mayhem': {'name': 'HackRF H2M', 'has_portapack': True, 'firmware': 'mayhem'},
            'h4m': {'name': 'HackRF H4M', 'has_portapack': True},
        }
    },
    'bruce': {
        'emoji': '🦈',
        'category': 'multi-tool',
        'is_friend': True,
        'capabilities': ['wifi', 'ble', 'subghz', 'ir', 'nfc', 'badusb'],
        'variants': {
            't_embed': {'name': 'Bruce (T-Embed CC1101)', 'board': 'lilygo_t_embed'},
            't_display': {'name': 'Bruce (T-Display)', 'board': 'lilygo_t_display'},
            'cardputer': {'name': 'Bruce (Cardputer)', 'board': 'm5stack_cardputer'},
        }
    },
    'yardstick': {
        'emoji': '🦆',
        'category': 'rf',
        'is_friend': True,
        'capabilities': ['subghz', 'rf_tx', 'rf_rx'],
        'variants': {
            'one': {'name': 'YARD Stick One'},
        }
    },
    'ubertooth': {
        'emoji': '🦷',
        'category': 'ble',
        'is_friend': True,
        'capabilities': ['ble_sniff', 'ble_jam'],
        'variants': {
            'one': {'name': 'Ubertooth One'},
        }
    },
    'zigbee': {
        'emoji': '🐝',
        'category': 'zigbee',
        'is_friend': True,  # Zigbee sniffers are playable
        'capabilities': ['zigbee_sniff', 'zigbee_inject'],
        'variants': {
            'cc2531': {'name': 'CC2531 Zigbee Sniffer'},
            'cc2652': {'name': 'CC2652 Zigbee Coordinator'},
            'sonoff': {'name': 'Sonoff Zigbee Dongle'},
        }
    },
    'proxmark': {
        'emoji': '💳',
        'category': 'rfid',
        'is_friend': True,  # Proxmark is definitely playable
        'capabilities': ['rfid_read', 'rfid_write', 'rfid_emulate', 'nfc'],
        'variants': {
            'pm3_easy': {'name': 'Proxmark3 Easy'},
            'pm3_rdv4': {'name': 'Proxmark3 RDV4'},
            'chameleon': {'name': 'Chameleon Mini/Tiny'},
        }
    },

    # =========== HARDWARE (Peripherals - not playable) ===========
    'wifi_adapter': {
        'emoji': '📶',
        'category': 'wifi',
        'is_friend': False,  # Hardware peripheral
        'capabilities': ['wifi_monitor', 'wifi_inject'],
        'variants': {
            'alfa_awus036ach': {'name': 'Alfa AWUS036ACH'},
            'alfa_awus036achm': {'name': 'Alfa AWUS036ACHM'},
            'alfa_awus1900': {'name': 'Alfa AWUS1900'},
            'panda_pau09': {'name': 'Panda PAU09'},
            'tp_link': {'name': 'TP-Link WiFi Adapter'},
        }
    },
    'ble_sniffer': {
        'emoji': '📲',
        'category': 'ble',
        'is_friend': False,  # Hardware peripheral (Adafruit nRF sniffer)
        'capabilities': ['ble_sniff'],
        'variants': {
            'nrf51822': {'name': 'nRF51822 BLE Sniffer'},
            'nrf52840': {'name': 'nRF52840 Dongle'},
        }
    },
    'usb_tools': {
        'emoji': '🔌',
        'category': 'usb',
        'is_friend': False,  # Hardware peripheral (serial adapters)
        'capabilities': ['serial'],
        'variants': {
            'ftdi': {'name': 'FTDI Serial'},
            'ch340': {'name': 'CH340 Serial'},
            'cp2102': {'name': 'CP2102 Serial'},
        }
    },
    # Special USB attack tools ARE friends (they play)
    'usb_attack': {
        'emoji': '🎭',
        'category': 'usb',
        'is_friend': True,  # These are playable attack tools
        'capabilities': ['badusb', 'hid_attack'],
        'variants': {
            'rubber_ducky': {'name': 'USB Rubber Ducky'},
            'bash_bunny': {'name': 'Bash Bunny'},
            'omg_cable': {'name': 'O.MG Cable'},
            'usb_armory': {'name': 'USB Armory'},
        }
    },
}


# =============================================================================
# USB SIGNATURES - Map VID:PID to device family and variant
# =============================================================================
USB_SIGNATURES = {
    # === FLIPPER FAMILY ===
    ('0483', '5740'): {'family': 'flipper', 'variant': 'zero'},
    # Future Flipper One - TBD

    # === HACKRF FAMILY ===
    ('1d50', '6089'): {'family': 'hackrf', 'variant': 'one'},         # HackRF One (no PortaPack)
    ('1d50', 'cc15'): {'family': 'hackrf', 'variant': 'portapack'},   # HackRF with PortaPack
    ('1d50', '6018'): {'family': 'hackrf', 'variant': 'mayhem'},      # PortaPack Mayhem firmware
    ('1d50', '604b'): {'family': 'hackrf', 'variant': 'h4m'},         # H4M variant

    # === BRUCE FAMILY (LilyGo boards with Bruce firmware) ===
    ('303a', '1001'): {'family': 'bruce', 'variant': 't_embed'},      # T-Embed CC1101
    ('303a', '80d1'): {'family': 'bruce', 'variant': 't_display'},    # T-Display S3
    ('303a', '80c2'): {'family': 'bruce', 'variant': 'cardputer'},    # Cardputer (ESP32-S3)

    # === YARD STICK / RF ===
    ('1d50', '605b'): {'family': 'yardstick', 'variant': 'one'},
    ('1fc9', '000c'): {'family': 'yardstick', 'variant': 'one'},      # Alt ID

    # === UBERTOOTH ===
    ('1d50', '6002'): {'family': 'ubertooth', 'variant': 'one'},
    ('ffff', '0004'): {'family': 'ubertooth', 'variant': 'one'},      # DFU mode

    # === ZIGBEE DEVICES ===
    ('10c4', 'ea60'): {'family': 'zigbee', 'variant': 'cc2531'},      # CC2531 via CP2102
    ('0451', '16a8'): {'family': 'zigbee', 'variant': 'cc2531'},      # CC2531 TI native
    ('1a86', '7523'): {'family': 'zigbee', 'variant': 'sonoff'},      # Sonoff dongle (CH340)
    ('10c4', '8a2a'): {'family': 'zigbee', 'variant': 'cc2652'},      # CC2652 coordinator

    # === WIFI ADAPTERS ===
    ('0bda', '8812'): {'family': 'wifi_adapter', 'variant': 'alfa_awus036ach'},
    ('0bda', '8813'): {'family': 'wifi_adapter', 'variant': 'alfa_awus036achm'},
    ('0bda', '8814'): {'family': 'wifi_adapter', 'variant': 'alfa_awus1900'},
    ('148f', '5370'): {'family': 'wifi_adapter', 'variant': 'ralink_rt5370'},  # Generic Ralink
    ('0e8d', '7610'): {'family': 'wifi_adapter', 'variant': 'panda_pau09'},    # Panda PAU09 = MediaTek MT7610U
    ('2357', '0604'): {'family': 'wifi_adapter', 'variant': 'tp_link'},  # UB500

    # === BLE SNIFFERS ===
    ('1915', '521a'): {'family': 'ble_sniffer', 'variant': 'nrf51822'},  # Adafruit sniffer
    ('1915', '520f'): {'family': 'ble_sniffer', 'variant': 'nrf52840'},  # nRF52840 dongle
    ('1915', 'cafe'): {'family': 'ble_sniffer', 'variant': 'nrf52840'},  # nRF52840 alt

    # === USB SERIAL ADAPTERS (Hardware - not friends) ===
    ('0403', '6001'): {'family': 'usb_tools', 'variant': 'ftdi'},
    ('0403', '6010'): {'family': 'usb_tools', 'variant': 'ftdi'},       # FT2232
    ('0403', '6014'): {'family': 'usb_tools', 'variant': 'ftdi'},       # FT232H
    ('1a86', '55d4'): {'family': 'usb_tools', 'variant': 'ch340'},      # CH9102
    # Note: 1a86:7523 and 10c4:ea60 removed - too generic, used by many devices

    # === USB ATTACK TOOLS (Friends - playable) ===
    ('05ac', '0227'): {'family': 'usb_attack', 'variant': 'rubber_ducky'},  # Ducky (fake Apple)
    ('f000', 'ff02'): {'family': 'usb_attack', 'variant': 'bash_bunny'},
    ('16d0', '124e'): {'family': 'usb_attack', 'variant': 'omg_cable'},
    ('1d6b', '0104'): {'family': 'usb_attack', 'variant': 'usb_armory'},

    # === PROXMARK / RFID (Friends - playable) ===
    ('9ac4', '4b8f'): {'family': 'proxmark', 'variant': 'pm3_easy'},
    ('9ac4', '4b8d'): {'family': 'proxmark', 'variant': 'pm3_rdv4'},
    ('03eb', '2ff4'): {'family': 'proxmark', 'variant': 'chameleon'},   # Chameleon Mini
    ('16d0', '06bf'): {'family': 'proxmark', 'variant': 'chameleon'},   # Chameleon Tiny
}


class USBIdentity:
    """Read USB device serial numbers and identifiers"""

    @classmethod
    def get_device_info(cls, vendor_id: str, product_id: str) -> Optional[Dict]:
        """Look up device family and variant info from USB IDs"""
        key = (vendor_id.lower(), product_id.lower())
        if key not in USB_SIGNATURES:
            return None

        sig = USB_SIGNATURES[key]
        family_name = sig['family']
        variant_name = sig['variant']

        if family_name not in DEVICE_FAMILIES:
            return None

        family = DEVICE_FAMILIES[family_name]
        variant = family.get('variants', {}).get(variant_name, {})

        # Check if this family is a "friend" (playable) or "hardware" (peripheral)
        is_playable = family.get('is_friend', False)

        return {
            'family': family_name,
            'variant': variant_name,
            'type': family_name,  # For backwards compat
            'name': variant.get('name', family_name.title()),
            'emoji': family.get('emoji', '🔧'),
            'category': family.get('category', 'unknown'),
            'capabilities': family.get('capabilities', []),
            'variant_info': variant,
            'is_playable': is_playable,  # True = friend, False = hardware
        }

    @classmethod
    def scan_all(cls) -> List[Dict]:
        """Scan all USB devices using lsusb and get serial numbers"""
        devices = []
        try:
            # Get basic USB info
            result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=10)
            if result.returncode != 0:
                logger.error(f"lsusb failed: {result.stderr}")
                return devices

            for line in result.stdout.strip().split('\n'):
                if not line:
                    continue
                # Parse: Bus 001 Device 002: ID 0483:5740 STMicroelectronics Virtual COM Port
                parts = line.split('ID ')
                if len(parts) < 2:
                    continue

                id_part = parts[1].split(' ')[0]
                if ':' not in id_part:
                    continue

                vendor_id, product_id = id_part.split(':')
                product_name = ' '.join(parts[1].split(' ')[1:]) if len(parts[1].split(' ')) > 1 else 'Unknown'

                device = {
                    'vendor_id': vendor_id.lower(),
                    'product_id': product_id.lower(),
                    'product': product_name,
                    'serial': None,
                    'is_friend': False,
                    'is_hardware': False,
                }

                # Try to get serial number
                device['serial'] = cls.get_serial_number(vendor_id, product_id)

                # Check if this is a known device using family system
                device_info = cls.get_device_info(vendor_id, product_id)
                if device_info:
                    device.update(device_info)
                    # is_friend = playable pentest tool
                    # is_hardware = peripheral (WiFi adapter, serial adapter, etc.)
                    device['is_friend'] = device_info.get('is_playable', False)
                    device['is_hardware'] = not device_info.get('is_playable', False)

                devices.append(device)

        except Exception as e:
            logger.error(f"USB scan failed: {e}")

        return devices
    
    @classmethod
    def get_serial_number(cls, vendor_id: str, product_id: str) -> Optional[str]:
        """Get USB serial number using lsusb -v"""
        try:
            result = subprocess.run(
                ['lsusb', '-v', '-d', f'{vendor_id}:{product_id}'],
                capture_output=True, text=True, timeout=5
            )
            for line in result.stdout.split('\n'):
                if 'iSerial' in line:
                    parts = line.strip().split()
                    if len(parts) >= 3 and parts[2] != '0':
                        return parts[2]
        except Exception as e:
            logger.debug(f"Could not get serial for {vendor_id}:{product_id}: {e}")
        return None
    
    @classmethod
    def find_friends(cls) -> List[Dict]:
        """Find all connected FRIEND devices (playable pentest tools)"""
        return [d for d in cls.scan_all() if d.get('is_friend')]

    @classmethod
    def find_hardware(cls) -> List[Dict]:
        """Find all connected HARDWARE devices (peripherals like WiFi adapters)"""
        return [d for d in cls.scan_all() if d.get('is_hardware')]

    @classmethod
    def find_all_known(cls) -> List[Dict]:
        """Find all known USB devices (both friends and hardware)"""
        return [d for d in cls.scan_all() if d.get('is_friend') or d.get('is_hardware')]

    @classmethod
    def find_serial_ports(cls) -> Dict[str, str]:
        """Find available serial ports and their USB associations"""
        ports = {}
        try:
            import glob
            for port in glob.glob('/dev/ttyACM*') + glob.glob('/dev/ttyUSB*'):
                ports[port] = cls._get_port_usb_info(port)
        except Exception as e:
            logger.error(f"Serial port scan failed: {e}")
        return ports
    
    @classmethod
    def _get_port_usb_info(cls, port: str) -> Optional[str]:
        """Get USB device info for a serial port"""
        try:
            import os
            # Follow symlink to get device path
            device_path = os.path.realpath(f'/sys/class/tty/{os.path.basename(port)}/device')
            if os.path.exists(f'{device_path}/../idVendor'):
                with open(f'{device_path}/../idVendor') as f:
                    vendor = f.read().strip()
                with open(f'{device_path}/../idProduct') as f:
                    product = f.read().strip()
                return f"{vendor}:{product}"
        except Exception:
            pass
        return None


# Test when run directly
if __name__ == '__main__':
    print("Scanning USB devices...")
    for dev in USBIdentity.scan_all():
        status = "🎮 FRIEND" if dev.get('is_friend') else "📦"
        print(f"{status} {dev.get('product', 'Unknown')}")
        print(f"   ID: {dev['vendor_id']}:{dev['product_id']}")
        print(f"   Serial: {dev.get('serial', 'None')}")
        if dev.get('is_friend'):
            print(f"   Type: {dev.get('type')} {dev.get('emoji', '')}")
        print()

