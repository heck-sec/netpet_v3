#!/bin/bash
# HeckSec Stop Script
# Gracefully stops all HeckSec services

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║      Stopping HeckSec Services         ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

# Stop API server
STOPPED_API=false
if [ -f "$USB_ROOT/data/api.pid" ]; then
  API_PID=$(cat "$USB_ROOT/data/api.pid")
  if ps -p $API_PID > /dev/null 2>&1; then
    echo -e "${YELLOW}→${NC} Stopping API server (PID: $API_PID)..."
    kill $API_PID 2>/dev/null || true
    rm "$USB_ROOT/data/api.pid"
    echo -e "${GREEN}✓${NC} API server stopped"
    STOPPED_API=true
  else
    rm "$USB_ROOT/data/api.pid"
  fi
fi

# Also check for any orphaned API processes on port 5001
API_PIDS=$(lsof -ti :5001 2>/dev/null || true)
if [ -n "$API_PIDS" ]; then
  for pid in $API_PIDS; do
    if ps -p $pid -o command= 2>/dev/null | grep -q "api.py"; then
      echo -e "${YELLOW}→${NC} Stopping orphaned API server (PID: $pid)..."
      kill $pid 2>/dev/null || true
      echo -e "${GREEN}✓${NC} Orphaned API server stopped"
      STOPPED_API=true
    fi
  done
fi

if [ "$STOPPED_API" = false ]; then
  echo -e "${YELLOW}⚠${NC}  No API server running"
fi

# Stop web server
STOPPED_WEB=false
if [ -f "$USB_ROOT/data/web.pid" ]; then
  WEB_PID=$(cat "$USB_ROOT/data/web.pid")
  if ps -p $WEB_PID > /dev/null 2>&1; then
    echo -e "${YELLOW}→${NC} Stopping web server (PID: $WEB_PID)..."
    kill $WEB_PID 2>/dev/null || true
    rm "$USB_ROOT/data/web.pid"
    echo -e "${GREEN}✓${NC} Web server stopped"
    STOPPED_WEB=true
  else
    rm "$USB_ROOT/data/web.pid"
  fi
fi

# Also check for any orphaned web server processes on port 8080
WEB_PIDS=$(lsof -ti :8080 2>/dev/null || true)
if [ -n "$WEB_PIDS" ]; then
  for pid in $WEB_PIDS; do
    if ps -p $pid -o command= 2>/dev/null | grep -q "http.server 8080"; then
      echo -e "${YELLOW}→${NC} Stopping orphaned web server (PID: $pid)..."
      kill $pid 2>/dev/null || true
      echo -e "${GREEN}✓${NC} Orphaned web server stopped"
      STOPPED_WEB=true
    fi
  done
fi

if [ "$STOPPED_WEB" = false ]; then
  echo -e "${YELLOW}⚠${NC}  No web server running"
fi

echo ""
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo -e "${GREEN}  HeckSec services stopped${NC}"
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo ""

