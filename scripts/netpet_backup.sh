#!/bin/bash
# NetPet Backup - Pull from Potato to Seagate SSD
# Usage: ./netpet_backup.sh [backup|restore|list]

POTATO="root@100.72.32.3"
POTATO_PASS="0pH@n1m"
BACKUP_BASE="/Volumes/Seagate/_backup/netpet"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="$BACKUP_BASE/full_$TIMESTAMP"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

check_seagate() {
    if [ ! -d "/Volumes/Seagate" ]; then
        echo -e "${RED}❌ Seagate drive not mounted!${NC}"
        exit 1
    fi
}

backup() {
    check_seagate
    echo -e "${GREEN}🔮 NetPet Full Backup${NC}"
    echo "================================"
    echo "Target: $BACKUP_DIR"
    echo ""
    
    mkdir -p "$BACKUP_DIR"/{scripts,core,db,data,config}
    
    echo "📦 Pulling scripts..."
    sshpass -p "$POTATO_PASS" scp -r $POTATO:/opt/netpet/scripts/*.py "$BACKUP_DIR/scripts/" 2>/dev/null
    sshpass -p "$POTATO_PASS" scp -r $POTATO:/opt/netpet/scripts/*.sh "$BACKUP_DIR/scripts/" 2>/dev/null
    
    echo "📦 Pulling core modules..."
    sshpass -p "$POTATO_PASS" scp -r $POTATO:/opt/netpet/core/*.py "$BACKUP_DIR/core/" 2>/dev/null
    
    echo "📦 Pulling database (grimoire.db)..."
    sshpass -p "$POTATO_PASS" scp $POTATO:/opt/netpet/db/grimoire.db "$BACKUP_DIR/db/" 2>/dev/null
    
    echo "📦 Pulling data files..."
    sshpass -p "$POTATO_PASS" scp -r $POTATO:/opt/netpet/data/*.json "$BACKUP_DIR/data/" 2>/dev/null
    
    echo "📦 Pulling config..."
    sshpass -p "$POTATO_PASS" scp $POTATO:/opt/netpet/.env "$BACKUP_DIR/config/" 2>/dev/null
    sshpass -p "$POTATO_PASS" scp $POTATO:/opt/netpet/config/*.json "$BACKUP_DIR/config/" 2>/dev/null
    
    # Create restore script
    cat > "$BACKUP_DIR/restore.sh" << 'EOF'
#!/bin/bash
POTATO="root@100.72.32.3"
POTATO_PASS="0pH@n1m"
BACKUP_DIR="$(dirname "$0")"

echo "🔄 Restoring NetPet from backup..."
echo "Source: $BACKUP_DIR"
echo ""

# Stop service first
sshpass -p "$POTATO_PASS" ssh $POTATO "systemctl stop netpet-telegram"

echo "📤 Pushing scripts..."
sshpass -p "$POTATO_PASS" scp -r "$BACKUP_DIR/scripts/"* $POTATO:/opt/netpet/scripts/

echo "📤 Pushing core..."
sshpass -p "$POTATO_PASS" scp -r "$BACKUP_DIR/core/"* $POTATO:/opt/netpet/core/

echo "📤 Pushing database..."
sshpass -p "$POTATO_PASS" scp "$BACKUP_DIR/db/grimoire.db" $POTATO:/opt/netpet/db/

echo "📤 Pushing data..."
sshpass -p "$POTATO_PASS" scp -r "$BACKUP_DIR/data/"* $POTATO:/opt/netpet/data/

# Restart
sshpass -p "$POTATO_PASS" ssh $POTATO "systemctl start netpet-telegram"

echo ""
echo "✅ Restore complete! Test with /help"
EOF
    chmod +x "$BACKUP_DIR/restore.sh"
    
    # Summary
    echo ""
    echo -e "${GREEN}✅ Backup Complete!${NC}"
    echo "================================"
    echo "Location: $BACKUP_DIR"
    du -sh "$BACKUP_DIR"
    echo ""
    echo "To restore: $BACKUP_DIR/restore.sh"
    
    # Update latest symlink
    rm -f "$BACKUP_BASE/latest"
    ln -s "$BACKUP_DIR" "$BACKUP_BASE/latest"
    echo "Symlink: $BACKUP_BASE/latest"
}

restore() {
    check_seagate
    LATEST="$BACKUP_BASE/latest"
    
    if [ ! -d "$LATEST" ]; then
        echo -e "${RED}❌ No backup found at $LATEST${NC}"
        exit 1
    fi
    
    echo -e "${YELLOW}🔄 Restoring from: $LATEST${NC}"
    bash "$LATEST/restore.sh"
}

list_backups() {
    check_seagate
    echo -e "${GREEN}📋 Available Backups:${NC}"
    echo "================================"
    ls -lhd "$BACKUP_BASE"/full_* 2>/dev/null | tail -10
    echo ""
    echo "Latest: $(readlink "$BACKUP_BASE/latest" 2>/dev/null || echo 'none')"
}

case "${1:-backup}" in
    backup)  backup ;;
    restore) restore ;;
    list)    list_backups ;;
    *)       echo "Usage: $0 [backup|restore|list]" ;;
esac

