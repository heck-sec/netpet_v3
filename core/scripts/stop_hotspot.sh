#!/bin/bash
# Stop NetPet Hotspot

sudo pkill hostapd
sudo pkill dnsmasq
sudo ip addr flush dev wlxa047d7305c4b
sudo ip link set wlxa047d7305c4b down

echo "✅ Hotspot stopped"
