#!/bin/bash
# HeckSec Troubleshooting Script
# Diagnoses common issues and provides fixes

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║   HeckSec Troubleshooting Tool        ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

# Check 1: USB mount point
echo -e "${CYAN}[1/6]${NC} Checking USB mount point..."
echo "      USB Root: $USB_ROOT"
if [ -d "$USB_ROOT" ]; then
  echo -e "      ${GREEN}✓${NC} USB directory accessible"
else
  echo -e "      ${RED}✗${NC} USB directory not found!"
  echo "      This might mean the USB was unplugged or mount point changed"
fi
echo ""

# Check 2: Database
echo -e "${CYAN}[2/6]${NC} Checking database..."
DB_PATH="$USB_ROOT/data/hecksec.db"
if [ -f "$DB_PATH" ]; then
  echo -e "      ${GREEN}✓${NC} Database found: $DB_PATH"
  
  # Try to query it
  if sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM devices;" &>/dev/null; then
    DEVICE_COUNT=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM devices;")
    echo -e "      ${GREEN}✓${NC} Database is readable ($DEVICE_COUNT devices registered)"
  else
    echo -e "      ${YELLOW}⚠${NC}  Database exists but may be corrupted"
  fi
else
  echo -e "      ${RED}✗${NC} Database not found!"
  echo "      Run start.sh to initialize"
fi
echo ""

# Check 3: Port 8080 (Web UI)
echo -e "${CYAN}[3/6]${NC} Checking web server (port 8080)..."
if lsof -Pi :8080 -sTCP:LISTEN -t >/dev/null 2>&1; then
  WEB_PID=$(lsof -ti :8080)
  WEB_CMD=$(ps -p $WEB_PID -o command= 2>/dev/null || echo "unknown")
  echo -e "      ${GREEN}✓${NC} Port 8080 is in use"
  echo "      PID: $WEB_PID"
  echo "      Command: $WEB_CMD"
  
  # Check if it's our server
  if echo "$WEB_CMD" | grep -q "http.server 8080"; then
    echo -e "      ${GREEN}✓${NC} HeckSec web server is running"
    
    # Test if it responds
    if curl -s -o /dev/null -w "%{http_code}" http://localhost:8080/ | grep -q "200"; then
      echo -e "      ${GREEN}✓${NC} Web server responds to requests"
    else
      echo -e "      ${RED}✗${NC} Web server not responding!"
      echo "      The process is running but not serving content"
      echo "      This usually means the working directory is wrong"
      echo ""
      echo -e "      ${YELLOW}Fix:${NC} Run ./stop.sh then ./start.sh"
    fi
  else
    echo -e "      ${YELLOW}⚠${NC}  Port 8080 is used by another process"
    echo "      Kill it with: kill $WEB_PID"
  fi
else
  echo -e "      ${YELLOW}⚠${NC}  Port 8080 is not in use"
  echo "      Web server is not running"
  echo ""
  echo -e "      ${YELLOW}Fix:${NC} Run ./start.sh"
fi
echo ""

# Check 4: Port 5001 (API)
echo -e "${CYAN}[4/6]${NC} Checking API server (port 5001)..."
if lsof -Pi :5001 -sTCP:LISTEN -t >/dev/null 2>&1; then
  API_PID=$(lsof -ti :5001)
  API_CMD=$(ps -p $API_PID -o command= 2>/dev/null || echo "unknown")
  echo -e "      ${GREEN}✓${NC} Port 5001 is in use"
  echo "      PID: $API_PID"
  echo "      Command: $API_CMD"
  
  # Check if it's our server
  if echo "$API_CMD" | grep -q "api.py"; then
    echo -e "      ${GREEN}✓${NC} HeckSec API server is running"
    
    # Test if it responds
    if curl -s http://localhost:5001/health | grep -q "ok"; then
      echo -e "      ${GREEN}✓${NC} API server responds to requests"
    else
      echo -e "      ${RED}✗${NC} API server not responding!"
      echo ""
      echo -e "      ${YELLOW}Fix:${NC} Run ./stop.sh then ./start.sh"
    fi
  else
    echo -e "      ${YELLOW}⚠${NC}  Port 5001 is used by another process"
    echo "      Kill it with: kill $API_PID"
  fi
else
  echo -e "      ${YELLOW}⚠${NC}  Port 5001 is not in use"
  echo "      API server is not running"
  echo ""
  echo -e "      ${YELLOW}Fix:${NC} Run ./start.sh"
fi
echo ""

# Check 5: PID files
echo -e "${CYAN}[5/6]${NC} Checking PID files..."
if [ -f "$USB_ROOT/data/web.pid" ]; then
  WEB_PID_FILE=$(cat "$USB_ROOT/data/web.pid")
  if ps -p $WEB_PID_FILE > /dev/null 2>&1; then
    echo -e "      ${GREEN}✓${NC} Web PID file valid (PID: $WEB_PID_FILE)"
  else
    echo -e "      ${YELLOW}⚠${NC}  Web PID file exists but process is dead"
    echo "      Stale PID file: $USB_ROOT/data/web.pid"
    echo ""
    echo -e "      ${YELLOW}Fix:${NC} Run ./stop.sh to clean up"
  fi
else
  echo -e "      ${YELLOW}⚠${NC}  No web PID file found"
fi

if [ -f "$USB_ROOT/data/api.pid" ]; then
  API_PID_FILE=$(cat "$USB_ROOT/data/api.pid")
  if ps -p $API_PID_FILE > /dev/null 2>&1; then
    echo -e "      ${GREEN}✓${NC} API PID file valid (PID: $API_PID_FILE)"
  else
    echo -e "      ${YELLOW}⚠${NC}  API PID file exists but process is dead"
    echo "      Stale PID file: $USB_ROOT/data/api.pid"
    echo ""
    echo -e "      ${YELLOW}Fix:${NC} Run ./stop.sh to clean up"
  fi
else
  echo -e "      ${YELLOW}⚠${NC}  No API PID file found"
fi
echo ""

# Check 6: Logs
echo -e "${CYAN}[6/6]${NC} Checking logs..."
if [ -f "$USB_ROOT/data/logs/web.log" ]; then
  WEB_LOG_SIZE=$(wc -l < "$USB_ROOT/data/logs/web.log")
  echo -e "      ${GREEN}✓${NC} Web log exists ($WEB_LOG_SIZE lines)"
  echo "      Last 3 lines:"
  tail -n 3 "$USB_ROOT/data/logs/web.log" | sed 's/^/      /'
else
  echo -e "      ${YELLOW}⚠${NC}  No web log found"
fi

echo ""

if [ -f "$USB_ROOT/data/logs/api.log" ]; then
  API_LOG_SIZE=$(wc -l < "$USB_ROOT/data/logs/api.log")
  echo -e "      ${GREEN}✓${NC} API log exists ($API_LOG_SIZE lines)"
  echo "      Last 3 lines:"
  tail -n 3 "$USB_ROOT/data/logs/api.log" | sed 's/^/      /'
else
  echo -e "      ${YELLOW}⚠${NC}  No API log found"
fi
echo ""

# Summary and recommendations
echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║           Recommendations              ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

# Check if everything is OK
WEB_OK=false
API_OK=false

if lsof -Pi :8080 -sTCP:LISTEN -t >/dev/null 2>&1; then
  if curl -s -o /dev/null -w "%{http_code}" http://localhost:8080/ | grep -q "200"; then
    WEB_OK=true
  fi
fi

if lsof -Pi :5001 -sTCP:LISTEN -t >/dev/null 2>&1; then
  if curl -s http://localhost:5001/health 2>/dev/null | grep -q "ok"; then
    API_OK=true
  fi
fi

if [ "$WEB_OK" = true ] && [ "$API_OK" = true ]; then
  echo -e "${GREEN}✓ Everything looks good!${NC}"
  echo ""
  echo "  Vault UI:  http://localhost:8080"
  echo "  API:       http://localhost:5001"
  echo ""
elif [ "$WEB_OK" = false ] && [ "$API_OK" = false ]; then
  echo -e "${YELLOW}⚠ Both servers are not running properly${NC}"
  echo ""
  echo "  1. Stop any orphaned processes:"
  echo "     ./stop.sh"
  echo ""
  echo "  2. Restart HeckSec:"
  echo "     ./start.sh"
  echo ""
elif [ "$WEB_OK" = false ]; then
  echo -e "${YELLOW}⚠ Web server is not working${NC}"
  echo ""
  echo "  The web server process may be running but not serving content."
  echo "  This usually happens when the USB is unplugged and replugged."
  echo ""
  echo "  Fix:"
  echo "    1. ./stop.sh"
  echo "    2. ./start.sh"
  echo ""
elif [ "$API_OK" = false ]; then
  echo -e "${YELLOW}⚠ API server is not working${NC}"
  echo ""
  echo "  Fix:"
  echo "    1. ./stop.sh"
  echo "    2. ./start.sh"
  echo ""
fi

echo -e "${CYAN}For more help, see:${NC}"
echo "  - README.md"
echo "  - SETUP.md (Troubleshooting section)"
echo "  - Logs in data/logs/"
echo ""

