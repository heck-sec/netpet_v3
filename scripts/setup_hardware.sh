#!/bin/bash
# NetPet Hardware Setup - Install ALL packages for a production device
# Run once on new device: sudo ./setup_hardware.sh
#
# This makes the device "ready for anything" - no waiting for package installs

set -e
echo "🐾 NetPet Hardware Setup"
echo "========================"

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() { echo -e "${GREEN}[✓]${NC} $1"; }
warn() { echo -e "${YELLOW}[!]${NC} $1"; }

# === APT PACKAGES ===
echo ""
echo "📦 Installing system packages..."

apt-get update -qq

# WiFi/Network tools
apt-get install -y \
    aircrack-ng \
    iw \
    wireless-tools \
    wavemon \
    tcpdump \
    nmap \
    masscan \
    netcat-openbsd \
    2>/dev/null || warn "Some network packages failed"
log "WiFi/Network tools"

# Bluetooth
apt-get install -y \
    bluez \
    bluez-tools \
    bluetooth \
    libbluetooth-dev \
    2>/dev/null || warn "Some BT packages failed"
log "Bluetooth tools"

# USB/Serial
apt-get install -y \
    libusb-1.0-0-dev \
    python3-usb \
    python3-serial \
    usbutils \
    2>/dev/null || warn "Some USB packages failed"
log "USB/Serial tools"

# SDR/RF
apt-get install -y \
    hackrf \
    libhackrf-dev \
    rtl-sdr \
    librtlsdr-dev \
    gnuradio \
    2>/dev/null || warn "Some SDR packages failed (expected on ARM)"
log "SDR tools"

# GPS
apt-get install -y \
    gpsd \
    gpsd-clients \
    python3-gps \
    2>/dev/null || warn "GPS packages failed"
log "GPS tools"

# Packet capture
apt-get install -y \
    wireshark-common \
    tshark \
    2>/dev/null || warn "Wireshark packages failed"
log "Packet capture tools"

# === PYTHON PACKAGES ===
echo ""
echo "🐍 Installing Python packages..."

# Use --break-system-packages for Debian 12+ (PEP 668)
PIP_FLAGS="--break-system-packages"

pip3 install $PIP_FLAGS --upgrade pip 2>/dev/null || true

pip3 install $PIP_FLAGS \
    pyusb \
    pyserial \
    bleak \
    gpsd-py3 \
    scapy \
    2>/dev/null || warn "Some pip packages failed"
log "Core Python packages"

# KillerBee (Zigbee) - may fail on some architectures
pip3 install $PIP_FLAGS killerbee 2>/dev/null || warn "KillerBee failed (may need manual install)"

# RFcat (YardStick One)
pip3 install $PIP_FLAGS rfcat 2>/dev/null || warn "RFcat failed (may need manual install)"

# === UDEV RULES ===
echo ""
echo "🔌 Installing udev rules..."

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$SCRIPT_DIR/udev/99-netpet.rules" ]; then
    cp "$SCRIPT_DIR/udev/99-netpet.rules" /etc/udev/rules.d/
    udevadm control --reload-rules
    udevadm trigger
    log "udev rules installed"
else
    warn "udev rules not found at $SCRIPT_DIR/udev/99-netpet.rules"
fi

# Make device_connected.sh executable
chmod +x "$SCRIPT_DIR/device_connected.sh" 2>/dev/null || true

# === PERMISSIONS ===
echo ""
echo "🔐 Setting permissions..."

# Add user to required groups
for group in dialout bluetooth plugdev netdev; do
    usermod -aG $group root 2>/dev/null || true
done
log "User groups configured"

# === VERIFY ===
echo ""
echo "✅ Setup Complete!"
echo ""
echo "Installed capabilities:"
which airmon-ng >/dev/null 2>&1 && echo "  ✓ WiFi monitor mode (aircrack-ng)"
which hcitool >/dev/null 2>&1 && echo "  ✓ Bluetooth (bluez)"
which zbid >/dev/null 2>&1 && echo "  ✓ Zigbee (KillerBee)" || echo "  ✗ Zigbee (install manually)"
which rfcat >/dev/null 2>&1 && echo "  ✓ Sub-GHz RF (rfcat)" || echo "  ✗ Sub-GHz (install manually)"
which hackrf_info >/dev/null 2>&1 && echo "  ✓ SDR (hackrf)"
which gpsd >/dev/null 2>&1 && echo "  ✓ GPS (gpsd)"
which tshark >/dev/null 2>&1 && echo "  ✓ Packet capture (tshark)"
echo ""
echo "Plug in hardware - it will auto-register! 🎉"

