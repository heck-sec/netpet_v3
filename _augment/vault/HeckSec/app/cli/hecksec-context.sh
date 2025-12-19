#!/bin/bash
# HeckSec AI Context Generator
# Generates AI-friendly context bundles from the database

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
DB_PATH="$USB_ROOT/data/hecksec.db"
CONTEXT_FILE="$USB_ROOT/data/netpet-context.json"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║      HeckSec AI Context Generator      ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

COMMAND="${1:-generate}"

case "$COMMAND" in
  generate)
    # Generate full AI context bundle
    echo -e "${YELLOW}→${NC} Generating AI context bundle..."
    
    # Get current device
    HOSTNAME=$(hostname)
    DEVICE_ID=$(sqlite3 "$DB_PATH" "SELECT id FROM devices WHERE hostname='$HOSTNAME' LIMIT 1;" 2>/dev/null || echo "")
    
    # Build context JSON
    cat > "$CONTEXT_FILE" <<JSON
{
  "generated_at": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")",
  "generated_by": "$HOSTNAME",
  "device_id": "$DEVICE_ID",
  "context_version": "1.0",
  
  "devices": $(sqlite3 "$DB_PATH" "SELECT json_group_array(json_object(
    'id', id,
    'hostname', hostname,
    'os', os,
    'roles', json(roles),
    'location', location,
    'last_seen', last_seen
  )) FROM devices;"),
  
  "projects": $(sqlite3 "$DB_PATH" "SELECT json_group_array(json_object(
    'id', id,
    'name', name,
    'type', project_type,
    'root', project_root,
    'device', device_id,
    'description', description
  )) FROM projects;"),
  
  "schemas": $(sqlite3 "$DB_PATH" "SELECT json_group_array(json_object(
    'id', id,
    'project_id', project_id,
    'name', schema_name,
    'type', schema_type,
    'connection_ref', connection_string_ref
  )) FROM schemas;"),
  
  "recent_journal": $(sqlite3 "$DB_PATH" "SELECT json_group_array(json_object(
    'date', entry_date,
    'type', entry_type,
    'title', title,
    'project_id', project_id,
    'tags', json(tags)
  )) FROM journal_entries ORDER BY entry_date DESC LIMIT 20;"),
  
  "ai_context_items": $(sqlite3 "$DB_PATH" "SELECT json_group_array(json_object(
    'type', context_type,
    'title', title,
    'content', content,
    'tags', json(tags),
    'priority', priority
  )) FROM ai_context ORDER BY priority DESC, created_at DESC;"),
  
  "vault_references": $(cd "$USB_ROOT/app/cli" && ./hecksec-secrets.sh list 2>/dev/null | grep -E "hs_" | awk '{print $1}' | jq -R . | jq -s . || echo "[]")
}
JSON
    
    echo -e "${GREEN}✓${NC} Context bundle generated: $CONTEXT_FILE"
    echo ""
    echo "This file contains:"
    echo "  - Device registry"
    echo "  - Project catalog"
    echo "  - Database schemas (connection refs only)"
    echo "  - Recent journal entries"
    echo "  - AI context items"
    echo "  - Vault references (NO secrets)"
    echo ""
    echo "Safe to share with AI assistants!"
    ;;
    
  add)
    # Add AI context item
    echo -e "${YELLOW}→${NC} Adding AI context item"
    echo ""
    
    echo "Context type:"
    echo "1) Project info"
    echo "2) Active task"
    echo "3) Known issue"
    echo "4) Credential location"
    echo "5) Other"
    read -p "> " TYPE_CHOICE
    
    case $TYPE_CHOICE in
      1) CONTEXT_TYPE="project" ;;
      2) CONTEXT_TYPE="task" ;;
      3) CONTEXT_TYPE="issue" ;;
      4) CONTEXT_TYPE="credential_location" ;;
      *) CONTEXT_TYPE="other" ;;
    esac
    
    read -p "Title: " TITLE
    echo "Content (press Ctrl+D when done):"
    CONTENT=$(cat)
    
    read -p "Tags (comma-separated): " TAGS_INPUT
    if [ -n "$TAGS_INPUT" ]; then
      TAGS=$(echo "$TAGS_INPUT" | jq -R 'split(",") | map(gsub("^\\s+|\\s+$";""))')
    else
      TAGS="[]"
    fi
    
    read -p "Priority (0-10, default 5): " PRIORITY
    PRIORITY=${PRIORITY:-5}
    
    # Optional project link
    echo ""
    echo "Link to project? (optional)"
    PROJECTS=$(sqlite3 "$DB_PATH" "SELECT id, name FROM projects;" 2>/dev/null || echo "")
    if [ -n "$PROJECTS" ]; then
      echo "$PROJECTS" | while IFS='|' read -r pid pname; do
        echo "  - $pname ($pid)"
      done
      read -p "Project ID (or Enter to skip): " PROJECT_ID
    else
      PROJECT_ID=""
    fi
    
    CONTEXT_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
    
    sqlite3 "$DB_PATH" <<SQL
INSERT INTO ai_context (
  id, context_type, project_id, title, content, tags, priority
) VALUES (
  '$CONTEXT_ID',
  '$CONTEXT_TYPE',
  $([ -n "$PROJECT_ID" ] && echo "'$PROJECT_ID'" || echo "NULL"),
  '$TITLE',
  '$CONTENT',
  '$TAGS',
  $PRIORITY
);
SQL
    
    echo ""
    echo -e "${GREEN}✓${NC} AI context item added (ID: $CONTEXT_ID)"
    ;;
    
  list)
    # List AI context items
    echo -e "${YELLOW}→${NC} AI Context Items:"
    echo ""
    
    sqlite3 -header -column "$DB_PATH" <<SQL
SELECT 
  substr(id, 1, 8) as id,
  context_type as type,
  title,
  priority
FROM ai_context
ORDER BY priority DESC, created_at DESC
LIMIT 20;
SQL
    ;;
    
  view)
    # View specific context item
    CONTEXT_ID="${2:-}"
    if [ -z "$CONTEXT_ID" ]; then
      echo -e "${RED}✗${NC} Please provide context ID"
      exit 1
    fi
    
    sqlite3 "$DB_PATH" <<SQL
.mode line
SELECT 
  id,
  context_type,
  title,
  content,
  tags,
  priority,
  created_at
FROM ai_context
WHERE id LIKE '$CONTEXT_ID%';
SQL
    ;;
    
  export)
    # Export context as markdown
    OUTPUT_FILE="$USB_ROOT/data/ai-context-export.md"
    
    echo "# HeckSec AI Context Export" > "$OUTPUT_FILE"
    echo "Generated: $(date)" >> "$OUTPUT_FILE"
    echo "" >> "$OUTPUT_FILE"
    
    sqlite3 "$DB_PATH" "SELECT '## ' || title || char(10) || char(10) || 
      '**Type:** ' || context_type || char(10) || 
      '**Priority:** ' || priority || char(10) || char(10) || 
      content || char(10) || char(10) || '---' || char(10) || char(10)
      FROM ai_context ORDER BY priority DESC, created_at DESC;" >> "$OUTPUT_FILE"
    
    echo -e "${GREEN}✓${NC} Context exported to: $OUTPUT_FILE"
    ;;
    
  help|*)
    echo "HeckSec AI Context Generator - Usage:"
    echo ""
    echo "  hecksec-context.sh generate     Generate full AI context bundle"
    echo "  hecksec-context.sh add          Add new AI context item"
    echo "  hecksec-context.sh list         List all context items"
    echo "  hecksec-context.sh view <id>    View specific context item"
    echo "  hecksec-context.sh export       Export context as markdown"
    echo ""
    ;;
esac

