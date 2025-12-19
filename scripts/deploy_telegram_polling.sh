#!/bin/bash
# Deploy NetPet Telegram Polling Daemon
# This replaces the n8n webhook approach with a simple polling daemon

set -e

echo "🤖 NetPet Telegram Polling Daemon Deployment"
echo "============================================="
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo -e "${RED}❌ Please run as root: sudo $0${NC}"
    exit 1
fi

# Check for required files
if [ ! -f "telegram_polling_daemon.py" ]; then
    echo -e "${RED}❌ telegram_polling_daemon.py not found${NC}"
    echo "   Run this script from the _sync directory"
    exit 1
fi

# Step 1: Check environment variables
echo "Step 1: Checking environment variables..."
if [ -z "$TELEGRAM_BOT_TOKEN" ]; then
    echo -e "${YELLOW}⚠️  TELEGRAM_BOT_TOKEN not set${NC}"
    echo ""
    read -p "Enter your Telegram Bot Token: " BOT_TOKEN
    
    if [ -z "$BOT_TOKEN" ]; then
        echo -e "${RED}❌ Token cannot be empty${NC}"
        exit 1
    fi
    
    # Add to /etc/environment
    if ! grep -q "TELEGRAM_BOT_TOKEN" /etc/environment; then
        echo "TELEGRAM_BOT_TOKEN=\"$BOT_TOKEN\"" >> /etc/environment
        export TELEGRAM_BOT_TOKEN="$BOT_TOKEN"
        echo -e "${GREEN}✅ Added TELEGRAM_BOT_TOKEN to /etc/environment${NC}"
    fi
else
    echo -e "${GREEN}✅ TELEGRAM_BOT_TOKEN is set${NC}"
fi

if [ -z "$TELEGRAM_CHAT_ID" ]; then
    echo -e "${YELLOW}⚠️  TELEGRAM_CHAT_ID not set${NC}"
    echo ""
    read -p "Enter your Telegram Chat ID: " CHAT_ID
    
    if [ -z "$CHAT_ID" ]; then
        echo -e "${RED}❌ Chat ID cannot be empty${NC}"
        exit 1
    fi
    
    # Add to /etc/environment
    if ! grep -q "TELEGRAM_CHAT_ID" /etc/environment; then
        echo "TELEGRAM_CHAT_ID=\"$CHAT_ID\"" >> /etc/environment
        export TELEGRAM_CHAT_ID="$CHAT_ID"
        echo -e "${GREEN}✅ Added TELEGRAM_CHAT_ID to /etc/environment${NC}"
    fi
else
    echo -e "${GREEN}✅ TELEGRAM_CHAT_ID is set${NC}"
fi
echo ""

# Step 2: Create directories
echo "Step 2: Creating directories..."
mkdir -p /opt/netpet/scripts
mkdir -p /opt/netpet/logs
mkdir -p /opt/netpet/data
echo -e "${GREEN}✅ Directories created${NC}"
echo ""

# Step 3: Copy files
echo "Step 3: Copying files..."

# Copy polling daemon
cp telegram_polling_daemon.py /opt/netpet/scripts/
chmod +x /opt/netpet/scripts/telegram_polling_daemon.py
echo -e "${GREEN}✅ Copied telegram_polling_daemon.py${NC}"

# Copy telegram_bot.py if it exists
if [ -f "telegram_bot.py" ]; then
    cp telegram_bot.py /opt/netpet/scripts/
    chmod +x /opt/netpet/scripts/telegram_bot.py
    echo -e "${GREEN}✅ Copied telegram_bot.py${NC}"
else
    echo -e "${YELLOW}⚠️  telegram_bot.py not found in current directory${NC}"
fi

# Copy systemd service
cp netpet-telegram.service /etc/systemd/system/
echo -e "${GREEN}✅ Copied systemd service${NC}"
echo ""

# Step 4: Update systemd service with actual credentials
echo "Step 4: Updating systemd service..."
sed -i "s|YOUR_TOKEN_HERE|$TELEGRAM_BOT_TOKEN|g" /etc/systemd/system/netpet-telegram.service
sed -i "s|YOUR_CHAT_ID_HERE|$TELEGRAM_CHAT_ID|g" /etc/systemd/system/netpet-telegram.service
echo -e "${GREEN}✅ Service file updated${NC}"
echo ""

# Step 5: Reload systemd
echo "Step 5: Reloading systemd..."
systemctl daemon-reload
echo -e "${GREEN}✅ Systemd reloaded${NC}"
echo ""

# Step 6: Test the script
echo "Step 6: Testing Telegram connection..."
source /etc/environment
python3 /opt/netpet/scripts/telegram_bot.py "/help" 2>&1
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✅ Test message sent! Check your Telegram.${NC}"
else
    echo -e "${RED}❌ Test failed. Check your credentials.${NC}"
    exit 1
fi
echo ""

# Step 7: Enable and start service
echo "Step 7: Starting Telegram polling daemon..."
systemctl enable netpet-telegram
systemctl restart netpet-telegram

# Wait a moment for service to start
sleep 2

# Check status
if systemctl is-active --quiet netpet-telegram; then
    echo -e "${GREEN}✅ Telegram polling daemon is running!${NC}"
else
    echo -e "${RED}❌ Service failed to start${NC}"
    echo "   Check logs: journalctl -u netpet-telegram -f"
    exit 1
fi
echo ""

# Step 8: Show status
echo "============================================="
echo "📊 Deployment Summary"
echo "============================================="
echo ""
echo "Service Status:"
systemctl status netpet-telegram --no-pager | head -10
echo ""
echo "Recent Logs:"
journalctl -u netpet-telegram -n 10 --no-pager
echo ""
echo "============================================="
echo "✅ Deployment Complete!"
echo "============================================="
echo ""
echo "Your Telegram bot is now running in polling mode."
echo "No HTTPS or webhooks required!"
echo ""
echo "Useful commands:"
echo "  sudo systemctl status netpet-telegram    # Check status"
echo "  sudo systemctl restart netpet-telegram   # Restart service"
echo "  sudo systemctl stop netpet-telegram      # Stop service"
echo "  sudo journalctl -u netpet-telegram -f    # View live logs"
echo ""
echo "Test your bot by sending these commands in Telegram:"
echo "  /help"
echo "  /devices"
echo "  /scan"
echo ""
echo "Log files:"
echo "  /opt/netpet/logs/telegram_polling.log"
echo ""
