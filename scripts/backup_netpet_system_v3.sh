#!/bin/bash
# NetPet V3 Backup Script
# Backs up all V3 files with timestamp

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/opt/netpet/_backups/v3_${TIMESTAMP}"

echo "======================================================================"
echo "🔮 NetPet V3 Backup"
echo "======================================================================"
echo ""
echo "Creating backup at: $BACKUP_DIR"
echo ""

# Create backup directory
mkdir -p "$BACKUP_DIR"

# Core V3 files
echo "📦 Backing up core files..."
cp /opt/netpet/scripts/telegram_bot.py "$BACKUP_DIR/telegram_bot_v3.py"
cp /opt/netpet/scripts/hardware_detector.py "$BACKUP_DIR/"
cp /opt/netpet/scripts/module_loader.py "$BACKUP_DIR/"

# Support files
echo "📦 Backing up support files..."
cp /opt/netpet/scripts/telegram_polling_daemon.py "$BACKUP_DIR/"
cp /opt/netpet/scripts/netpet_notifier.py "$BACKUP_DIR/"
cp /opt/netpet/scripts/lepotato_scanner.sh "$BACKUP_DIR/"

# Data files
echo "📦 Backing up data..."
if [ -f /opt/netpet/data/capabilities.json ]; then
    cp /opt/netpet/data/capabilities.json "$BACKUP_DIR/"
fi

# Database
echo "📦 Backing up database..."
if [ -f /opt/netpet/db/grimoire.db ]; then
    cp /opt/netpet/db/grimoire.db "$BACKUP_DIR/grimoire_backup.db"
fi

# Create README
cat > "$BACKUP_DIR/README.md" << 'EOF'
# NetPet V3 Backup

## Files Included

**Core V3 System:**
- telegram_bot_v3.py - Main bot (hardware-aware)
- hardware_detector.py - Hardware scanning
- module_loader.py - Module management

**Support:**
- telegram_polling_daemon.py - Polling service
- netpet_notifier.py - Auto-notifications
- lepotato_scanner.sh - WiFi scanner

**Data:**
- capabilities.json - Hardware capabilities
- grimoire_backup.db - Device database

## Restore Instructions

To restore this backup:

```bash
# Stop service
sudo systemctl stop netpet-telegram

# Restore files
sudo cp telegram_bot_v3.py /opt/netpet/scripts/telegram_bot.py
sudo cp hardware_detector.py /opt/netpet/scripts/
sudo cp module_loader.py /opt/netpet/scripts/

# Restore data
sudo cp capabilities.json /opt/netpet/data/

# Restart service
sudo systemctl start netpet-telegram
```

## Version Info

- Backup Date: $(date)
- NetPet Version: V3 (Modular & Hardware-Aware)
- Hardware: 3 WiFi, 0 BLE, 1 BLE Sniffer
EOF

# Create version file
cat > "$BACKUP_DIR/VERSION.txt" << EOF
NetPet V3 - Modular & Hardware-Aware
Backup created: $TIMESTAMP

Features:
- Hardware auto-detection
- Modular command system
- Adaptive capabilities
- BLE sniffer support

Commands:
- /capabilities - Show hardware
- /help - Available commands
- /reload - Rescan hardware
- /devices, /wifi, /info, /stats, /classify
EOF

echo ""
echo "======================================================================"
echo "✅ Backup Complete!"
echo "======================================================================"
echo ""
echo "Location: $BACKUP_DIR"
echo ""
echo "Files backed up:"
ls -lh "$BACKUP_DIR"
echo ""
echo "💾 To restore: bash $BACKUP_DIR/restore.sh"
echo ""

# Create quick restore script
cat > "$BACKUP_DIR/restore.sh" << 'RESTORE'
#!/bin/bash
echo "🔄 Restoring NetPet V3..."
echo ""

# Stop service
echo "Stopping service..."
sudo systemctl stop netpet-telegram

# Backup current before restoring
CURRENT_BACKUP="/opt/netpet/backups/pre_restore_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$CURRENT_BACKUP"
cp /opt/netpet/scripts/telegram_bot.py "$CURRENT_BACKUP/" 2>/dev/null
cp /opt/netpet/scripts/hardware_detector.py "$CURRENT_BACKUP/" 2>/dev/null
cp /opt/netpet/scripts/module_loader.py "$CURRENT_BACKUP/" 2>/dev/null
echo "✅ Current version backed up to: $CURRENT_BACKUP"
echo ""

# Restore files
echo "Restoring files..."
BACKUP_DIR="$(dirname "$0")"
sudo cp "$BACKUP_DIR/telegram_bot_v3.py" /opt/netpet/scripts/telegram_bot.py
sudo cp "$BACKUP_DIR/hardware_detector.py" /opt/netpet/scripts/
sudo cp "$BACKUP_DIR/module_loader.py" /opt/netpet/scripts/

if [ -f "$BACKUP_DIR/capabilities.json" ]; then
    sudo cp "$BACKUP_DIR/capabilities.json" /opt/netpet/data/
fi

# Make executable
sudo chmod +x /opt/netpet/scripts/*.py

echo "✅ Files restored"
echo ""

# Restart service
echo "Restarting service..."
sudo systemctl start netpet-telegram
sudo systemctl status netpet-telegram

echo ""
echo "✅ Restore complete!"
echo "Test with: /help in Telegram"
RESTORE

chmod +x "$BACKUP_DIR/restore.sh"

echo "🔮 Backup saved! You're safe now!"
