#!/bin/bash
# Quick setup commands for new Potato after SSH is working
# Run this ON the new Potato itself (via physical access or after SSH works)

set -e

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  Quick Potato Setup - Run this ON the new Potato              ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo "❌ Please run as root: sudo $0"
    exit 1
fi

echo "🔧 Step 1: Starting SSH service..."
systemctl start ssh
systemctl enable ssh
systemctl status ssh --no-pager | head -5
echo "✅ SSH should now be accessible"
echo ""

echo "🔍 Step 2: Checking network..."
echo "Current IP: $(hostname -I | awk '{print $1}')"
ip addr show eth0 | grep "inet " || echo "⚠️  No IP on eth0"
echo ""

echo "🔐 Step 3: Setting root password (if needed)..."
echo "Password should be: 0pH@n1m"
echo "If you need to change it, run: passwd"
echo ""

echo "📋 Step 4: Quick system info..."
echo "Hostname: $(hostname)"
echo "OS: $(cat /etc/os-release | grep PRETTY_NAME | cut -d'\"' -f2)"
echo "Uptime: $(uptime -p 2>/dev/null || uptime | awk '{print $3,$4}' | sed 's/,//')"
echo ""

echo "✅ Basic setup complete!"
echo ""
echo "📋 Next steps:"
echo "   1. From your Mac, try: ssh root@$(hostname -I | awk '{print $1}')"
echo "   2. If that works, run the sync script from your Mac:"
echo "      cd /Users/gravydesignco/Projects/_SYNC/netpet_v3"
echo "      ./scripts/sync_to_new_potato.sh"
echo ""


