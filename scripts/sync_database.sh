#!/bin/bash
# NetPet Database Sync Script
# Syncs grimoire.db between Pi Zero and Le Potato
# Handles bidirectional sync with conflict resolution

set -euo pipefail

# =====================================================
#  CONFIGURATION
# =====================================================
PIZERO_HOST="phenomenaut@pizero.local"
PIZERO_IP="192.168.1.83"
POTATO_HOST="root@lepotato.local"
POTATO_IP="192.168.1.199"

DB_PATH="/opt/netpet/db/grimoire.db"
BACKUP_DIR="/opt/netpet/db/backups"
SYNC_LOG="/opt/netpet/logs/sync.log"

# Determine which device we're on
HOSTNAME=$(hostname)
if [[ "$HOSTNAME" == *"pizero"* ]]; then
  LOCAL_DEVICE="pizero"
  REMOTE_DEVICE="potato"
  REMOTE_HOST="$POTATO_HOST"
  REMOTE_IP="$POTATO_IP"
elif [[ "$HOSTNAME" == *"lepotato"* ]] || [[ "$HOSTNAME" == *"potato"* ]]; then
  LOCAL_DEVICE="potato"
  REMOTE_DEVICE="pizero"
  REMOTE_HOST="$PIZERO_HOST"
  REMOTE_IP="$PIZERO_IP"
else
  echo "❌ Unknown device: $HOSTNAME"
  exit 1
fi

# =====================================================
#  LOGGING
# =====================================================
mkdir -p "$(dirname "$SYNC_LOG")"
mkdir -p "$BACKUP_DIR"

log() {
  echo "[$(date -Iseconds)] $1" | tee -a "$SYNC_LOG"
}

# =====================================================
#  CHECK CONNECTIVITY
# =====================================================
check_connectivity() {
  log "🔍 Checking connectivity to $REMOTE_DEVICE..."
  
  if ! ping -c 1 -W 2 "$REMOTE_IP" &>/dev/null; then
    log "❌ Cannot reach $REMOTE_DEVICE at $REMOTE_IP"
    return 1
  fi
  
  if ! ssh -o ConnectTimeout=5 -o BatchMode=yes "$REMOTE_HOST" "echo 'connected'" &>/dev/null; then
    log "❌ SSH connection to $REMOTE_DEVICE failed"
    return 1
  fi
  
  log "✅ Connected to $REMOTE_DEVICE"
  return 0
}

# =====================================================
#  BACKUP DATABASE
# =====================================================
backup_database() {
  local backup_file="$BACKUP_DIR/grimoire_$(date +%Y%m%d_%H%M%S).db"
  
  if [ -f "$DB_PATH" ]; then
    cp "$DB_PATH" "$backup_file"
    log "💾 Backup created: $backup_file"
    
    # Keep only last 10 backups
    ls -t "$BACKUP_DIR"/grimoire_*.db | tail -n +11 | xargs -r rm
  else
    log "⚠️  No database to backup"
  fi
}

# =====================================================
#  GET DATABASE MODIFICATION TIME
# =====================================================
get_db_mtime() {
  local host="$1"
  local path="$2"
  
  if [ "$host" = "local" ]; then
    stat -c %Y "$path" 2>/dev/null || echo 0
  else
    ssh "$host" "stat -c %Y $path 2>/dev/null || echo 0"
  fi
}

# =====================================================
#  SYNC STRATEGY
# =====================================================
determine_sync_direction() {
  local local_mtime=$(get_db_mtime "local" "$DB_PATH")
  local remote_mtime=$(get_db_mtime "$REMOTE_HOST" "$DB_PATH")
  
  log "📊 Local DB modified: $(date -d @$local_mtime 2>/dev/null || echo 'never')"
  log "📊 Remote DB modified: $(date -d @$remote_mtime 2>/dev/null || echo 'never')"
  
  if [ $local_mtime -gt $remote_mtime ]; then
    echo "push"
  elif [ $remote_mtime -gt $local_mtime ]; then
    echo "pull"
  else
    echo "none"
  fi
}

# =====================================================
#  PUSH DATABASE TO REMOTE
# =====================================================
push_database() {
  log "📤 Pushing database to $REMOTE_DEVICE..."
  
  # Backup remote database first
  ssh "$REMOTE_HOST" "mkdir -p $BACKUP_DIR && cp $DB_PATH $BACKUP_DIR/grimoire_sync_$(date +%Y%m%d_%H%M%S).db 2>/dev/null || true"
  
  # Push database
  rsync -avz --progress "$DB_PATH" "$REMOTE_HOST:$DB_PATH"
  
  if [ $? -eq 0 ]; then
    log "✅ Database pushed successfully"
    
    # Log sync in database
    sqlite3 "$DB_PATH" <<SQL
INSERT INTO sync_metadata (device_name, last_sync, sync_direction, status)
VALUES ('$REMOTE_DEVICE', CURRENT_TIMESTAMP, 'push', 'success');
SQL
    return 0
  else
    log "❌ Failed to push database"
    return 1
  fi
}

# =====================================================
#  PULL DATABASE FROM REMOTE
# =====================================================
pull_database() {
  log "📥 Pulling database from $REMOTE_DEVICE..."
  
  # Backup local database first
  backup_database
  
  # Pull database
  rsync -avz --progress "$REMOTE_HOST:$DB_PATH" "$DB_PATH"
  
  if [ $? -eq 0 ]; then
    log "✅ Database pulled successfully"
    
    # Log sync in database
    sqlite3 "$DB_PATH" <<SQL
INSERT INTO sync_metadata (device_name, last_sync, sync_direction, status)
VALUES ('$REMOTE_DEVICE', CURRENT_TIMESTAMP, 'pull', 'success');
SQL
    return 0
  else
    log "❌ Failed to pull database"
    return 1
  fi
}

# =====================================================
#  MERGE DATABASES (ADVANCED)
# =====================================================
merge_databases() {
  log "🔀 Merging databases (experimental)..."
  
  # This is a placeholder for future implementation
  # For now, we use simple timestamp-based sync
  
  log "⚠️  Merge not implemented yet - using timestamp-based sync"
  
  local direction=$(determine_sync_direction)
  
  case $direction in
    push)
      push_database
      ;;
    pull)
      pull_database
      ;;
    none)
      log "✅ Databases are in sync"
      ;;
  esac
}

# =====================================================
#  VERIFY DATABASE INTEGRITY
# =====================================================
verify_database() {
  log "🔍 Verifying database integrity..."
  
  if ! sqlite3 "$DB_PATH" "PRAGMA integrity_check;" | grep -q "ok"; then
    log "❌ Database integrity check failed!"
    return 1
  fi
  
  log "✅ Database integrity verified"
  return 0
}

# =====================================================
#  MAIN EXECUTION
# =====================================================
main() {
  log "🚀 NetPet Database Sync starting..."
  log "📍 Local device: $LOCAL_DEVICE"
  log "📍 Remote device: $REMOTE_DEVICE"
  
  # Check connectivity
  if ! check_connectivity; then
    log "❌ Sync aborted - no connectivity"
    exit 1
  fi
  
  # Backup local database
  backup_database
  
  # Verify local database
  if ! verify_database; then
    log "❌ Local database is corrupted - aborting sync"
    exit 1
  fi
  
  # Determine sync direction
  direction=$(determine_sync_direction)
  log "🎯 Sync direction: $direction"
  
  case $direction in
    push)
      push_database
      ;;
    pull)
      pull_database
      ;;
    none)
      log "✅ Databases are already in sync"
      ;;
  esac
  
  # Verify after sync
  verify_database
  
  log "✅ Sync complete"
}

# Parse arguments
case "${1:-}" in
  --push)
    check_connectivity && backup_database && push_database
    ;;
  --pull)
    check_connectivity && backup_database && pull_database
    ;;
  --merge)
    check_connectivity && backup_database && merge_databases
    ;;
  --verify)
    verify_database
    ;;
  *)
    main
    ;;
esac

