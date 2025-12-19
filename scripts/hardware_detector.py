#!/usr/bin/env python3
"""
NetPet Hardware Detector
Scans USB devices and system interfaces to determine capabilities
This is the "self-awareness" module that makes NetPet adapt to its hardware
"""

import os
import sys
import json
import subprocess
import re
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

# =====================================================
#  DATA STRUCTURES
# =====================================================

@dataclass
class HardwareCapability:
    """Represents a hardware capability"""
    name: str
    available: bool
    device: Optional[str] = None
    interface: Optional[str] = None
    chipset: Optional[str] = None
    modes: List[str] = None
    notes: Optional[str] = None

@dataclass
class NetPetCapabilities:
    """Complete capability map for this NetPet instance"""
    # Network Interfaces
    wifi_adapters: List[Dict] = None
    ble_adapters: List[Dict] = None
    ble_sniffers: List[Dict] = None
    lora_modules: List[Dict] = None
    ethernet: bool = False
    
    # Capabilities
    can_scan_wifi: bool = False
    can_scan_ble: bool = False
    can_capture_wifi: bool = False
    can_capture_ble: bool = False
    can_monitor_mode: bool = False
    can_pineapple_mode: bool = False
    can_mesh_network: bool = False
    
    # Modes Available
    modes: List[str] = None
    
    def __post_init__(self):
        if self.wifi_adapters is None:
            self.wifi_adapters = []
        if self.ble_adapters is None:
            self.ble_adapters = []
        if self.ble_sniffers is None:
            self.ble_sniffers = []
        if self.lora_modules is None:
            self.lora_modules = []
        if self.modes is None:
            self.modes = []

# =====================================================
#  HARDWARE DETECTION FUNCTIONS
# =====================================================

def run_command(cmd: List[str]) -> Optional[str]:
    """Run a shell command and return output"""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=5
        )
        return result.stdout if result.returncode == 0 else None
    except Exception as e:
        return None

def detect_usb_devices() -> List[Dict]:
    """Detect all USB devices using lsusb"""
    devices = []
    output = run_command(['lsusb'])
    
    if not output:
        return devices
    
    for line in output.strip().split('\n'):
        # Parse: Bus 001 Device 011: ID 10c4:ea60 Silicon Labs CP210x UART Bridge
        match = re.match(r'Bus (\d+) Device (\d+): ID ([0-9a-f]{4}):([0-9a-f]{4})\s+(.+)', line)
        if match:
            bus, device_num, vendor_id, product_id, description = match.groups()
            devices.append({
                'bus': bus,
                'device': device_num,
                'vendor_id': vendor_id,
                'product_id': product_id,
                'description': description
            })
    
    return devices

def detect_wifi_adapters() -> List[Dict]:
    """Detect WiFi network interfaces"""
    adapters = []
    
    # Get network interfaces
    output = run_command(['ip', 'link', 'show'])
    if not output:
        return adapters
    
    # Look for wireless interfaces (wlan*, wlx*)
    for line in output.split('\n'):
        if 'wl' in line and ':' in line:
            match = re.match(r'\d+:\s+(\w+):', line)
            if match:
                interface = match.group(1)
                
                # Get MAC address
                mac_match = re.search(r'link/ether ([0-9a-f:]{17})', line)
                mac = mac_match.group(1) if mac_match else None
                
                # Check if interface is up
                is_up = 'UP' in line
                
                # Try to get chipset info from USB devices
                chipset = None
                usb_devices = detect_usb_devices()
                
                # Common WiFi chipsets
                if 'RT5370' in str(usb_devices):
                    chipset = 'RT5370'
                elif 'MT7601' in str(usb_devices):
                    chipset = 'MT7601U'
                
                adapters.append({
                    'interface': interface,
                    'mac': mac,
                    'chipset': chipset,
                    'is_up': is_up,
                    'modes': ['managed']  # Can check for monitor mode later
                })
    
    return adapters

def detect_ble_adapters() -> List[Dict]:
    """Detect standard Bluetooth adapters (hci devices)"""
    adapters = []

    # Check for hci devices
    output = run_command(['hciconfig', '-a'])

    if output and 'hci' in output:
        # Parse hciconfig output - each device is a block
        current_device = None
        current_mac = None

        for line in output.split('\n'):
            # New device block starts with "hciX:"
            if line.startswith('hci'):
                # Save previous device if we have one
                if current_device:
                    adapters.append({
                        'device': current_device,
                        'mac': current_mac,
                        'type': 'standard_ble'
                    })

                # Start new device
                match = re.match(r'(hci\d+):', line)
                if match:
                    current_device = match.group(1)
                    current_mac = None  # Reset for this device

            # Look for BD Address in current device block
            elif 'BD Address:' in line and current_device:
                mac_match = re.search(r'BD Address:\s+([0-9A-Fa-f:]{17})', line)
                if mac_match:
                    current_mac = mac_match.group(1).upper()

        # Don't forget the last device
        if current_device:
            adapters.append({
                'device': current_device,
                'mac': current_mac,
                'type': 'standard_ble'
            })

    return adapters

def detect_ble_sniffers() -> List[Dict]:
    """Detect BLE packet sniffers (like Adafruit nRF51822)"""
    sniffers = []
    usb_devices = detect_usb_devices()
    
    for device in usb_devices:
        # Adafruit BLE Sniffer uses CP210x UART bridge
        if device['vendor_id'] == '10c4' and device['product_id'] == 'ea60':
            # Find corresponding ttyUSB device
            tty_devices = []
            try:
                tty_devices = os.listdir('/dev')
                tty_devices = [d for d in tty_devices if d.startswith('ttyUSB')]
            except:
                pass
            
            device_path = f"/dev/{tty_devices[0]}" if tty_devices else "/dev/ttyUSB0"
            
            sniffers.append({
                'device': device_path,
                'type': 'Adafruit_nRF51822',
                'vendor_id': device['vendor_id'],
                'product_id': device['product_id'],
                'description': device['description'],
                'capabilities': ['packet_capture', 'wireshark_export', 'forensic_analysis']
            })
    
    return sniffers

def detect_lora_modules() -> List[Dict]:
    """Detect LoRa modules (like Meshtastic)"""
    modules = []
    
    # Look for ttyACM devices (common for Meshtastic)
    try:
        tty_devices = os.listdir('/dev')
        acm_devices = [d for d in tty_devices if d.startswith('ttyACM')]
        
        for device in acm_devices:
            modules.append({
                'device': f'/dev/{device}',
                'type': 'potential_lora',
                'notes': 'May be Meshtastic or other LoRa device'
            })
    except:
        pass
    
    return modules

def check_ethernet() -> bool:
    """Check if ethernet is connected"""
    output = run_command(['ip', 'link', 'show'])
    if output:
        # Look for ethernet interface that's UP
        for line in output.split('\n'):
            if ('end0' in line or 'eth0' in line) and 'UP' in line:
                return True
    return False

def check_monitor_mode_capable() -> bool:
    """Check if any WiFi adapter supports monitor mode"""
    # This requires airmon-ng or iwconfig
    # For now, assume RT5370 and MT7601 support it
    wifi_adapters = detect_wifi_adapters()
    for adapter in wifi_adapters:
        if adapter.get('chipset') in ['RT5370', 'MT7601U', 'Atheros', 'Ralink']:
            return True
    return False

# =====================================================
#  CAPABILITY MAPPING
# =====================================================

def determine_capabilities() -> NetPetCapabilities:
    """Scan hardware and determine all capabilities"""
    
    caps = NetPetCapabilities()
    
    # Detect hardware
    caps.wifi_adapters = detect_wifi_adapters()
    caps.ble_adapters = detect_ble_adapters()
    caps.ble_sniffers = detect_ble_sniffers()
    caps.lora_modules = detect_lora_modules()
    caps.ethernet = check_ethernet()
    
    # Determine capabilities
    caps.can_scan_wifi = len(caps.wifi_adapters) > 0
    caps.can_scan_ble = len(caps.ble_adapters) > 0
    caps.can_capture_ble = len(caps.ble_sniffers) > 0
    caps.can_monitor_mode = check_monitor_mode_capable()
    caps.can_capture_wifi = caps.can_monitor_mode
    
    # Pineapple mode requires 2+ WiFi adapters
    caps.can_pineapple_mode = len(caps.wifi_adapters) >= 2
    
    # Mesh network requires LoRa or multiple NetPet nodes
    caps.can_mesh_network = len(caps.lora_modules) > 0
    
    # Build modes list
    if caps.can_scan_wifi:
        caps.modes.append('wifi_scanning')
    if caps.can_scan_ble:
        caps.modes.append('ble_scanning')
    if caps.can_capture_wifi:
        caps.modes.append('wifi_packet_capture')
    if caps.can_capture_ble:
        caps.modes.append('ble_packet_capture')
    if caps.can_pineapple_mode:
        caps.modes.append('pineapple_mode')
    if caps.can_mesh_network:
        caps.modes.append('mesh_network')
    
    return caps

# =====================================================
#  SAVE/LOAD CAPABILITIES
# =====================================================

def save_capabilities(caps: NetPetCapabilities, filepath: str = "/opt/netpet/data/capabilities.json"):
    """Save capabilities to JSON file"""
    try:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        
        with open(filepath, 'w') as f:
            json.dump(asdict(caps), f, indent=2)
        
        return True
    except Exception as e:
        print(f"Error saving capabilities: {e}")
        return False

def load_capabilities(filepath: str = "/opt/netpet/data/capabilities.json") -> Optional[NetPetCapabilities]:
    """Load capabilities from JSON file"""
    try:
        if not os.path.exists(filepath):
            return None
        
        with open(filepath, 'r') as f:
            data = json.load(f)
        
        return NetPetCapabilities(**data)
    except Exception as e:
        print(f"Error loading capabilities: {e}")
        return None

# =====================================================
#  DISPLAY FUNCTIONS
# =====================================================

def print_capabilities(caps: NetPetCapabilities):
    """Pretty print capabilities"""
    print("=" * 70)
    print("🔮 NetPet Hardware Capabilities")
    print("=" * 70)
    print()
    
    # Hardware Inventory
    print("📦 Hardware Inventory:")
    print(f"  WiFi Adapters: {len(caps.wifi_adapters)}")
    for adapter in caps.wifi_adapters:
        print(f"    • {adapter['interface']} ({adapter.get('chipset', 'unknown')})")
    
    print(f"  BLE Adapters: {len(caps.ble_adapters)}")
    for adapter in caps.ble_adapters:
        print(f"    • {adapter['device']} (Standard Scanner)")
    
    print(f"  BLE Sniffers: {len(caps.ble_sniffers)}")
    for sniffer in caps.ble_sniffers:
        print(f"    • {sniffer['device']} ({sniffer['type']})")
    
    print(f"  LoRa Modules: {len(caps.lora_modules)}")
    for module in caps.lora_modules:
        print(f"    • {module['device']}")
    
    print(f"  Ethernet: {'✅' if caps.ethernet else '❌'}")
    print()
    
    # Capabilities
    print("⚡ Capabilities:")
    print(f"  WiFi Scanning: {'✅' if caps.can_scan_wifi else '❌'}")
    print(f"  BLE Scanning: {'✅' if caps.can_scan_ble else '❌'}")
    print(f"  WiFi Packet Capture: {'✅' if caps.can_capture_wifi else '❌'}")
    print(f"  BLE Packet Capture: {'✅' if caps.can_capture_ble else '❌'}")
    print(f"  Monitor Mode: {'✅' if caps.can_monitor_mode else '❌'}")
    print(f"  Pineapple Mode: {'✅' if caps.can_pineapple_mode else '❌'}")
    print(f"  Mesh Network: {'✅' if caps.can_mesh_network else '❌'}")
    print()
    
    # Available Modes
    print("🎮 Available Modes:")
    for mode in caps.modes:
        print(f"  • {mode}")
    print()
    
    print("=" * 70)

def get_telegram_status(caps: NetPetCapabilities) -> str:
    """Generate Telegram-formatted status message"""
    msg = "🔮 <b>NetPet Capabilities</b>\n\n"
    
    # Hardware
    msg += "📦 <b>Hardware:</b>\n"
    msg += f"  • WiFi Adapters: {len(caps.wifi_adapters)}\n"
    msg += f"  • BLE Adapters: {len(caps.ble_adapters)}\n"
    msg += f"  • BLE Sniffers: {len(caps.ble_sniffers)}\n"
    msg += f"  • LoRa Modules: {len(caps.lora_modules)}\n\n"
    
    # Capabilities
    msg += "⚡ <b>Capabilities:</b>\n"
    msg += f"  {'✅' if caps.can_scan_wifi else '❌'} WiFi Scanning\n"
    msg += f"  {'✅' if caps.can_scan_ble else '❌'} BLE Scanning\n"
    msg += f"  {'✅' if caps.can_capture_wifi else '❌'} WiFi Packet Capture\n"
    msg += f"  {'✅' if caps.can_capture_ble else '❌'} BLE Packet Capture\n"
    msg += f"  {'✅' if caps.can_pineapple_mode else '❌'} Pineapple Mode\n"
    msg += f"  {'✅' if caps.can_mesh_network else '❌'} Mesh Network\n\n"
    
    # Modes
    if caps.modes:
        msg += "🎮 <b>Available Modes:</b>\n"
        for mode in caps.modes:
            msg += f"  • <code>{mode}</code>\n"
    
    return msg

# =====================================================
#  MAIN
# =====================================================

if __name__ == "__main__":
    print("\n🔍 Scanning hardware...\n")
    
    # Detect capabilities
    caps = determine_capabilities()
    
    # Print results
    print_capabilities(caps)
    
    # Save to file
    save_path = "/opt/netpet/data/capabilities.json"
    if save_capabilities(caps, save_path):
        print(f"✅ Capabilities saved to: {save_path}\n")
    else:
        print(f"⚠️  Could not save capabilities\n")
    
    # Show what commands will be available
    print("🎯 Available Commands Based on Hardware:")
    print()
    
    if caps.can_scan_wifi:
        print("  ✅ /wifi - Show WiFi devices")
        print("  ✅ /scan wifi - Scan for WiFi devices")
    
    if caps.can_scan_ble:
        print("  ✅ /ble - Show BLE devices")
        print("  ✅ /scan ble - Scan for BLE devices")
    else:
        print("  ❌ /ble - Need BLE adapter")
        print("  ❌ /scan ble - Need BLE adapter")
    
    if caps.can_scan_wifi or caps.can_scan_ble:
        print("  ✅ /scan - Scan all available interfaces")
        print("  ✅ /devices - Show all devices")
    
    if caps.can_capture_ble:
        print("  ✅ /investigate <device> - Deep BLE analysis")
        print("  ✅ /pcap ble <device> - Capture BLE packets")
    
    if caps.can_capture_wifi:
        print("  ✅ /pcap wifi <device> - Capture WiFi packets")
        print("  ✅ /monitor on - Enable monitor mode")
    
    if caps.can_pineapple_mode:
        print("  ✅ /pineapple start - Enable Pineapple mode")
    
    print()
