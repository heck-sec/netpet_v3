#!/bin/bash
# NetPet IP Address Migration Script
# Updates all references from 192.168.1.199 to 192.168.1.199

set -euo pipefail

OLD_IP="192.168.1.199"
NEW_IP="192.168.1.199"

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "🔄 NetPet IP Migration: $OLD_IP → $NEW_IP"
echo ""

# =====================================================
#  FIND FILES TO UPDATE
# =====================================================
echo "🔍 Searching for files containing $OLD_IP..."

# Find all files (excluding hidden, backups, and binary files)
FILES=$(grep -rl "$OLD_IP" /opt/netpet /root/netpet 2>/dev/null | \
  grep -v ".git" | \
  grep -v ".db" | \
  grep -v ".log" | \
  grep -v "backup" | \
  grep -v ".pyc" || true)

if [ -z "$FILES" ]; then
  echo -e "${GREEN}✅ No files found with $OLD_IP${NC}"
  exit 0
fi

echo -e "${YELLOW}Found files to update:${NC}"
echo "$FILES" | while read -r file; do
  echo "  - $file"
done
echo ""

# =====================================================
#  BACKUP
# =====================================================
BACKUP_DIR="/opt/netpet/backups/ip_migration_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"

echo "💾 Creating backups in $BACKUP_DIR..."
echo "$FILES" | while read -r file; do
  if [ -f "$file" ]; then
    # Preserve directory structure
    target_dir="$BACKUP_DIR/$(dirname "$file")"
    mkdir -p "$target_dir"
    cp "$file" "$target_dir/"
  fi
done
echo -e "${GREEN}✅ Backups created${NC}"
echo ""

# =====================================================
#  UPDATE FILES
# =====================================================
echo "🔧 Updating IP addresses..."

updated_count=0

echo "$FILES" | while read -r file; do
  if [ -f "$file" ]; then
    # Check if file contains the old IP
    if grep -q "$OLD_IP" "$file"; then
      # Create backup with .bak extension
      cp "$file" "${file}.bak"
      
      # Replace IP address
      sed -i "s/$OLD_IP/$NEW_IP/g" "$file"
      
      # Verify change
      if grep -q "$NEW_IP" "$file"; then
        echo -e "  ${GREEN}✓${NC} Updated: $file"
        ((updated_count++)) || true
      else
        echo -e "  ${RED}✗${NC} Failed: $file"
      fi
    fi
  fi
done

echo ""
echo -e "${GREEN}✅ Updated $updated_count files${NC}"
echo ""

# =====================================================
#  SPECIFIC FILE UPDATES
# =====================================================
echo "🎯 Checking specific configuration files..."

# Update network diagnostics on both devices
for device_path in "/opt/netpet/rules/network_diagnostics.sh" "/root/netpet/crown/auto_investigate.sh"; do
  if [ -f "$device_path" ]; then
    if grep -q "$OLD_IP" "$device_path"; then
      sed -i "s/$OLD_IP/$NEW_IP/g" "$device_path"
      echo -e "  ${GREEN}✓${NC} Updated: $device_path"
    fi
  fi
done

# Update classify_devices.sh
for classify_path in "/root/netpet/tests/classify_devices.sh" "/root/netpet/netpet/tests/classify_devices.sh"; do
  if [ -f "$classify_path" ]; then
    if grep -q "192.168.1.199" "$classify_path"; then
      sed -i "s/192.168.1.199/192.168.1.199/g" "$classify_path"
      sed -i "s/'192.168.1.199'/'192.168.1.199'/g" "$classify_path"
      echo -e "  ${GREEN}✓${NC} Updated: $classify_path"
    fi
  fi
done

echo ""

# =====================================================
#  VERIFY CHANGES
# =====================================================
echo "🔍 Verifying changes..."

remaining=$(grep -rl "$OLD_IP" /opt/netpet /root/netpet 2>/dev/null | \
  grep -v ".git" | \
  grep -v ".db" | \
  grep -v ".log" | \
  grep -v "backup" | \
  grep -v ".bak" | \
  grep -v ".pyc" || true)

if [ -z "$remaining" ]; then
  echo -e "${GREEN}✅ All references updated successfully!${NC}"
else
  echo -e "${YELLOW}⚠️  Some files still contain $OLD_IP:${NC}"
  echo "$remaining" | while read -r file; do
    echo "  - $file"
  done
fi

echo ""

# =====================================================
#  CLEANUP
# =====================================================
echo "🧹 Cleanup options:"
echo "  - Backups saved to: $BACKUP_DIR"
echo "  - .bak files created alongside originals"
echo ""
echo "To remove .bak files: find /opt/netpet /root/netpet -name '*.bak' -delete"
echo "To restore from backup: cp -r $BACKUP_DIR/* /"
echo ""

# =====================================================
#  RESTART SERVICES
# =====================================================
echo "🔄 Recommended next steps:"
echo "  1. Restart cron jobs: sudo systemctl restart cron"
echo "  2. Restart n8n: docker restart n8n"
echo "  3. Test connectivity: ping $NEW_IP"
echo "  4. Sync to other device: rsync -avz /opt/netpet/ user@otherdevice:/opt/netpet/"
echo ""

echo -e "${GREEN}✅ Migration complete!${NC}"

