#!/bin/bash
# NetPet Emergency Hotspot

SSID="NetPet"
PASSWORD="netpet420"
INTERFACE="wlxa047d7305c4b"  # Use first adapter

# Stop conflicting services
sudo systemctl stop hostapd 2>/dev/null
sudo systemctl stop dnsmasq 2>/dev/null
sudo pkill hostapd
sudo pkill dnsmasq

# Bring interface up
sudo ip link set $INTERFACE up

# Configure static IP
sudo ip addr flush dev $INTERFACE
sudo ip addr add 192.168.42.1/24 dev $INTERFACE

# Configure dnsmasq
cat > /tmp/dnsmasq-hotspot.conf << EOF
interface=$INTERFACE
bind-interfaces
dhcp-range=192.168.42.10,192.168.42.50,12h
port=0
EOF

# Configure hostapd
cat > /tmp/hostapd-hotspot.conf << EOF
interface=$INTERFACE
driver=nl80211
ssid=$SSID
hw_mode=g
channel=6
wpa=2
wpa_passphrase=$PASSWORD
wpa_key_mgmt=WPA-PSK
rsn_pairwise=CCMP
EOF

# Start services
sudo dnsmasq -C /tmp/dnsmasq-hotspot.conf
sudo hostapd /tmp/hostapd-hotspot.conf -B

if [ $? -eq 0 ]; then
    echo "✅ Hotspot '$SSID' active on $INTERFACE"
    echo "📱 Password: $PASSWORD"
    echo "🌐 Access: http://192.168.42.1:5678"
else
    echo "❌ Failed to start hotspot"
fi
