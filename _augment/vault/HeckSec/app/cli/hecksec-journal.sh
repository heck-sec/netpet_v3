#!/bin/bash
# HeckSec Journal
# Daily changelog and automation tracker

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
DB_PATH="$USB_ROOT/data/hecksec.db"
JOURNAL_DIR="$USB_ROOT/data/journal"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║         HeckSec Journal Entry          ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

# Get current device
HOSTNAME=$(hostname)
DEVICE_ID=$(sqlite3 "$DB_PATH" "SELECT id FROM devices WHERE hostname='$HOSTNAME' LIMIT 1;" 2>/dev/null || echo "")

if [ -z "$DEVICE_ID" ]; then
  echo -e "${RED}✗${NC} Device not registered. Please run hecksec-register.sh first"
  exit 1
fi

# =====================================================
#  COMMAND HANDLING
# =====================================================

COMMAND="${1:-add}"

case "$COMMAND" in
  add)
    # Add new journal entry
    echo -e "${YELLOW}→${NC} Creating new journal entry"
    echo ""
    
    # Select project (optional)
    echo "Select project (or press Enter to skip):"
    PROJECTS=$(sqlite3 "$DB_PATH" "SELECT id, name FROM projects WHERE device_id='$DEVICE_ID';" 2>/dev/null || echo "")
    
    if [ -n "$PROJECTS" ]; then
      echo "$PROJECTS" | while IFS='|' read -r pid pname; do
        echo "  - $pname ($pid)"
      done
      echo ""
      read -p "Project ID (or Enter to skip): " PROJECT_ID
    else
      PROJECT_ID=""
    fi
    
    # Entry type
    echo ""
    echo "Entry type:"
    echo "1) Manual note"
    echo "2) Task completed"
    echo "3) Issue/bug found"
    echo "4) Security event"
    echo "5) Automation log"
    read -p "> " TYPE_CHOICE
    
    case $TYPE_CHOICE in
      1) ENTRY_TYPE="manual" ;;
      2) ENTRY_TYPE="task" ;;
      3) ENTRY_TYPE="issue" ;;
      4) ENTRY_TYPE="security" ;;
      5) ENTRY_TYPE="auto" ;;
      *) ENTRY_TYPE="manual" ;;
    esac
    
    # Title and content
    echo ""
    read -p "Title: " TITLE
    echo "Content (press Ctrl+D when done):"
    CONTENT=$(cat)
    
    # Tags
    echo ""
    read -p "Tags (comma-separated, optional): " TAGS_INPUT
    if [ -n "$TAGS_INPUT" ]; then
      TAGS=$(echo "$TAGS_INPUT" | jq -R 'split(",") | map(gsub("^\\s+|\\s+$";""))')
    else
      TAGS="[]"
    fi
    
    # Vault references
    echo ""
    read -p "Vault entry references (comma-separated IDs, optional): " VAULT_REFS_INPUT
    if [ -n "$VAULT_REFS_INPUT" ]; then
      VAULT_REFS=$(echo "$VAULT_REFS_INPUT" | jq -R 'split(",") | map(gsub("^\\s+|\\s+$";""))')
    else
      VAULT_REFS="[]"
    fi
    
    # Save to database
    ENTRY_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
    TODAY=$(date +"%Y-%m-%d")
    
    sqlite3 "$DB_PATH" <<SQL
INSERT INTO journal_entries (
  id, entry_date, project_id, device_id, entry_type,
  title, content, tags, vault_references
) VALUES (
  '$ENTRY_ID',
  '$TODAY',
  $([ -n "$PROJECT_ID" ] && echo "'$PROJECT_ID'" || echo "NULL"),
  '$DEVICE_ID',
  '$ENTRY_TYPE',
  '$TITLE',
  '$CONTENT',
  '$TAGS',
  '$VAULT_REFS'
);
SQL
    
    echo ""
    echo -e "${GREEN}✓${NC} Journal entry saved (ID: $ENTRY_ID)"
    
    # Also save as markdown
    mkdir -p "$JOURNAL_DIR"
    MD_FILE="$JOURNAL_DIR/$TODAY.md"
    
    cat >> "$MD_FILE" <<MD

## $TITLE

**Type:** $ENTRY_TYPE  
**Time:** $(date +"%H:%M:%S")  
**Device:** $HOSTNAME  
$([ -n "$PROJECT_ID" ] && echo "**Project:** $PROJECT_ID")

$CONTENT

$([ "$TAGS_INPUT" != "" ] && echo "**Tags:** $TAGS_INPUT")
$([ "$VAULT_REFS_INPUT" != "" ] && echo "**Vault Refs:** $VAULT_REFS_INPUT")

---
MD
    
    echo -e "${GREEN}✓${NC} Markdown entry appended to $MD_FILE"
    ;;
    
  list)
    # List recent entries
    DAYS="${2:-7}"
    echo -e "${YELLOW}→${NC} Recent journal entries (last $DAYS days):"
    echo ""
    
    sqlite3 -header -column "$DB_PATH" <<SQL
SELECT 
  substr(id, 1, 8) as id,
  entry_date as date,
  entry_type as type,
  title
FROM journal_entries
WHERE device_id='$DEVICE_ID'
  AND entry_date >= date('now', '-$DAYS days')
ORDER BY entry_date DESC, created_at DESC
LIMIT 20;
SQL
    ;;
    
  view)
    # View specific entry
    ENTRY_ID="${2:-}"
    if [ -z "$ENTRY_ID" ]; then
      echo -e "${RED}✗${NC} Please provide entry ID"
      echo "Usage: hecksec-journal.sh view <entry_id>"
      exit 1
    fi
    
    sqlite3 "$DB_PATH" <<SQL
.mode line
SELECT 
  id,
  entry_date,
  entry_type,
  title,
  content,
  tags,
  vault_references,
  created_at
FROM journal_entries
WHERE id LIKE '$ENTRY_ID%';
SQL
    ;;
    
  today)
    # Show today's entries
    echo -e "${YELLOW}→${NC} Today's journal entries:"
    echo ""
    
    TODAY=$(date +"%Y-%m-%d")
    MD_FILE="$JOURNAL_DIR/$TODAY.md"
    
    if [ -f "$MD_FILE" ]; then
      cat "$MD_FILE"
    else
      echo "No entries for today yet."
    fi
    ;;
    
  search)
    # Search entries
    QUERY="${2:-}"
    if [ -z "$QUERY" ]; then
      echo -e "${RED}✗${NC} Please provide search query"
      echo "Usage: hecksec-journal.sh search <query>"
      exit 1
    fi
    
    echo -e "${YELLOW}→${NC} Searching for: $QUERY"
    echo ""
    
    sqlite3 -header -column "$DB_PATH" <<SQL
SELECT 
  substr(id, 1, 8) as id,
  entry_date as date,
  entry_type as type,
  title
FROM journal_entries
WHERE device_id='$DEVICE_ID'
  AND (title LIKE '%$QUERY%' OR content LIKE '%$QUERY%')
ORDER BY entry_date DESC
LIMIT 20;
SQL
    ;;
    
  *)
    echo "HeckSec Journal - Usage:"
    echo ""
    echo "  hecksec-journal.sh add              Add new journal entry"
    echo "  hecksec-journal.sh list [days]      List recent entries (default: 7 days)"
    echo "  hecksec-journal.sh view <id>        View specific entry"
    echo "  hecksec-journal.sh today            Show today's entries"
    echo "  hecksec-journal.sh search <query>   Search entries"
    echo ""
    exit 1
    ;;
esac

