#!/usr/bin/env bash
# NetPet Smart Sync for Scout - Tries Tailscale first, then local
# Designed for mobile recon device that may be away from home

set -euo pipefail

TAILSCALE_IP="${TAILSCALE_IP:-100.72.32.3}"
LOCAL_IP="${LOCAL_IP:-192.168.1.199}"
API_PORT="${API_PORT:-5055}"
DB_PATH="${DB_PATH:-/opt/netpet/db/grimoire.db}"
LOG_FILE="${LOG_FILE:-/opt/netpet/logs/sync.log}"
DEVICE_NAME="scout"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [$DEVICE_NAME] $*" | tee -a "$LOG_FILE"
}

try_sync() {
    local ip="$1"
    local name="$2"
    
    if ! timeout 2 bash -c "echo >/dev/tcp/$ip/$API_PORT" 2>/dev/null; then
        log "❌ Cannot reach $name ($ip:$API_PORT)"
        return 1
    fi
    
    log "✅ Connected to $name ($ip)"
    
    if [[ -f /opt/netpet/core/db_sync.py ]]; then
        python3 /opt/netpet/core/db_sync.py sync --master "http://$ip:$API_PORT" --db "$DB_PATH"
    else
        log "⚠️ db_sync.py not found, skipping full sync"
    fi
    return $?
}

log "🔄 Starting smart sync..."

if try_sync "$TAILSCALE_IP" "Tailscale"; then
    log "✅ Synced via Tailscale"
    exit 0
fi

if try_sync "$LOCAL_IP" "Local"; then
    log "✅ Synced via Local"
    exit 0
fi

log "⚠️ Could not sync - queuing for later"
echo "$(date -Iseconds)" >> /opt/netpet/logs/sync_pending.log
exit 1

