#!/usr/bin/env python3
"""
Quick BLE Scanner Test
Tests if your Adafruit BLE sniffer works
"""

import sys

def test_pybluez():
    """Test using PyBluez"""
    try:
        import bluetooth
        print("✅ PyBluez installed")
        
        print("\n🔍 Scanning for Bluetooth devices (Classic)...")
        nearby_devices = bluetooth.discover_devices(duration=8, lookup_names=True)
        
        print(f"\n📱 Found {len(nearby_devices)} classic Bluetooth devices:")
        for addr, name in nearby_devices:
            print(f"  {addr} - {name}")
        
        return True
    except ImportError:
        print("❌ PyBluez not installed")
        return False
    except Exception as e:
        print(f"❌ PyBluez error: {e}")
        return False

def test_bluepy():
    """Test using Bluepy (Better for BLE)"""
    try:
        from bluepy.btle import Scanner, DefaultDelegate
        print("\n✅ Bluepy installed")
        
        class ScanDelegate(DefaultDelegate):
            def __init__(self):
                DefaultDelegate.__init__(self)
        
        print("\n🔍 Scanning for BLE devices...")
        scanner = Scanner().withDelegate(ScanDelegate())
        devices = scanner.scan(10.0)  # 10 second scan
        
        print(f"\n📱 Found {len(devices)} BLE devices:")
        for dev in devices:
            print(f"\n  MAC: {dev.addr}")
            print(f"  RSSI: {dev.rssi} dBm")
            for (adtype, desc, value) in dev.getScanData():
                print(f"    {desc}: {value}")
        
        return True
    except ImportError:
        print("❌ Bluepy not installed")
        print("Install with: sudo pip3 install bluepy --break-system-packages")
        return False
    except Exception as e:
        print(f"❌ Bluepy error: {e}")
        print("\nTroubleshooting:")
        print("  1. Run with sudo: sudo python3 test_ble.py")
        print("  2. Check Bluetooth is enabled: hciconfig hci0 up")
        print("  3. Make sure adapter is not scanning: hciconfig hci0 noscan")
        return False

if __name__ == "__main__":
    print("🔵 Adafruit BLE Sniffer Test\n")
    
    # Check if running as root
    import os
    if os.geteuid() != 0:
        print("⚠️  Warning: Not running as root. BLE scanning may fail.")
        print("   Try: sudo python3 test_ble.py\n")
    
    # Test both libraries
    pybluez_ok = test_pybluez()
    bluepy_ok = test_bluepy()
    
    print("\n" + "="*50)
    if bluepy_ok:
        print("✅ BLE sniffer is working! Ready for NetPet integration.")
    elif pybluez_ok:
        print("⚠️  Classic Bluetooth works, but BLE needs bluepy")
    else:
        print("❌ Bluetooth not working. See troubleshooting above.")
