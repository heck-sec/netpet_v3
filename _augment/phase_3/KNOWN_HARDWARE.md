# NetPet Known Hardware Catalog 🔧

Verified devices that work with NetPet. Include required packages for each.

---

## 🛰️ GPS Dongles

### u-blox 7 GPS/GNSS Receiver
- **USB ID:** `1546:01a7`
- **Device:** `/dev/ttyACM*`
- **Module:** `core/gps_module.py`
- **Packages:** None (uses pyserial, already installed)
- **Notes:** Outputs NMEA sentences, needs clear sky for fix

```bash
# Detection
lsusb | grep -i "u-blox\|gps"
ls /dev/ttyACM*
```

---

## 📡 WiFi Adapters

### TP-Link AX1800 WiFi 6 (RTL8852AU) ⭐ VERIFIED
- **USB ID:** `2357:0141`
- **Chipset:** RTL8852AU
- **Monitor Mode:** ✅ Yes
- **Injection:** ✅ Yes
- **Bands:** 2.4GHz + 5GHz + WiFi 6
- **Driver:** Compile from [lwfinger/rtl8852au](https://github.com/lwfinger/rtl8852au)
- **Notes:** Best WiFi 6 adapter for Linux. Must recompile after kernel updates.

```bash
# Installation
cd /opt && git clone https://github.com/lwfinger/rtl8852au.git
cd rtl8852au && make -j2 && make install && depmod -a && modprobe 8852au
```

### Panda PAU09 (MediaTek MT7610U) ⭐ VERIFIED
- **USB ID:** `0e8d:7610`
- **Chipset:** MT7610U
- **Monitor Mode:** ✅ Yes
- **Injection:** ✅ Yes
- **Bands:** 2.4GHz + 5GHz
- **Driver:** `mt76x0u` (kernel built-in)
- **Packages:** `apt install firmware-misc-nonfree`
- **Notes:** Excellent dual-band adapter, just needs firmware package

### Ralink RT5370 ⭐ VERIFIED
- **USB ID:** `148f:5370`
- **Chipset:** RT5370
- **Monitor Mode:** ✅ Yes
- **Injection:** ✅ Yes (limited)
- **Bands:** 2.4GHz only
- **Driver:** `rt2800usb` (kernel built-in)
- **Packages:** `apt install firmware-misc-nonfree`
- **Notes:** Cheap, reliable 2.4GHz adapter

### Realtek RTL8812AU (Alfa AWUS036ACH)
- **USB ID:** `0bda:8812`
- **Chipset:** RTL8812AU
- **Monitor Mode:** ✅ Yes
- **Injection:** ✅ Yes
- **Packages:** `apt install realtek-rtl88xxau-dkms` or build from [aircrack-ng/rtl8812au](https://github.com/aircrack-ng/rtl8812au)
- **Notes:** Best for 5GHz, works great with aircrack-ng

### Realtek RTL8188EUS
- **USB ID:** `0bda:8179`
- **Monitor Mode:** ✅ Yes
- **Injection:** ✅ Yes (limited)
- **Packages:** Built-in driver usually works
- **Notes:** 2.4GHz only, cheap and reliable

### Atheros AR9271 (Alfa AWUS036NHA)
- **USB ID:** `0cf3:9271`
- **Monitor Mode:** ✅ Yes
- **Injection:** ✅ Yes
- **Packages:** `apt install firmware-atheros`
- **Notes:** Gold standard for 2.4GHz attacks

---

## 📶 Bluetooth Adapters

### TP-Link UB500 Bluetooth 5.0
- **USB ID:** `2357:0604`
- **Interface:** `hci0`
- **BLE:** ✅ Yes
- **Packages:** Built-in kernel support
- **Notes:** Good range, works with bleak/bluez for scanning

### Built-in Raspberry Pi Bluetooth
- **Interface:** `hci0`
- **BLE:** ✅ Yes
- **Packages:** `apt install bluez bluetooth`
- **Notes:** Works for scanning, limited range

---

## 🔵 BLE Sniffers

### Adafruit Bluefruit LE Sniffer (nRF51822)
- **USB ID:** `10c4:ea60` (Silicon Labs CP210x)
- **Device:** `/dev/ttyUSB0`
- **Baud Rate:** 460800
- **Module:** `scripts/test_ble_sniffer.py`
- **Packages:** pyserial (already installed)
- **Capabilities:** Packet capture, forensic analysis, Wireshark export
- **Notes:** CANNOT scan for devices (use hci0 for that), streams raw BLE packets continuously. Perfect for `/investigate` command. Tested: 967 packets in 10 seconds!

```bash
# Detection
lsusb | grep -i "CP210x\|10c4"
ls /dev/ttyUSB*

# Quick test
python3 /opt/netpet/scripts/test_ble_sniffer.py
```

---

## 🔌 RF/SDR Devices

### YARD Stick One (Great Scott Gadgets) ⭐ VERIFIED
- **USB ID:** `1d50:605b`
- **Frequencies:** 300-928 MHz (315/433/868/915)
- **Library:** `rfcat`
- **Capabilities:** TX/RX, replay attacks, jamming
- **Notes:** Best USB RF transceiver for research

```bash
# Installation
pip3 install --break-system-packages rfcat

# Test
python3 -c "import rflib; d = rflib.RfCat(); d.setFreq(315000000); print('YS1 OK')"
```

### Flipper Zero
- **Connection:** USB Serial
- **Protocols:** SubGHz, RFID, NFC, IR
- **Module:** Planned (`core/flipper_handler.py`)
- **Notes:** External device, coordinate via serial

### Bruce (LilyGo T-Embed CC1101)
- **Connection:** USB Serial
- **Protocols:** SubGHz (315/433/868/915 MHz)
- **Module:** Planned (`core/bruce_handler.py`)
- **Notes:** WiFi + SubGHz combo

### CC2531 Zigbee Dongle (HiLetgo)
- **USB ID:** `0451:16ae` (Texas Instruments)
- **Protocol:** Zigbee IEEE 802.15.4
- **Channels:** 11-26 (2.4 GHz)
- **Packages:** KillerBee (installed from GitHub source)
- **Tools:** zbdump, zbstumbler, zbwireshark
- **Module:** `core/protocol_handlers/zigbee_handler.py`
- **Notes:** Sniff Zigbee traffic, security research

```bash
# Detection
lsusb | grep -i "0451:16ae\|CC2531"
zbid  # List KillerBee devices
```

### HomeSeer Z-Wave Plus (QinHeng CH340)
- **USB ID:** `1a86:55d4` (QinHeng Electronics)
- **Serial ID:** `usb-1a86_USB_Single_Serial_*`
- **Device:** `/dev/ttyACM0`
- **Protocol:** Z-Wave (908.42 MHz US / 868.42 MHz EU)
- **Firmware:** Z-Wave 7.23
- **Baud Rate:** 115200
- **Module:** `core/protocol_handlers/zwave_handler.py`
- **Packages:** pyserial (already installed)
- **Notes:** Full Z-Wave Serial API support, responds to GET_VERSION

```bash
# Detection
lsusb | grep "1a86:55d4"
ls /dev/serial/by-id/ | grep "1a86_USB_Single_Serial"
```

---

## 🖥️ NetPet Nodes

### Le Potato (Libre Computer AML-S905X-CC)
- **Role:** Master node
- **IP:** 100.72.32.3 (Tailscale)
- **SSH:** `root@100.72.32.3`
- **Services:** Telegram bot, n8n, scanners
- **Hardware:** 2GB RAM, quad-core

### Raspberry Pi Zero W
- **Role:** Mobile/scout node
- **IP:** 100.117.227.81 (Tailscale)
- **SSH:** `phenomenaut@100.117.227.81`
- **Services:** Scanner, Pi-hole
- **Hardware:** 512MB RAM, single-core

---

## 🔜 Planned Hardware

### Yardstick One
- **Protocol:** SubGHz (300-928 MHz)
- **Use:** RF jamming, replay attacks
- **Status:** User plans to buy

### Seeed XIAO Camera
- **Use:** Auto-capture unauthorized devices
- **Status:** Planned for Phase III

### USB Army Knife (LilyGo T-Dongle)
- **Use:** BadUSB, WiFi
- **Status:** User has, not integrated

---

## 📦 Package Summary

All packages needed for known hardware:
```bash
# Core (already installed)
apt install python3-serial bluez bluetooth

# WiFi adapters (as needed)
apt install realtek-rtl88xxau-dkms firmware-atheros

# SDR/RF (future)
apt install python3-zigbee
```

---

## ➕ Adding New Hardware

1. Get USB ID: `lsusb`
2. Check dmesg: `dmesg | tail -20`
3. Find device path: `ls /dev/tty*`
4. Create handler module in `core/`
5. Add to this catalog
6. Test with `/hardware scan` (future command)

