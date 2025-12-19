#!/bin/bash
# HeckSec Secrets CLI
# Command-line interface to the encrypted vault

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
VAULT_FILE="$USB_ROOT/data/vault.json"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║         HeckSec Secrets CLI            ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

COMMAND="${1:-help}"

case "$COMMAND" in
  list)
    # List all vault entries (without secrets)
    if [ ! -f "$VAULT_FILE" ]; then
      echo -e "${RED}✗${NC} Vault file not found: $VAULT_FILE"
      exit 1
    fi
    
    echo -e "${YELLOW}→${NC} Vault entries:"
    echo ""
    
    jq -r '.entries[] | "  \(.id) - \(.label) (\(.type)) - \(.origin // "no origin")"' "$VAULT_FILE"
    ;;
    
  get)
    # Get entry details (requires decryption via web UI)
    ENTRY_ID="${2:-}"
    if [ -z "$ENTRY_ID" ]; then
      echo -e "${RED}✗${NC} Please provide entry ID"
      echo "Usage: hecksec-secrets.sh get <entry_id>"
      exit 1
    fi
    
    if [ ! -f "$VAULT_FILE" ]; then
      echo -e "${RED}✗${NC} Vault file not found: $VAULT_FILE"
      exit 1
    fi
    
    echo -e "${YELLOW}→${NC} Entry details:"
    echo ""
    
    jq -r ".entries[] | select(.id == \"$ENTRY_ID\") | 
      \"ID: \(.id)\n\" +
      \"Label: \(.label)\n\" +
      \"Type: \(.type)\n\" +
      \"Origin: \(.origin // \"N/A\")\n\" +
      \"Username: \(.username // \"N/A\")\n\" +
      \"Created: \(.created)\n\" +
      \"Modified: \(.modified)\n\" +
      \"Notes: \(.notes // \"N/A\")\n\" +
      \"\n⚠️  Secret is encrypted. Use web UI to decrypt.\"
    " "$VAULT_FILE"
    ;;
    
  search)
    # Search vault entries
    QUERY="${2:-}"
    if [ -z "$QUERY" ]; then
      echo -e "${RED}✗${NC} Please provide search query"
      echo "Usage: hecksec-secrets.sh search <query>"
      exit 1
    fi
    
    echo -e "${YELLOW}→${NC} Searching for: $QUERY"
    echo ""
    
    jq -r ".entries[] | select(
      (.label | ascii_downcase | contains(\"${QUERY,,}\")) or
      (.origin | ascii_downcase | contains(\"${QUERY,,}\")) or
      (.username | ascii_downcase | contains(\"${QUERY,,}\"))
    ) | \"  \(.id) - \(.label) (\(.type)) - \(.origin // \"no origin\")\"" "$VAULT_FILE"
    ;;
    
  ref)
    # Generate vault reference string
    ENTRY_ID="${2:-}"
    if [ -z "$ENTRY_ID" ]; then
      echo -e "${RED}✗${NC} Please provide entry ID"
      echo "Usage: hecksec-secrets.sh ref <entry_id>"
      exit 1
    fi
    
    # Get entry details
    LABEL=$(jq -r ".entries[] | select(.id == \"$ENTRY_ID\") | .label" "$VAULT_FILE")
    
    if [ -z "$LABEL" ] || [ "$LABEL" == "null" ]; then
      echo -e "${RED}✗${NC} Entry not found: $ENTRY_ID"
      exit 1
    fi
    
    echo -e "${GREEN}Vault reference:${NC}"
    echo ""
    echo "  HS:$ENTRY_ID"
    echo ""
    echo "Use this reference in configs, scripts, and AI context."
    echo "The actual secret stays encrypted in the vault."
    ;;
    
  open)
    # Open vault web UI
    echo -e "${YELLOW}→${NC} Opening vault web UI..."
    echo ""
    echo "The vault UI should be running at:"
    echo "  http://localhost:5000"
    echo ""
    echo "If not running, start it with:"
    echo "  cd $USB_ROOT/app && ./start.sh"
    
    # Try to open browser
    if command -v open &> /dev/null; then
      open "http://localhost:5000"
    elif command -v xdg-open &> /dev/null; then
      xdg-open "http://localhost:5000"
    fi
    ;;
    
  stats)
    # Show vault statistics
    if [ ! -f "$VAULT_FILE" ]; then
      echo -e "${RED}✗${NC} Vault file not found: $VAULT_FILE"
      exit 1
    fi
    
    echo -e "${YELLOW}→${NC} Vault statistics:"
    echo ""
    
    TOTAL=$(jq '.entries | length' "$VAULT_FILE")
    PASSWORDS=$(jq '[.entries[] | select(.type == "password")] | length' "$VAULT_FILE")
    API_KEYS=$(jq '[.entries[] | select(.type == "api_key")] | length' "$VAULT_FILE")
    SSH_KEYS=$(jq '[.entries[] | select(.type == "ssh_key")] | length' "$VAULT_FILE")
    NOTES=$(jq '[.entries[] | select(.type == "note")] | length' "$VAULT_FILE")
    
    echo "  Total entries: $TOTAL"
    echo "  Passwords: $PASSWORDS"
    echo "  API Keys: $API_KEYS"
    echo "  SSH Keys: $SSH_KEYS"
    echo "  Secure Notes: $NOTES"
    ;;
    
  export-refs)
    # Export all vault references for AI context
    if [ ! -f "$VAULT_FILE" ]; then
      echo -e "${RED}✗${NC} Vault file not found: $VAULT_FILE"
      exit 1
    fi
    
    OUTPUT_FILE="$USB_ROOT/data/vault-references.txt"
    
    echo "# HeckSec Vault References" > "$OUTPUT_FILE"
    echo "# Generated: $(date)" >> "$OUTPUT_FILE"
    echo "# Use these references in configs and AI context" >> "$OUTPUT_FILE"
    echo "" >> "$OUTPUT_FILE"
    
    jq -r '.entries[] | "HS:\(.id)  # \(.label) (\(.type)) - \(.origin // "no origin")"' "$VAULT_FILE" >> "$OUTPUT_FILE"
    
    echo -e "${GREEN}✓${NC} Vault references exported to: $OUTPUT_FILE"
    echo ""
    echo "You can now include this file in AI context bundles."
    echo "It contains NO secrets, only references."
    ;;
    
  help|*)
    echo "HeckSec Secrets CLI - Usage:"
    echo ""
    echo "  hecksec-secrets.sh list              List all vault entries"
    echo "  hecksec-secrets.sh get <id>          Get entry details"
    echo "  hecksec-secrets.sh search <query>    Search vault entries"
    echo "  hecksec-secrets.sh ref <id>          Generate vault reference"
    echo "  hecksec-secrets.sh open              Open vault web UI"
    echo "  hecksec-secrets.sh stats             Show vault statistics"
    echo "  hecksec-secrets.sh export-refs       Export vault references for AI"
    echo ""
    echo "Note: Actual secrets can only be decrypted via the web UI."
    echo "This CLI provides read-only access to metadata."
    ;;
esac

