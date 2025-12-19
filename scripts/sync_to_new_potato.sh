#!/bin/bash
# Sync NetPet from working Potato to new Potato

set -e

PASSWORD="0pH@n1m"
POTATO_OLD="192.168.1.203"
POTATO_NEW="192.168.1.201"

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  NetPet Sync: Working Potato → New Potato                     ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# Check connectivity to both
echo "🔍 Checking connectivity..."
if ! ping -c 1 -W 2 $POTATO_OLD &> /dev/null; then
    echo "❌ Cannot reach working Potato ($POTATO_OLD)"
    exit 1
fi

if ! ping -c 1 -W 2 $POTATO_NEW &> /dev/null; then
    echo "❌ Cannot reach new Potato ($POTATO_NEW)"
    exit 1
fi

# Test SSH to both
echo "🔐 Testing SSH connections..."
if ! sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 root@$POTATO_OLD "echo 'OK'" &>/dev/null; then
    echo "❌ Cannot SSH to working Potato"
    exit 1
fi

if ! sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 root@$POTATO_NEW "echo 'OK'" &>/dev/null; then
    echo "❌ Cannot SSH to new Potato"
    echo ""
    echo "💡 Run ./scripts/fix_new_potato_ssh.sh first to fix SSH"
    exit 1
fi

echo "✅ Both Potatoes accessible"
echo ""

# Confirm
read -p "⚠️  This will copy NetPet from $POTATO_OLD to $POTATO_NEW. Continue? (y/N) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Cancelled."
    exit 1
fi

echo ""
echo "📦 Step 1: Creating backup on new Potato..."
sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$POTATO_NEW "
    if [ -d /opt/netpet ]; then
        echo '  Backing up existing /opt/netpet...'
        mv /opt/netpet /opt/netpet.backup.\$(date +%Y%m%d_%H%M%S)
    fi
    mkdir -p /opt/netpet
" || echo "  ⚠️  Backup step had issues (continuing...)"

echo ""
echo "📤 Step 2: Copying NetPet files..."
echo "  This may take a while..."

# Create tar on source, stream to destination
sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$POTATO_OLD "
    cd /opt
    tar czf - netpet/ --exclude='netpet/data/captures/*' \
                     --exclude='netpet/data/library_backup/*' \
                     --exclude='netpet/logs/*.log' \
                     --exclude='netpet/__pycache__' \
                     --exclude='netpet/**/__pycache__' \
                     --exclude='netpet/.git' \
                     --exclude='netpet/venv' \
                     --exclude='netpet/*.pyc' \
                     --exclude='netpet/**/*.pyc'
" | sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$POTATO_NEW "
    cd /opt
    tar xzf -
"

echo "✅ Files copied"
echo ""

echo "🔧 Step 3: Setting up on new Potato..."
sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$POTATO_NEW "
    cd /opt/netpet
    
    # Fix permissions
    chown -R root:root /opt/netpet
    find /opt/netpet -type d -exec chmod 755 {} \;
    find /opt/netpet -type f -exec chmod 644 {} \;
    find /opt/netpet/scripts -type f -name '*.py' -exec chmod +x {} \;
    find /opt/netpet/scripts -type f -name '*.sh' -exec chmod +x {} \;
    
    # Create necessary directories
    mkdir -p /opt/netpet/logs
    mkdir -p /opt/netpet/data/captures
    mkdir -p /opt/netpet/data/library
    mkdir -p /opt/netpet/cache
    
    # Check Python
    if ! command -v python3 &> /dev/null; then
        echo '  ⚠️  Python3 not found, installing...'
        apt-get update && apt-get install -y python3 python3-pip
    fi
    
    # Install dependencies if requirements.txt exists
    if [ -f /opt/netpet/requirements.txt ]; then
        echo '  Installing Python dependencies...'
        pip3 install -r /opt/netpet/requirements.txt --quiet
    fi
"

echo "✅ Setup complete"
echo ""

echo "🔍 Step 4: Verifying installation..."
sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$POTATO_NEW "
    echo 'Checking key files:'
    [ -f /opt/netpet/scripts/telegram_bot.py ] && echo '  ✅ telegram_bot.py' || echo '  ❌ telegram_bot.py'
    [ -f /opt/netpet/db/grimoire.db ] && echo '  ✅ grimoire.db' || echo '  ❌ grimoire.db'
    [ -d /opt/netpet/core ] && echo '  ✅ core/' || echo '  ❌ core/'
    [ -d /opt/netpet/scripts ] && echo '  ✅ scripts/' || echo '  ❌ scripts/'
"

echo ""
echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  Sync Complete!                                                 ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""
echo "📋 Next steps:"
echo ""
echo "1. Install systemd services (if needed):"
echo "   sshpass -p '$PASSWORD' ssh root@$POTATO_NEW"
echo "   cd /opt/netpet/services"
echo "   # Copy service files to /etc/systemd/system/"
echo ""
echo "2. Configure network (if needed):"
echo "   sshpass -p '$PASSWORD' ssh root@$POTATO_NEW"
echo "   armbian-config  # Or edit /etc/network/interfaces"
echo ""
echo "3. Set up Tailscale (if needed):"
echo "   sshpass -p '$PASSWORD' ssh root@$POTATO_NEW"
echo "   tailscale up"
echo ""
echo "4. Start services:"
echo "   sshpass -p '$PASSWORD' ssh root@$POTATO_NEW 'systemctl daemon-reload'"
echo "   sshpass -p '$PASSWORD' ssh root@$POTATO_NEW 'systemctl enable netpet-telegram'"
echo "   sshpass -p '$PASSWORD' ssh root@$POTATO_NEW 'systemctl start netpet-telegram'"
echo ""

