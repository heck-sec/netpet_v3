#!/bin/bash
# HeckSec Schema & Filesystem Cataloger
# Catalogs database schemas and project structures

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
DB_PATH="$USB_ROOT/data/hecksec.db"
FS_MAPS_DIR="$USB_ROOT/data/fs_maps"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║     HeckSec Schema & FS Cataloger      ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

# Get current device ID
HOSTNAME=$(hostname)
DEVICE_ID=$(sqlite3 "$DB_PATH" "SELECT id FROM devices WHERE hostname='$HOSTNAME' LIMIT 1;" 2>/dev/null || echo "")

if [ -z "$DEVICE_ID" ]; then
  echo -e "${RED}✗${NC} Device not registered. Please run hecksec-register.sh first"
  exit 1
fi

# =====================================================
#  PROJECT DISCOVERY
# =====================================================

echo -e "${YELLOW}→${NC} Enter project path to catalog:"
read -p "Project root: " PROJECT_ROOT

if [ ! -d "$PROJECT_ROOT" ]; then
  echo -e "${RED}✗${NC} Directory not found: $PROJECT_ROOT"
  exit 1
fi

PROJECT_ROOT=$(cd "$PROJECT_ROOT" && pwd)

# Detect project type
PROJECT_TYPE="unknown"
if [ -f "$PROJECT_ROOT/package.json" ]; then
  if grep -q "next" "$PROJECT_ROOT/package.json" 2>/dev/null; then
    PROJECT_TYPE="nextjs"
  else
    PROJECT_TYPE="nodejs"
  fi
elif [ -f "$PROJECT_ROOT/Cargo.toml" ]; then
  PROJECT_TYPE="rust"
elif [ -f "$PROJECT_ROOT/requirements.txt" ] || [ -f "$PROJECT_ROOT/setup.py" ]; then
  PROJECT_TYPE="python"
elif [ -f "$PROJECT_ROOT/go.mod" ]; then
  PROJECT_TYPE="go"
fi

echo -e "${GREEN}✓${NC} Detected project type: $PROJECT_TYPE"

read -p "Project name: " PROJECT_NAME
read -p "Description (optional): " PROJECT_DESC

# Get git remote if available
GIT_REMOTE=""
if [ -d "$PROJECT_ROOT/.git" ]; then
  GIT_REMOTE=$(cd "$PROJECT_ROOT" && git remote get-url origin 2>/dev/null || echo "")
fi

PROJECT_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')

# =====================================================
#  CATALOG FILESYSTEM STRUCTURE
# =====================================================

echo ""
echo -e "${YELLOW}→${NC} Cataloging filesystem structure..."

mkdir -p "$FS_MAPS_DIR"

# Create directory tree
TREE_FILE="$FS_MAPS_DIR/${PROJECT_ID}_tree.json"

if command -v tree &> /dev/null; then
  cd "$PROJECT_ROOT"
  tree -J -L 3 -I 'node_modules|.git|dist|build|.next|target' > "$TREE_FILE" 2>/dev/null || echo '[]' > "$TREE_FILE"
  echo -e "${GREEN}✓${NC} Directory tree captured"
else
  echo -e "${YELLOW}⚠${NC}  'tree' command not found, skipping directory tree"
  echo '[]' > "$TREE_FILE"
fi

# Find important files
IMPORTANT_FILES=$(cd "$PROJECT_ROOT" && find . -maxdepth 3 \
  -name "*.sql" -o \
  -name "*.env*" -o \
  -name "docker-compose.yml" -o \
  -name "Dockerfile" -o \
  -name "package.json" -o \
  -name "Cargo.toml" -o \
  -name "requirements.txt" -o \
  -name "go.mod" \
  2>/dev/null | jq -R . | jq -s . || echo "[]")

IMPORTANT_FILES_JSON="{\"files\": $IMPORTANT_FILES}"

# =====================================================
#  CATALOG DATABASE SCHEMAS
# =====================================================

echo ""
echo -e "${YELLOW}→${NC} Would you like to catalog database schemas? (y/n)"
read -p "> " CATALOG_DB

if [[ "$CATALOG_DB" == "y" ]]; then
  echo ""
  echo "Select database type:"
  echo "1) PostgreSQL/Supabase"
  echo "2) MySQL"
  echo "3) SQLite"
  echo "4) Skip"
  read -p "> " DB_TYPE_CHOICE
  
  case $DB_TYPE_CHOICE in
    1)
      DB_TYPE="postgres"
      read -p "Connection string vault reference (e.g., HS:db:project/env): " CONN_REF
      read -p "Database name: " DB_NAME
      
      echo -e "${YELLOW}→${NC} Fetching schema from PostgreSQL..."
      # This would need actual connection - for now just placeholder
      TABLES_JSON='{"note": "Manual schema capture required - connect and run: pg_dump --schema-only"}'
      ;;
    2)
      DB_TYPE="mysql"
      read -p "Connection string vault reference: " CONN_REF
      TABLES_JSON='{"note": "Manual schema capture required"}'
      ;;
    3)
      DB_TYPE="sqlite"
      read -p "SQLite file path: " SQLITE_PATH
      CONN_REF="file://$SQLITE_PATH"
      
      if [ -f "$SQLITE_PATH" ]; then
        TABLES_JSON=$(sqlite3 "$SQLITE_PATH" "SELECT json_group_array(json_object('name', name, 'type', type, 'sql', sql)) FROM sqlite_master WHERE type='table';" 2>/dev/null || echo '[]')
        echo -e "${GREEN}✓${NC} SQLite schema captured"
      else
        echo -e "${RED}✗${NC} SQLite file not found"
        TABLES_JSON='[]'
      fi
      ;;
    *)
      DB_TYPE=""
      ;;
  esac
  
  if [ -n "$DB_TYPE" ]; then
    SCHEMA_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
    
    sqlite3 "$DB_PATH" <<SQL
INSERT INTO schemas (
  id, project_id, schema_name, schema_type,
  connection_string_ref, tables_json
) VALUES (
  '$SCHEMA_ID',
  '$PROJECT_ID',
  '${DB_NAME:-main}',
  '$DB_TYPE',
  '$CONN_REF',
  '$TABLES_JSON'
);
SQL
    
    echo -e "${GREEN}✓${NC} Database schema cataloged"
  fi
fi

# =====================================================
#  SAVE PROJECT TO DATABASE
# =====================================================

echo ""
echo -e "${YELLOW}→${NC} Saving project to database..."

METADATA="{\"git_remote\": \"$GIT_REMOTE\"}"

sqlite3 "$DB_PATH" <<SQL
INSERT INTO projects (
  id, name, project_root, device_id, project_type,
  description, git_remote, metadata
) VALUES (
  '$PROJECT_ID',
  '$PROJECT_NAME',
  '$PROJECT_ROOT',
  '$DEVICE_ID',
  '$PROJECT_TYPE',
  '$PROJECT_DESC',
  '$GIT_REMOTE',
  '$METADATA'
);
SQL

# Save filesystem map
FS_MAP_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')

sqlite3 "$DB_PATH" <<SQL
INSERT INTO fs_maps (
  id, project_id, map_type, map_data
) VALUES (
  '$FS_MAP_ID',
  '$PROJECT_ID',
  'important_files',
  '$IMPORTANT_FILES_JSON'
);
SQL

echo -e "${GREEN}✓${NC} Project cataloged successfully"

# =====================================================
#  CREATE JOURNAL ENTRY
# =====================================================

JOURNAL_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
TODAY=$(date +"%Y-%m-%d")

sqlite3 "$DB_PATH" <<SQL
INSERT INTO journal_entries (
  id, entry_date, project_id, device_id, entry_type, title, content, tags
) VALUES (
  '$JOURNAL_ID',
  '$TODAY',
  '$PROJECT_ID',
  '$DEVICE_ID',
  'auto',
  'Project Cataloged: $PROJECT_NAME',
  'Cataloged project structure and schemas for $PROJECT_NAME ($PROJECT_TYPE)',
  '["catalog", "auto", "$PROJECT_TYPE"]'
);
SQL

echo ""
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo -e "${GREEN}     Catalog complete!${NC}"
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo ""
echo "Project ID: $PROJECT_ID"
echo "Project: $PROJECT_NAME"
echo "Type: $PROJECT_TYPE"
echo "Root: $PROJECT_ROOT"
echo ""

