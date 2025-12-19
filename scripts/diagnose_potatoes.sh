#!/bin/bash
# NetPet Potato Diagnostic & Setup Helper
# Checks connectivity and helps set up new Potato

set -e

PASSWORD="0pH@n1m"
POTATO_OLD="192.168.1.203"
POTATO_NEW="192.168.1.201"

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  NetPet Potato Diagnostic & Setup Helper                      ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# Check sshpass
if ! command -v sshpass &> /dev/null; then
    echo "❌ sshpass not found. Install with: brew install hudochenkov/sshpass/sshpass"
    exit 1
fi

echo "🔍 Checking connectivity to both Potatoes..."
echo ""

# Function to check a host
check_host() {
    local host=$1
    local name=$2
    
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "📡 Checking $name ($host)..."
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    
    # Ping test
    if ping -c 1 -W 2 $host &> /dev/null; then
        echo "✅ Host is reachable"
    else
        echo "❌ Host is NOT reachable (ping failed)"
        return 1
    fi
    
    # SSH test
    if sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no -o ConnectTimeout=5 root@$host "echo 'SSH OK'" 2>/dev/null; then
        echo "✅ SSH connection works"
        
        # Get system info
        echo ""
        echo "📊 System Information:"
        sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "
            echo \"  Hostname: \$(hostname)\"
            echo \"  OS: \$(cat /etc/os-release | grep PRETTY_NAME | cut -d'\"' -f2 2>/dev/null || echo 'Unknown')\"
            echo \"  IP: \$(hostname -I | awk '{print \$1}')\"
            echo \"  Uptime: \$(uptime -p 2>/dev/null || uptime | awk '{print \$3,\$4}' | sed 's/,//')\"
            echo \"  Load: \$(uptime | awk -F'load average:' '{print \$2}')\"
        " 2>/dev/null || echo "  ⚠️  Could not get system info"
        
        # Check if NetPet is installed
        echo ""
        echo "🔍 NetPet Installation Check:"
        if sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "test -d /opt/netpet" 2>/dev/null; then
            echo "  ✅ /opt/netpet directory exists"
            
            # Check key files
            sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "
                echo \"  Checking key files:\"
                [ -f /opt/netpet/scripts/telegram_bot.py ] && echo \"    ✅ telegram_bot.py\" || echo \"    ❌ telegram_bot.py missing\"
                [ -f /opt/netpet/db/grimoire.db ] && echo \"    ✅ grimoire.db\" || echo \"    ❌ grimoire.db missing\"
                [ -d /opt/netpet/core ] && echo \"    ✅ core/ directory\" || echo \"    ❌ core/ missing\"
                [ -d /opt/netpet/scripts ] && echo \"    ✅ scripts/ directory\" || echo \"    ❌ scripts/ missing\"
            " 2>/dev/null
            
            # Check services
            echo ""
            echo "🔧 Systemd Services:"
            sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "
                systemctl list-units --type=service | grep netpet | head -10 || echo '  No netpet services found'
            " 2>/dev/null
            
            # Check Docker
            echo ""
            echo "🐳 Docker Containers:"
            if sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "command -v docker &> /dev/null" 2>/dev/null; then
                sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "
                    docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}' | head -10 || echo '  No containers running'
                " 2>/dev/null
            else
                echo "  ⚠️  Docker not installed"
            fi
            
        else
            echo "  ❌ NetPet NOT installed (/opt/netpet missing)"
        fi
        
        # Check network interfaces
        echo ""
        echo "🌐 Network Interfaces:"
        sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "
            ip -4 addr show | grep -E '^[0-9]+:|inet ' | grep -v '127.0.0.1' | head -10
        " 2>/dev/null || echo "  ⚠️  Could not get network info"
        
        # Check Tailscale
        echo ""
        echo "🔗 Tailscale Status:"
        if sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "command -v tailscale &> /dev/null" 2>/dev/null; then
            sshpass -p "$PASSWORD" ssh -o StrictHostKeyChecking=no root@$host "
                tailscale status 2>/dev/null | head -5 || echo '  ⚠️  Tailscale not connected'
            " 2>/dev/null
        else
            echo "  ⚠️  Tailscale not installed"
        fi
        
        return 0
    else
        echo "❌ SSH connection failed"
        return 1
    fi
}

# Check both hosts
OLD_OK=false
NEW_OK=false

if check_host "$POTATO_OLD" "Potato #1 (Old/Working)"; then
    OLD_OK=true
fi

echo ""
echo ""

if check_host "$POTATO_NEW" "Potato #2 (New/Armbian)"; then
    NEW_OK=true
fi

echo ""
echo "╔════════════════════════════════════════════════════════════════╗"
echo "║  Summary                                                         ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

if [ "$OLD_OK" = true ]; then
    echo "✅ Potato #1 ($POTATO_OLD) - ACCESSIBLE"
    echo "   This appears to be your working Potato with full NetPet install"
else
    echo "❌ Potato #1 ($POTATO_OLD) - NOT ACCESSIBLE"
fi

if [ "$NEW_OK" = true ]; then
    echo "✅ Potato #2 ($POTATO_NEW) - ACCESSIBLE"
    echo "   This is your new Potato on Armbian"
else
    echo "❌ Potato #2 ($POTATO_NEW) - NOT ACCESSIBLE"
fi

echo ""
echo "📋 Next Steps:"
echo ""

if [ "$NEW_OK" = true ]; then
    echo "To set up the new Potato, you can:"
    echo ""
    echo "1. Copy NetPet from working Potato:"
    echo "   ./scripts/sync_to_new_potato.sh"
    echo ""
    echo "2. Or deploy from local project:"
    echo "   ./scripts/deploy_to_potato.sh $POTATO_NEW"
    echo ""
    echo "3. Fix network settings (if needed):"
    echo "   sshpass -p '$PASSWORD' ssh root@$POTATO_NEW"
    echo "   # Then edit /etc/network/interfaces or use armbian-config"
fi

if [ "$OLD_OK" = true ] && [ "$NEW_OK" = true ]; then
    echo ""
    echo "💡 Both Potatoes are accessible!"
    echo "   You can sync data from $POTATO_OLD to $POTATO_NEW"
fi

echo ""

