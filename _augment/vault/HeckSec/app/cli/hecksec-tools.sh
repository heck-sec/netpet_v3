#!/bin/bash
# HeckSec Security Tools Manager
# Manage security tools and resources

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
DB_PATH="$USB_ROOT/data/hecksec.db"
TOOLS_DIR="$USB_ROOT/data/seclists"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║    HeckSec Security Tools Manager      ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

COMMAND="${1:-help}"

case "$COMMAND" in
  install-seclists)
    # Install SecLists
    echo -e "${YELLOW}→${NC} Installing SecLists..."
    
    if [ -d "$TOOLS_DIR/SecLists" ]; then
      echo -e "${YELLOW}⚠${NC}  SecLists already installed"
      read -p "Update existing installation? (y/n): " UPDATE
      
      if [[ "$UPDATE" == "y" ]]; then
        cd "$TOOLS_DIR/SecLists"
        git pull
        echo -e "${GREEN}✓${NC} SecLists updated"
      fi
    else
      cd "$TOOLS_DIR"
      git clone --depth 1 https://github.com/danielmiessler/SecLists.git
      echo -e "${GREEN}✓${NC} SecLists installed"
      
      # Register in database
      TOOL_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
      
      sqlite3 "$DB_PATH" <<SQL
INSERT INTO security_tools (
  id, tool_name, tool_type, file_path, description, version
) VALUES (
  '$TOOL_ID',
  'SecLists',
  'wordlist',
  'data/seclists/SecLists',
  'Collection of security testing lists (passwords, usernames, URLs, fuzzing payloads, etc.)',
  'latest'
);
SQL
      
      echo -e "${GREEN}✓${NC} SecLists registered in database"
    fi
    ;;
    
  list)
    # List installed tools
    echo -e "${YELLOW}→${NC} Installed security tools:"
    echo ""
    
    sqlite3 -header -column "$DB_PATH" <<SQL
SELECT 
  substr(id, 1, 8) as id,
  tool_name as name,
  tool_type as type,
  version
FROM security_tools
ORDER BY tool_name;
SQL
    ;;
    
  info)
    # Show tool info
    TOOL_ID="${2:-}"
    if [ -z "$TOOL_ID" ]; then
      echo -e "${RED}✗${NC} Please provide tool ID"
      exit 1
    fi
    
    sqlite3 "$DB_PATH" <<SQL
.mode line
SELECT 
  id,
  tool_name,
  tool_type,
  file_path,
  description,
  version,
  last_updated
FROM security_tools
WHERE id LIKE '$TOOL_ID%';
SQL
    ;;
    
  add)
    # Add custom tool
    echo -e "${YELLOW}→${NC} Adding custom security tool"
    echo ""
    
    read -p "Tool name: " TOOL_NAME
    
    echo "Tool type:"
    echo "1) Wordlist"
    echo "2) Scanner"
    echo "3) Exploit"
    echo "4) Script"
    echo "5) Other"
    read -p "> " TYPE_CHOICE
    
    case $TYPE_CHOICE in
      1) TOOL_TYPE="wordlist" ;;
      2) TOOL_TYPE="scanner" ;;
      3) TOOL_TYPE="exploit" ;;
      4) TOOL_TYPE="script" ;;
      *) TOOL_TYPE="other" ;;
    esac
    
    read -p "File path (relative to USB root): " FILE_PATH
    read -p "Description: " DESCRIPTION
    read -p "Version: " VERSION
    
    TOOL_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
    
    sqlite3 "$DB_PATH" <<SQL
INSERT INTO security_tools (
  id, tool_name, tool_type, file_path, description, version
) VALUES (
  '$TOOL_ID',
  '$TOOL_NAME',
  '$TOOL_TYPE',
  '$FILE_PATH',
  '$DESCRIPTION',
  '$VERSION'
);
SQL
    
    echo ""
    echo -e "${GREEN}✓${NC} Tool registered (ID: $TOOL_ID)"
    ;;
    
  search)
    # Search tools
    QUERY="${2:-}"
    if [ -z "$QUERY" ]; then
      echo -e "${RED}✗${NC} Please provide search query"
      exit 1
    fi
    
    echo -e "${YELLOW}→${NC} Searching for: $QUERY"
    echo ""
    
    sqlite3 -header -column "$DB_PATH" <<SQL
SELECT 
  substr(id, 1, 8) as id,
  tool_name as name,
  tool_type as type,
  description
FROM security_tools
WHERE tool_name LIKE '%$QUERY%'
   OR description LIKE '%$QUERY%'
   OR tool_type LIKE '%$QUERY%'
ORDER BY tool_name;
SQL
    ;;
    
  find-wordlist)
    # Find specific wordlist in SecLists
    QUERY="${2:-}"
    if [ -z "$QUERY" ]; then
      echo -e "${RED}✗${NC} Please provide search query"
      exit 1
    fi
    
    if [ ! -d "$TOOLS_DIR/SecLists" ]; then
      echo -e "${RED}✗${NC} SecLists not installed. Run: hecksec-tools.sh install-seclists"
      exit 1
    fi
    
    echo -e "${YELLOW}→${NC} Searching SecLists for: $QUERY"
    echo ""
    
    find "$TOOLS_DIR/SecLists" -type f -iname "*$QUERY*" | while read -r file; do
      echo "  ${file#$TOOLS_DIR/SecLists/}"
    done
    ;;
    
  stats)
    # Show statistics
    echo -e "${YELLOW}→${NC} Security tools statistics:"
    echo ""
    
    TOTAL=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM security_tools;")
    WORDLISTS=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM security_tools WHERE tool_type='wordlist';")
    SCANNERS=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM security_tools WHERE tool_type='scanner';")
    EXPLOITS=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM security_tools WHERE tool_type='exploit';")
    
    echo "  Total tools: $TOTAL"
    echo "  Wordlists: $WORDLISTS"
    echo "  Scanners: $SCANNERS"
    echo "  Exploits: $EXPLOITS"
    
    if [ -d "$TOOLS_DIR/SecLists" ]; then
      echo ""
      echo "  SecLists installed: Yes"
      SECLISTS_SIZE=$(du -sh "$TOOLS_DIR/SecLists" | cut -f1)
      echo "  SecLists size: $SECLISTS_SIZE"
    else
      echo ""
      echo "  SecLists installed: No"
    fi
    ;;
    
  help|*)
    echo "HeckSec Security Tools Manager - Usage:"
    echo ""
    echo "  hecksec-tools.sh install-seclists    Install/update SecLists"
    echo "  hecksec-tools.sh list                List installed tools"
    echo "  hecksec-tools.sh info <id>           Show tool information"
    echo "  hecksec-tools.sh add                 Add custom tool"
    echo "  hecksec-tools.sh search <query>      Search tools"
    echo "  hecksec-tools.sh find-wordlist <q>   Find wordlist in SecLists"
    echo "  hecksec-tools.sh stats               Show statistics"
    echo ""
    ;;
esac

