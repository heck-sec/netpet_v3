# NetPet Hardware Driver Installation Guide 🔧

**Last Updated:** 2025-12-13
**Purpose:** One-stop guide for installing drivers on new NetPet devices

---

## 🚀 Quick Setup Script

For new Potatoes, run this to install ALL drivers:

```bash
# SSH into the new device first, then:
curl -sL https://raw.githubusercontent.com/yourrepo/netpet/main/deploy/install_all_drivers.sh | bash
# Or if files are already on device:
/opt/netpet/deploy/install_all_drivers.sh
```

---

## 📦 Base Requirements (All Devices)

```bash
# Update and install essentials
apt-get update
apt-get install -y \
  build-essential \
  dkms \
  git \
  linux-headers-current-meson64 \
  firmware-misc-nonfree \
  python3-pip \
  python3-serial \
  bluez \
  bluetooth
```

---

## 📡 WiFi Adapters

### Panda PAU09 (MediaTek MT7610U) - 5GHz ✅
| Property | Value |
|----------|-------|
| USB ID | `0e8d:7610` |
| Driver | `mt76x0u` (kernel built-in) |
| Firmware | `firmware-misc-nonfree` |
| Bands | 2.4GHz + 5GHz |
| Monitor Mode | ✅ Yes |

```bash
apt-get install -y firmware-misc-nonfree
# If interface doesn't appear after plug:
rmmod mt76x0u && modprobe mt76x0u
```

### Ralink RT5370 - 2.4GHz Only
| Property | Value |
|----------|-------|
| USB ID | `148f:5370` |
| Driver | `rt2800usb` (kernel built-in) |
| Firmware | `firmware-misc-nonfree` |
| Bands | 2.4GHz only |
| Monitor Mode | ✅ Yes |

```bash
apt-get install -y firmware-misc-nonfree
```

### TP-Link AX1800 WiFi 6 (RTL8852AU) - 5GHz + WiFi 6 ✅
| Property | Value |
|----------|-------|
| USB ID | `2357:0141` |
| Driver | `8852au` (must compile) |
| Bands | 2.4GHz + 5GHz + WiFi 6 |
| Monitor Mode | ✅ Yes |

**⚠️ Requires kernel headers and compilation:**

```bash
# Install build dependencies
apt-get install -y dkms git build-essential linux-headers-current-meson64

# Clone and build driver
cd /opt
git clone https://github.com/lwfinger/rtl8852au.git
cd rtl8852au
make -j2
make install
depmod -a
modprobe 8852au

# Verify
ip link show | grep wl
```

**Note:** Driver must be recompiled after kernel updates!

---

## 🔵 Bluetooth Adapters

### TP-Link UB500 Bluetooth 5.0
| Property | Value |
|----------|-------|
| USB ID | `2357:0604` |
| Driver | Kernel built-in |
| Interface | `hci0` |

```bash
apt-get install -y bluez bluetooth
systemctl enable bluetooth
systemctl start bluetooth
hciconfig hci0 up
```

---

## 📻 RF Devices

### YARD Stick One (Great Scott Gadgets)
| Property | Value |
|----------|-------|
| USB ID | `1d50:605b` |
| Library | `rfcat` |
| Frequencies | 300-928 MHz |

```bash
pip3 install --break-system-packages rfcat

# Test
python3 -c "import rflib; d = rflib.RfCat(); print('YS1 OK'); d.setModeIDLE()"
```

### CC2531 Zigbee Dongle
| Property | Value |
|----------|-------|
| USB ID | `0451:16ae` |
| Protocol | Zigbee IEEE 802.15.4 |
| Library | KillerBee |

```bash
# Install KillerBee
pip3 install --break-system-packages pyusb
cd /opt
git clone https://github.com/riverloopsec/killerbee.git
cd killerbee
pip3 install --break-system-packages .

# Test
zbid
```

---

## 🔗 Serial Devices

### Meshtastic (CP210x / CH340)
| Property | Value |
|----------|-------|
| USB ID | `10c4:ea60` (CP210x) or `1a86:7523` (CH340) |
| Device | `/dev/ttyUSB0` |
| Library | `meshtastic` |

```bash
pip3 install --break-system-packages meshtastic

# Test
meshtastic --port /dev/ttyUSB0 --info
```

---

## 🖥️ Device-Specific Notes

### Le Potato (meson64)
- Kernel: `6.12.58-current-meson64`
- Headers: `linux-headers-current-meson64`
- After kernel upgrade: **reboot required**, then recompile drivers

### Raspberry Pi Zero
- Limited RAM - avoid heavy compilation
- Pre-compile drivers on Potato, copy `.ko` files

---

## 🔍 Verification Commands

```bash
# List all USB devices
lsusb | grep -v "root hub"

# Check WiFi interfaces
ip link show | grep wl

# Check Bluetooth
hciconfig -a

# Check serial ports
ls -la /dev/ttyUSB* /dev/ttyACM* 2>/dev/null

# Check loaded modules
lsmod | grep -E "mt76|rt28|8852|btusb"
```

---

## 🔄 After Kernel Upgrade

If kernel upgrades, drivers compiled from source (like 8852au) need recompilation:

```bash
# Check current kernel
uname -r

# Reinstall headers for new kernel
apt-get install -y linux-headers-current-meson64

# Recompile RTL8852AU
cd /opt/rtl8852au
make clean
make -j2
make install
depmod -a
modprobe 8852au
```

---

## 📋 Hardware Signatures for NetPet

Add to `wifi_handler.py` WIFI_ADAPTER_SIGNATURES:

```python
WIFI_ADAPTER_SIGNATURES = {
    "0e8d:7610": {"name": "Panda PAU09", "chipset": "MT7610U", "bands": ["2.4GHz", "5GHz"], "monitor": True},
    "148f:5370": {"name": "Ralink RT5370", "chipset": "RT5370", "bands": ["2.4GHz"], "monitor": True},
    "2357:0141": {"name": "TP-Link AX1800", "chipset": "RTL8852AU", "bands": ["2.4GHz", "5GHz", "WiFi6"], "monitor": True},
    "0bda:8812": {"name": "Alfa AWUS036ACH", "chipset": "RTL8812AU", "bands": ["2.4GHz", "5GHz"], "monitor": True},
}
```

