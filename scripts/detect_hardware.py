#!/usr/bin/env python3
"""
Hardware Detection Script
Detects all connected NetPet hardware and creates device registry
"""

import subprocess
import json
import re
from typing import Dict, List


def detect_wifi_adapters() -> List[Dict]:
    """Detect all WiFi adapters"""
    adapters = []
    try:
        result = subprocess.run(['iw', 'dev'], capture_output=True, text=True, timeout=5)
        
        for line in result.stdout.split('\n'):
            if 'Interface' in line:
                match = re.search(r'Interface\s+(\w+)', line)
                if match:
                    iface = match.group(1)
                    adapters.append({
                        'id': iface,
                        'type': 'wifi_adapter',
                        'name': f'WiFi Adapter ({iface})',
                        'capabilities': ['wifi_scan', 'monitor_mode'],
                        'status': 'online'
                    })
    except:
        pass
    
    return adapters


def detect_ble_adapters() -> List[Dict]:
    """Detect BLE adapters"""
    adapters = []
    try:
        result = subprocess.run(['hciconfig', '-a'], capture_output=True, text=True, timeout=5)
        
        for line in result.stdout.split('\n'):
            if 'hci' in line and ':' in line:
                match = re.search(r'(hci\d+)', line)
                if match:
                    hci = match.group(1)
                    status = 'online' if 'UP' in line else 'offline'
                    adapters.append({
                        'id': hci,
                        'type': 'ble_adapter',
                        'name': f'BLE Adapter ({hci})',
                        'capabilities': ['ble_scan', 'ble_sniff'],
                        'status': status
                    })
    except:
        pass
    
    return adapters


def detect_zigbee_dongles() -> List[Dict]:
    """Detect Zigbee dongles (CC2531, etc.)"""
    dongles = []
    try:
        result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
        
        for line in result.stdout.split('\n'):
            if 'CC2531' in line or 'Texas Instruments' in line and '0451:16ae' in line:
                dongles.append({
                    'id': 'zigbee_cc2531',
                    'type': 'zigbee_dongle',
                    'name': 'CC2531 Zigbee Dongle',
                    'capabilities': ['zigbee_scan', 'zigbee_sniff'],
                    'status': 'online',
                    'device': '/dev/ttyACM0'
                })
    except:
        pass
    
    return dongles


def detect_ir_receivers() -> List[Dict]:
    """Detect IR receivers"""
    receivers = []
    try:
        result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=5)
        
        # Look for CP210x UART Bridge (common for IR receivers)
        if 'CP210x' in result.stdout or '10c4:ea60' in result.stdout:
            receivers.append({
                'id': 'ir_receiver_cp210x',
                'type': 'ir_receiver',
                'name': 'IR Receiver (CP210x)',
                'capabilities': ['ir_receive'],
                'status': 'online',
                'device': '/dev/ttyUSB0'
            })
    except:
        pass
    
    return receivers


def detect_all_hardware() -> Dict:
    """Detect all hardware and create registry"""
    registry = {
        'devices': []
    }
    
    # Detect all device types
    registry['devices'].extend(detect_wifi_adapters())
    registry['devices'].extend(detect_ble_adapters())
    registry['devices'].extend(detect_zigbee_dongles())
    registry['devices'].extend(detect_ir_receivers())
    
    return registry


def main():
    print("🔍 NetPet Hardware Detection\n")
    
    registry = detect_all_hardware()
    
    print(f"Found {len(registry['devices'])} devices:\n")
    
    for device in registry['devices']:
        status_emoji = '✅' if device['status'] == 'online' else '❌'
        print(f"{status_emoji} {device['name']}")
        print(f"   ID: {device['id']}")
        print(f"   Type: {device['type']}")
        print(f"   Capabilities: {', '.join(device['capabilities'])}")
        if 'device' in device:
            print(f"   Device: {device['device']}")
        print()
    
    # Save registry
    registry_path = '/opt/netpet/friends/registry.json'
    try:
        import os
        os.makedirs('/opt/netpet/friends', exist_ok=True)
        with open(registry_path, 'w') as f:
            json.dump(registry, f, indent=2)
        print(f"✅ Registry saved to {registry_path}")
    except Exception as e:
        print(f"⚠️  Could not save registry: {e}")
    
    print("\n" + "="*60)
    print("Next steps:")
    print("1. Fix BLE adapter if offline: sudo hciconfig hci0 up")
    print("2. Add Zigbee permissions: sudo chmod 666 /dev/ttyACM0")
    print("3. Test devices with /friends command")
    print("="*60)


if __name__ == '__main__':
    main()
