#!/bin/bash
# Quick BLE Sniffer Hardware Check

echo "======================================================================"
echo "🔵 Adafruit BLE Sniffer Hardware Check"
echo "======================================================================"
echo ""

echo "📋 Step 1: Check USB Connection"
echo "----------------------------------------------------------------------"
echo "Looking for CP210x UART Bridge..."
lsusb | grep -i "10c4:ea60"
if [ $? -eq 0 ]; then
    echo "✅ BLE Sniffer detected via USB"
else
    echo "❌ BLE Sniffer NOT found"
    echo "   Expected: Silicon Labs CP210x UART Bridge"
    exit 1
fi
echo ""

echo "📋 Step 2: Check Serial Device"
echo "----------------------------------------------------------------------"
if [ -e "/dev/ttyUSB0" ]; then
    echo "✅ Serial device exists: /dev/ttyUSB0"
    ls -la /dev/ttyUSB0
else
    echo "❌ /dev/ttyUSB0 not found"
    echo "Available serial devices:"
    ls -la /dev/ttyUSB* 2>/dev/null || echo "  None found"
    exit 1
fi
echo ""

echo "📋 Step 3: Check Permissions"
echo "----------------------------------------------------------------------"
if [ -r "/dev/ttyUSB0" ] && [ -w "/dev/ttyUSB0" ]; then
    echo "✅ You have read/write access to /dev/ttyUSB0"
else
    echo "⚠️  Permission issue - You need to be in 'dialout' group"
    echo ""
    echo "Fix with:"
    echo "  sudo usermod -aG dialout \$USER"
    echo "  Then logout and login"
    echo ""
    echo "Or run scripts with sudo"
fi
echo ""

echo "📋 Step 4: Check if pyserial is installed"
echo "----------------------------------------------------------------------"
python3 -c "import serial; print('✅ pyserial installed:', serial.__version__)" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "❌ pyserial not installed"
    echo ""
    echo "Install with:"
    echo "  sudo pip3 install pyserial --break-system-packages"
fi
echo ""

echo "======================================================================"
echo "📊 Summary"
echo "======================================================================"
echo ""
echo "Your Adafruit BLE Sniffer (nRF51822) is detected!"
echo ""
echo "⚠️  IMPORTANT: This is a PACKET CAPTURE device, not a scanner."
echo ""
echo "What it CAN do:"
echo "  ✅ Capture BLE packets for Wireshark"
echo "  ✅ Deep protocol analysis"
echo "  ✅ Perfect for NetPet's /investigate <device> command"
echo ""
echo "What it CANNOT do:"
echo "  ❌ Scan for BLE devices (/ble command)"
echo "  ❌ Show device lists"
echo "  ❌ RSSI tracking"
echo ""
echo "💡 For BLE scanning, you need a regular Bluetooth adapter."
echo "   Any cheap USB Bluetooth 4.0+ dongle will work (~\$10-15)"
echo ""
echo "======================================================================"
echo "🚀 Next: Run the Python test"
echo "======================================================================"
echo ""
echo "Run: sudo python3 test_ble_sniffer.py"
echo ""
