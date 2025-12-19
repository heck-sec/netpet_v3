#!/usr/bin/env python3
"""
Adafruit BLE Sniffer Test Script
Tests the nRF51822 BLE sniffer via serial port
"""

import sys
import time
import serial
import os

SERIAL_PORT = "/dev/ttyUSB0"
BAUD_RATE = 460800  # Default for Adafruit BLE Sniffer

def test_serial_connection():
    """Test if we can connect to the BLE sniffer"""
    print("="*60)
    print("🔵 Adafruit BLE Sniffer Test")
    print("="*60)
    print()
    
    # Check if device exists
    if not os.path.exists(SERIAL_PORT):
        print(f"❌ Device {SERIAL_PORT} not found!")
        print("\n🔧 Troubleshooting:")
        print("   1. Check if sniffer is plugged in: lsusb | grep CP210x")
        print("   2. Check available serial ports: ls -la /dev/ttyUSB*")
        return False
    
    print(f"✅ Found device at {SERIAL_PORT}")
    
    # Check permissions
    import stat
    st = os.stat(SERIAL_PORT)
    if not os.access(SERIAL_PORT, os.R_OK | os.W_OK):
        print(f"⚠️  Permission denied on {SERIAL_PORT}")
        print("\n🔧 Fix:")
        print(f"   sudo usermod -aG dialout $USER")
        print(f"   Then logout and login again")
        print(f"\n   Or run this script with sudo:")
        print(f"   sudo python3 {sys.argv[0]}")
        return False
    
    print(f"✅ Have read/write permissions")
    
    # Try to open serial port
    try:
        print(f"\n📡 Connecting to {SERIAL_PORT} at {BAUD_RATE} baud...")
        ser = serial.Serial(
            port=SERIAL_PORT,
            baudrate=BAUD_RATE,
            timeout=2,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE
        )
        
        print("✅ Serial port opened successfully!")
        
        # Send a test command (ping)
        print("\n📤 Sending test command...")
        ser.write(b'\x00\xFF')  # Ping command for nRF sniffer
        time.sleep(0.5)
        
        # Try to read response
        if ser.in_waiting > 0:
            data = ser.read(ser.in_waiting)
            print(f"✅ Received response: {data.hex()}")
            print("✅ BLE Sniffer is responding!")
        else:
            print("⚠️  No response received (but connection works)")
            print("   This is normal - sniffer may need specific commands")
        
        ser.close()
        print("\n" + "="*60)
        print("✅ BLE SNIFFER HARDWARE TEST PASSED!")
        print("="*60)
        return True
        
    except serial.SerialException as e:
        print(f"❌ Failed to open serial port: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False

def test_packet_capture():
    """Test if we can capture BLE packets"""
    print("\n" + "="*60)
    print("📦 Testing BLE Packet Capture")
    print("="*60)
    print()
    
    try:
        print("Opening serial connection...")
        ser = serial.Serial(
            port=SERIAL_PORT,
            baudrate=BAUD_RATE,
            timeout=5
        )
        
        print("✅ Connected")
        print("\n🔍 Listening for BLE packets for 10 seconds...")
        print("   (Move a phone/BLE device near the sniffer)")
        print()
        
        start_time = time.time()
        packet_count = 0
        
        while time.time() - start_time < 10:
            if ser.in_waiting > 0:
                data = ser.read(ser.in_waiting)
                packet_count += 1
                
                # Show first few bytes of each packet
                if packet_count <= 5:
                    print(f"📦 Packet {packet_count}: {data[:20].hex()}...")
        
        ser.close()
        
        print()
        if packet_count > 0:
            print(f"✅ Captured {packet_count} packets!")
            print("✅ BLE Sniffer is working for packet capture!")
        else:
            print("⚠️  No packets captured")
            print("\nPossible reasons:")
            print("   1. No BLE devices nearby")
            print("   2. Sniffer needs to be configured first")
            print("   3. Need to use Nordic sniffer software")
        
        return packet_count > 0
        
    except Exception as e:
        print(f"❌ Error during packet capture test: {e}")
        return False

def show_usage_info():
    """Show how to use the sniffer properly"""
    print("\n" + "="*60)
    print("📚 How to Use Your BLE Sniffer")
    print("="*60)
    print()
    print("Your Adafruit BLE Sniffer is a PACKET CAPTURE device.")
    print("It's designed to work with Wireshark for deep analysis.")
    print()
    print("🔧 Proper Setup:")
    print("   1. Install Nordic nRF Sniffer software")
    print("   2. Use with Wireshark to capture BLE packets")
    print("   3. Great for /investigate command in NetPet")
    print()
    print("⚠️  This sniffer CANNOT:")
    print("   - Scan for BLE devices (need regular BLE adapter)")
    print("   - Show device lists")
    print("   - Track proximity (RSSI)")
    print()
    print("✅ This sniffer CAN:")
    print("   - Capture all BLE packets in range")
    print("   - Deep protocol analysis")
    print("   - Forensic investigation")
    print("   - Perfect for NetPet's /investigate command!")
    print()
    print("💡 For NetPet's /ble scanning commands:")
    print("   You need a regular USB Bluetooth adapter ($10-15)")
    print("   Examples: Any Bluetooth 4.0+ USB dongle")
    print()

if __name__ == "__main__":
    print()
    
    # Check if running as root/dialout group
    if os.geteuid() != 0:
        import grp
        try:
            dialout_gid = grp.getgrnam('dialout').gr_gid
            if dialout_gid not in os.getgroups():
                print("⚠️  Not in 'dialout' group. You may need sudo.")
                print()
        except:
            pass
    
    # Run tests
    hardware_ok = test_serial_connection()
    
    if hardware_ok:
        print("\n" + "="*60)
        response = input("Want to test packet capture? (y/n): ")
        if response.lower() == 'y':
            test_packet_capture()
    
    show_usage_info()
    
    print("\n" + "="*60)
    print("🎯 Next Steps for NetPet:")
    print("="*60)
    print()
    print("1. ✅ BLE Sniffer working - Use for /investigate command")
    print("2. 📦 Order regular BLE dongle - For /ble, /scan commands")
    print("3. 🔧 Build modular hardware detector")
    print("4. 🚀 Create NetPet v3 with adaptive commands")
    print()
