#!/bin/bash
# NetPet WireGuard Setup for Recon Devices
# Creates VPN tunnel back to Commander for secure comms
#
# Usage: ./install_wireguard.sh <device_name> [potato|pizero|scout]
# Run on the device you want to configure

set -e

DEVICE_NAME="${1:-$(hostname)}"
POTATO_ENDPOINT="${POTATO_ENDPOINT:-100.72.32.3:51820}"
WG_DIR="/etc/wireguard"
NETPET_WG_DIR="/opt/netpet/wireguard"

echo "🔐 NetPet WireGuard Setup for: $DEVICE_NAME"

# Install WireGuard
echo "📦 Installing WireGuard..."
if command -v apt-get >/dev/null 2>&1; then
    apt-get update && apt-get install -y wireguard wireguard-tools qrencode
elif command -v pacman >/dev/null 2>&1; then
    pacman -Sy --noconfirm wireguard-tools qrencode
else
    echo "❌ Unknown package manager"
    exit 1
fi

# Create directories
mkdir -p "$WG_DIR" "$NETPET_WG_DIR"
chmod 700 "$WG_DIR" "$NETPET_WG_DIR"

# Generate keys if they don't exist
if [[ ! -f "$WG_DIR/privatekey" ]]; then
    echo "🔑 Generating WireGuard keys..."
    wg genkey | tee "$WG_DIR/privatekey" | wg pubkey > "$WG_DIR/publickey"
    chmod 600 "$WG_DIR/privatekey"
fi

PRIVATE_KEY=$(cat "$WG_DIR/privatekey")
PUBLIC_KEY=$(cat "$WG_DIR/publickey")

# Assign IP based on device
case "$DEVICE_NAME" in
    lepotato|potato|commander)
        WG_IP="10.77.0.1/24"  # Commander is the hub
        IS_SERVER=true
        ;;
    pizero|pi)
        WG_IP="10.77.0.2/32"
        IS_SERVER=false
        ;;
    scout|spud)
        WG_IP="10.77.0.3/32"
        IS_SERVER=false
        ;;
    *)
        # Auto-assign based on last octet of current IP
        LAST_OCTET=$(hostname -I | awk '{print $1}' | cut -d. -f4)
        WG_IP="10.77.0.$((LAST_OCTET % 250 + 4))/32"
        IS_SERVER=false
        ;;
esac

echo "📍 Assigned WireGuard IP: $WG_IP"

# Create config
if [[ "$IS_SERVER" == "true" ]]; then
    # Server config (Commander/Potato)
    cat > "$WG_DIR/wg0.conf" << EOF
[Interface]
Address = $WG_IP
ListenPort = 51820
PrivateKey = $PRIVATE_KEY
PostUp = iptables -A FORWARD -i wg0 -j ACCEPT; iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE
PostDown = iptables -D FORWARD -i wg0 -j ACCEPT; iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE

# Peers will be added here
# [Peer]
# PublicKey = <peer_public_key>
# AllowedIPs = 10.77.0.2/32
EOF
    echo "✅ Server config created"
else
    # Client config (recon devices)
    cat > "$WG_DIR/wg0.conf" << EOF
[Interface]
Address = $WG_IP
PrivateKey = $PRIVATE_KEY
DNS = 10.77.0.1

[Peer]
# Commander (Potato) - update with actual public key
PublicKey = POTATO_PUBLIC_KEY_HERE
Endpoint = $POTATO_ENDPOINT
AllowedIPs = 10.77.0.0/24
PersistentKeepalive = 25
EOF
    echo "✅ Client config created"
    echo ""
    echo "⚠️  IMPORTANT: Update PublicKey in $WG_DIR/wg0.conf with Commander's public key"
fi

chmod 600 "$WG_DIR/wg0.conf"

# Save public key for sharing
echo "$PUBLIC_KEY" > "$NETPET_WG_DIR/${DEVICE_NAME}_pubkey"
echo ""
echo "📋 Your public key (share with other devices):"
echo "$PUBLIC_KEY"

# Enable IP forwarding (for server)
if [[ "$IS_SERVER" == "true" ]]; then
    echo "net.ipv4.ip_forward=1" >> /etc/sysctl.conf
    sysctl -p
fi

# Enable service
systemctl enable wg-quick@wg0
echo ""
echo "✅ WireGuard installed!"
echo "   Start with: systemctl start wg-quick@wg0"
echo "   Check with: wg show"

