#!/bin/bash
# HeckSec Startup Script
# Launches the entire HeckSec system from USB

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DB_PATH="$USB_ROOT/data/hecksec.db"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
MAGENTA='\033[0;35m'
CYAN='\033[0;36m'
NC='\033[0m'

clear

echo -e "${MAGENTA}"
cat << "EOF"
╔════════════════════════════════════════════════════════════╗
║                                                            ║
║   ██╗  ██╗███████╗ ██████╗██╗  ██╗███████╗███████╗ ██████╗ ║
║   ██║  ██║██╔════╝██╔════╝██║ ██╔╝██╔════╝██╔════╝██╔════╝ ║
║   ███████║█████╗  ██║     █████╔╝ ███████╗█████╗  ██║      ║
║   ██╔══██║██╔══╝  ██║     ██╔═██╗ ╚════██║██╔══╝  ██║      ║
║   ██║  ██║███████╗╚██████╗██║  ██╗███████║███████╗╚██████╗ ║
║   ╚═╝  ╚═╝╚══════╝ ╚═════╝╚═╝  ╚═╝╚══════╝╚══════╝ ╚═════╝ ║
║                                                            ║
║         Portable Security Toolkit & Vault System           ║
║                                                            ║
╚════════════════════════════════════════════════════════════╝
EOF
echo -e "${NC}"

echo -e "${CYAN}USB Root: $USB_ROOT${NC}"
echo ""

# =====================================================
#  PRE-FLIGHT CHECKS
# =====================================================

echo -e "${YELLOW}→${NC} Running pre-flight checks..."

# Check for required commands
MISSING_DEPS=()

if ! command -v sqlite3 &> /dev/null; then
  MISSING_DEPS+=("sqlite3")
fi

if ! command -v python3 &> /dev/null; then
  MISSING_DEPS+=("python3")
fi

if ! command -v jq &> /dev/null; then
  MISSING_DEPS+=("jq")
fi

if [ ${#MISSING_DEPS[@]} -gt 0 ]; then
  echo -e "${RED}✗${NC} Missing required dependencies: ${MISSING_DEPS[*]}"
  echo ""
  echo "Please install:"
  for dep in "${MISSING_DEPS[@]}"; do
    echo "  - $dep"
  done
  exit 1
fi

echo -e "${GREEN}✓${NC} All dependencies found"

# =====================================================
#  DATABASE INITIALIZATION
# =====================================================

if [ ! -f "$DB_PATH" ]; then
  echo ""
  echo -e "${YELLOW}→${NC} Database not found. Initializing..."
  
  sqlite3 "$DB_PATH" < "$SCRIPT_DIR/schema.sql"
  
  echo -e "${GREEN}✓${NC} Database initialized: $DB_PATH"
else
  echo -e "${GREEN}✓${NC} Database found: $DB_PATH"
fi

# =====================================================
#  DEVICE REGISTRATION CHECK
# =====================================================

HOSTNAME=$(hostname)
DEVICE_REGISTERED=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM devices WHERE hostname='$HOSTNAME';" 2>/dev/null || echo "0")

if [ "$DEVICE_REGISTERED" -eq 0 ]; then
  echo ""
  echo -e "${YELLOW}⚠${NC}  This device is not registered yet."
  read -p "Would you like to register it now? (y/n): " REGISTER
  
  if [[ "$REGISTER" == "y" ]]; then
    chmod +x "$SCRIPT_DIR/cli/hecksec-register.sh"
    "$SCRIPT_DIR/cli/hecksec-register.sh"
  else
    echo -e "${YELLOW}→${NC} Skipping registration. You can register later with:"
    echo "   $SCRIPT_DIR/cli/hecksec-register.sh"
  fi
else
  echo -e "${GREEN}✓${NC} Device registered: $HOSTNAME"
fi

# =====================================================
#  START API SERVER
# =====================================================

echo ""
echo -e "${YELLOW}→${NC} Starting HeckSec API server..."

# Check if API server is already running
if lsof -Pi :5001 -sTCP:LISTEN -t >/dev/null 2>&1; then
  echo -e "${YELLOW}⚠${NC}  API server already running on port 5001"
else
  # Start Python API server in background
  cd "$SCRIPT_DIR/api"
  PORT=5001 python3 api.py > "$USB_ROOT/data/logs/api.log" 2>&1 &
  API_PID=$!
  echo $API_PID > "$USB_ROOT/data/api.pid"

  # Wait a moment for server to start
  sleep 2

  if ps -p $API_PID > /dev/null; then
    echo -e "${GREEN}✓${NC} API server started (PID: $API_PID)"
    echo "   Logs: $USB_ROOT/data/logs/api.log"
  else
    echo -e "${RED}✗${NC} Failed to start API server"
    echo "   Check logs: $USB_ROOT/data/logs/api.log"
  fi
fi

# =====================================================
#  START WEB VAULT
# =====================================================

echo ""
echo -e "${YELLOW}→${NC} Starting Vault Web UI..."

# Check if web server is already running
if lsof -Pi :8080 -sTCP:LISTEN -t >/dev/null 2>&1; then
  WEB_PID_EXISTING=$(lsof -ti :8080)
  WEB_CMD=$(ps -p $WEB_PID_EXISTING -o command= 2>/dev/null || echo "unknown")

  # Check if it's our server
  if echo "$WEB_CMD" | grep -q "http.server 8080"; then
    # Test if it responds
    if curl -s -o /dev/null -w "%{http_code}" http://localhost:8080/ 2>/dev/null | grep -q "200"; then
      echo -e "${GREEN}✓${NC} Web server already running and responding (PID: $WEB_PID_EXISTING)"
    else
      echo -e "${YELLOW}⚠${NC}  Web server running but not responding, restarting..."
      kill $WEB_PID_EXISTING 2>/dev/null || true
      sleep 1

      # Start new server
      cd "$SCRIPT_DIR/web-vault"
      python3 -m http.server 8080 > "$USB_ROOT/data/logs/web.log" 2>&1 &
      WEB_PID=$!
      echo $WEB_PID > "$USB_ROOT/data/web.pid"
      sleep 1
      echo -e "${GREEN}✓${NC} Web server restarted (PID: $WEB_PID)"
    fi
  else
    echo -e "${RED}✗${NC} Port 8080 is used by another process (PID: $WEB_PID_EXISTING)"
    echo "   Kill it with: kill $WEB_PID_EXISTING"
  fi
else
  # Start simple Python HTTP server for vault UI
  cd "$SCRIPT_DIR/web-vault"
  python3 -m http.server 8080 > "$USB_ROOT/data/logs/web.log" 2>&1 &
  WEB_PID=$!
  echo $WEB_PID > "$USB_ROOT/data/web.pid"

  sleep 1

  if ps -p $WEB_PID > /dev/null; then
    echo -e "${GREEN}✓${NC} Web UI started (PID: $WEB_PID)"
  else
    echo -e "${RED}✗${NC} Failed to start web UI"
  fi
fi

# =====================================================
#  MAKE CLI TOOLS EXECUTABLE
# =====================================================

chmod +x "$SCRIPT_DIR/cli/"*.sh

# =====================================================
#  SUMMARY
# =====================================================

echo ""
echo -e "${GREEN}╔═══════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║                  HeckSec is Running!                      ║${NC}"
echo -e "${GREEN}╚═══════════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${CYAN}🌐 Vault Web UI:${NC}      http://localhost:8080"
echo -e "${CYAN}🔌 API Server:${NC}        http://localhost:5001"
echo -e "${CYAN}💾 Database:${NC}          $DB_PATH"
echo ""
echo -e "${YELLOW}📋 Available CLI Tools:${NC}"
echo ""
echo -e "  ${GREEN}hecksec-register${NC}    Register this device"
echo -e "  ${GREEN}hecksec-catalog${NC}     Catalog projects & schemas"
echo -e "  ${GREEN}hecksec-journal${NC}     Daily journal & changelog"
echo -e "  ${GREEN}hecksec-secrets${NC}     Vault CLI interface"
echo -e "  ${GREEN}hecksec-context${NC}     AI context generator"
echo ""
echo -e "${YELLOW}🚀 Quick Start:${NC}"
echo ""
echo "  1. Open vault:    http://localhost:8080"
echo "  2. Add secrets:   Use the web UI"
echo "  3. Catalog:       $SCRIPT_DIR/cli/hecksec-catalog.sh"
echo "  4. Journal:       $SCRIPT_DIR/cli/hecksec-journal.sh add"
echo ""
echo -e "${YELLOW}🛑 To stop HeckSec:${NC}"
echo ""
echo "  $SCRIPT_DIR/stop.sh"
echo ""
echo -e "${CYAN}Press Ctrl+C to return to terminal (services will keep running)${NC}"
echo ""

# Open browser automatically
if command -v open &> /dev/null; then
  sleep 1
  open "http://localhost:8080" 2>/dev/null &
elif command -v xdg-open &> /dev/null; then
  sleep 1
  xdg-open "http://localhost:8080" 2>/dev/null &
fi

# Keep script running to show it's active
echo -e "${BLUE}HeckSec is running. Press Ctrl+C to exit this screen.${NC}"
echo ""

# Trap Ctrl+C
trap 'echo ""; echo "Services are still running. Use stop.sh to shut down."; exit 0' INT

# Wait indefinitely
tail -f /dev/null

