#!/bin/bash
# HeckSec Device Registration
# Registers the current machine in the device registry

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USB_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
DB_PATH="$USB_ROOT/data/hecksec.db"
MANIFEST_DIR="$USB_ROOT/data/device_manifests"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}╔════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║     HeckSec Device Registration        ║${NC}"
echo -e "${BLUE}╚════════════════════════════════════════╝${NC}"
echo ""

# =====================================================
#  GATHER DEVICE INFORMATION
# =====================================================

echo -e "${YELLOW}→${NC} Gathering device information..."

# Generate device ID
DEVICE_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')

# Get hostname
HOSTNAME=$(hostname)

# Detect OS
if [[ "$OSTYPE" == "darwin"* ]]; then
  OS="darwin"
  OS_VERSION=$(sw_vers -productVersion)
  ARCH=$(uname -m)
  
  # Get primary MAC address (en0 usually)
  PRIMARY_MAC=$(ifconfig en0 | awk '/ether/{print $2}')
  PRIMARY_IP=$(ifconfig en0 | awk '/inet /{print $2}')
  
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
  OS="linux"
  OS_VERSION=$(cat /etc/os-release | grep VERSION_ID | cut -d'"' -f2)
  ARCH=$(uname -m)
  
  # Get primary MAC address
  PRIMARY_MAC=$(ip link show | awk '/ether/{print $2; exit}')
  PRIMARY_IP=$(ip addr show | awk '/inet /{print $2; exit}' | cut -d'/' -f1)
  
else
  OS="unknown"
  OS_VERSION="unknown"
  ARCH=$(uname -m)
  PRIMARY_MAC="unknown"
  PRIMARY_IP="unknown"
fi

# Get SSH public key fingerprints
SSH_FINGERPRINTS="[]"
if [ -d "$HOME/.ssh" ]; then
  FINGERPRINTS=$(find "$HOME/.ssh" -name "*.pub" -exec ssh-keygen -lf {} \; 2>/dev/null | awk '{print $2}' | jq -R . | jq -s . || echo "[]")
  SSH_FINGERPRINTS="$FINGERPRINTS"
fi

echo -e "${GREEN}✓${NC} Device ID: $DEVICE_ID"
echo -e "${GREEN}✓${NC} Hostname: $HOSTNAME"
echo -e "${GREEN}✓${NC} OS: $OS $OS_VERSION ($ARCH)"
echo -e "${GREEN}✓${NC} MAC: $PRIMARY_MAC"
echo -e "${GREEN}✓${NC} IP: $PRIMARY_IP"
echo ""

# =====================================================
#  PROMPT FOR ADDITIONAL INFO
# =====================================================

echo -e "${YELLOW}→${NC} Please provide additional information:"
echo ""

read -p "Device role (workstation/server/netpet-node/other): " ROLE
ROLE=${ROLE:-workstation}

read -p "Location (home/office/datacenter/other): " LOCATION
LOCATION=${LOCATION:-home}

read -p "Notes (optional): " NOTES

# Build roles JSON array
ROLES="[\"$ROLE\"]"

# =====================================================
#  CHECK IF DEVICE ALREADY REGISTERED
# =====================================================

if [ -f "$DB_PATH" ]; then
  EXISTING=$(sqlite3 "$DB_PATH" "SELECT id FROM devices WHERE hostname='$HOSTNAME' OR primary_mac='$PRIMARY_MAC';" 2>/dev/null || echo "")
  
  if [ -n "$EXISTING" ]; then
    echo ""
    echo -e "${YELLOW}⚠${NC}  Device already registered with ID: $EXISTING"
    read -p "Update existing record? (y/n): " UPDATE
    
    if [[ "$UPDATE" == "y" ]]; then
      DEVICE_ID="$EXISTING"
      
      sqlite3 "$DB_PATH" <<SQL
UPDATE devices SET
  hostname='$HOSTNAME',
  os='$OS',
  os_version='$OS_VERSION',
  architecture='$ARCH',
  primary_mac='$PRIMARY_MAC',
  primary_ip='$PRIMARY_IP',
  ssh_pubkey_fingerprints='$SSH_FINGERPRINTS',
  roles='$ROLES',
  location='$LOCATION',
  last_seen=CURRENT_TIMESTAMP,
  notes='$NOTES'
WHERE id='$DEVICE_ID';
SQL
      
      echo -e "${GREEN}✓${NC} Device record updated"
    else
      echo "Registration cancelled"
      exit 0
    fi
  else
    # Insert new device
    sqlite3 "$DB_PATH" <<SQL
INSERT INTO devices (
  id, hostname, os, os_version, architecture,
  primary_mac, primary_ip, ssh_pubkey_fingerprints,
  roles, location, notes
) VALUES (
  '$DEVICE_ID', '$HOSTNAME', '$OS', '$OS_VERSION', '$ARCH',
  '$PRIMARY_MAC', '$PRIMARY_IP', '$SSH_FINGERPRINTS',
  '$ROLES', '$LOCATION', '$NOTES'
);
SQL
    
    echo -e "${GREEN}✓${NC} Device registered successfully"
  fi
else
  echo -e "${RED}✗${NC} Database not found at $DB_PATH"
  echo "Please run the initialization script first"
  exit 1
fi

# =====================================================
#  CREATE DEVICE MANIFEST
# =====================================================

mkdir -p "$MANIFEST_DIR"

MANIFEST_FILE="$MANIFEST_DIR/${DEVICE_ID}.json"

cat > "$MANIFEST_FILE" <<JSON
{
  "id": "$DEVICE_ID",
  "hostname": "$HOSTNAME",
  "os": "$OS",
  "os_version": "$OS_VERSION",
  "architecture": "$ARCH",
  "primary_mac": "$PRIMARY_MAC",
  "primary_ip": "$PRIMARY_IP",
  "ssh_fingerprints": $SSH_FINGERPRINTS,
  "roles": $ROLES,
  "location": "$LOCATION",
  "notes": "$NOTES",
  "registered_at": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")",
  "last_seen": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
}
JSON

echo -e "${GREEN}✓${NC} Device manifest created: $MANIFEST_FILE"

# =====================================================
#  CREATE JOURNAL ENTRY
# =====================================================

JOURNAL_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
TODAY=$(date +"%Y-%m-%d")

sqlite3 "$DB_PATH" <<SQL
INSERT INTO journal_entries (
  id, entry_date, device_id, entry_type, title, content, tags
) VALUES (
  '$JOURNAL_ID',
  '$TODAY',
  '$DEVICE_ID',
  'auto',
  'Device Registered',
  'Device $HOSTNAME registered in HeckSec system',
  '["registration", "auto"]'
);
SQL

echo -e "${GREEN}✓${NC} Journal entry created"
echo ""
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo -e "${GREEN}  Device registration complete!${NC}"
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo ""
echo "Device ID: $DEVICE_ID"
echo "Manifest: $MANIFEST_FILE"
echo ""

