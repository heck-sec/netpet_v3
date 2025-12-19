#!/bin/bash
# Fix SSH on new Potato and diagnose network issues

set -e

PASSWORD="0pH@n1m"
POTATO_NEW="192.168.1.201"

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  New Potato SSH & Network Diagnostic                          ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# Check if host is reachable
echo "🔍 Step 1: Checking connectivity..."
if ping -c 1 -W 2 $POTATO_NEW &> /dev/null; then
    echo "✅ Host is reachable via ping"
else
    echo "❌ Host is NOT reachable"
    exit 1
fi

echo ""
echo "🔍 Step 2: Testing SSH with different methods..."

# Try different SSH options
echo "  Trying root@$POTATO_NEW (default port 22)..."
if sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 root@$POTATO_NEW "echo 'SSH OK'" 2>/dev/null; then
    echo "  ✅ SSH works on port 22"
    exit 0
fi

echo "  ❌ Port 22 failed, trying port 2222..."
if sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 -p 2222 root@$POTATO_NEW "echo 'SSH OK'" 2>/dev/null; then
    echo "  ✅ SSH works on port 2222"
    echo ""
    echo "💡 Use: sshpass -p '$PASSWORD' ssh -p 2222 root@$POTATO_NEW"
    exit 0
fi

# Try different users
for user in root admin armbian; do
    echo "  Trying $user@$POTATO_NEW..."
    if sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 $user@$POTATO_NEW "echo 'SSH OK'" 2>/dev/null; then
        echo "  ✅ SSH works as user: $user"
        echo ""
        echo "💡 Use: sshpass -p '$PASSWORD' ssh $user@$POTATO_NEW"
        exit 0
    fi
done

echo ""
echo "❌ SSH connection failed with all methods"
echo ""
echo "🔧 Possible issues:"
echo "   1. SSH service not running"
echo "   2. Firewall blocking SSH"
echo "   3. Wrong password"
echo "   4. SSH keys only (no password auth)"
echo "   5. Network settings crashed (as you mentioned)"
echo ""
echo "📋 Manual steps to fix:"
echo ""
echo "If you have physical access:"
echo "   1. Connect keyboard/monitor to the Potato"
echo "   2. Login as root"
echo "   3. Check SSH: systemctl status ssh"
echo "   4. Start SSH: systemctl start ssh"
echo "   5. Enable SSH: systemctl enable ssh"
echo "   6. Check firewall: ufw status (or iptables -L)"
echo ""
echo "If you can access via serial/USB:"
echo "   1. Connect via serial console"
echo "   2. Follow steps above"
echo ""
echo "Network settings fix (if network crashed):"
echo "   1. Login locally"
echo "   2. Run: armbian-config"
echo "   3. Go to Network -> Interfaces"
echo "   4. Configure eth0 with static IP or DHCP"
echo "   5. Or edit: /etc/network/interfaces"
echo ""
echo "Alternative: Check if it's accessible via Tailscale:"
echo "   tailscale status | grep $POTATO_NEW"

