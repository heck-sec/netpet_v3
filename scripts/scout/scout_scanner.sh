#!/usr/bin/env bash
# NetPet Scout Scanner - RF-capable recon device
# Based on pizero_scanner.sh but with RF/Zigbee capabilities
# Hardware: YS1 (YARD Stick One), CC2531 Zigbee, 2x WiFi adapters

set -euo pipefail
IFS=$'\n\t'

# -------------------------
# CONFIG
# -------------------------
POTATO_IP="${POTATO_IP:-192.168.1.199}"
TAILSCALE_IP="${TAILSCALE_IP:-100.72.32.3}"
API_PORT="${API_PORT:-5055}"

HEARTBEAT_URL="http://$POTATO_IP:$API_PORT/api/heartbeat"
SCAN_URL="http://$POTATO_IP:$API_PORT/api/scan/ingest"

DB_PATH="${DB_PATH:-/opt/netpet/db/grimoire.db}"
LOG_DIR="${LOG_DIR:-/opt/netpet/logs}"
STEALTH_DIR="${STEALTH_DIR:-/var/tmp/netpet/stealth}"
DEVICE_NAME="${DEVICE_NAME:-scout}"
API_KEY="${API_KEY:-netpet_ritual_key_2025}"

CURL_OPTS="${CURL_OPTS:--sS --max-time 10}"

STEALTH_MODE=false
RF_SCAN=false
ZIGBEE_SCAN=false

# -------------------------
# ARGS
# -------------------------
while [[ $# -gt 0 ]]; do
  case "$1" in
    --stealth) STEALTH_MODE=true ;;
    --rf) RF_SCAN=true ;;
    --zigbee) ZIGBEE_SCAN=true ;;
    -h|--help)
      echo "Usage: $0 [--stealth] [--rf] [--zigbee]"
      exit 0
      ;;
    *) shift ;;
  esac
  shift 2>/dev/null || true
done

# -------------------------
# LOGGING
# -------------------------
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/scanner_$(date +%Y%m%d).log"

log() {
  printf '[%s] %s\n' "$(date -Iseconds)" "$1" | tee -a "$LOG_FILE" >&2
}

# -------------------------
# HEARTBEAT
# -------------------------
send_heartbeat() {
  local ip ts payload
  ip="$(hostname -I 2>/dev/null | awk '{print $1}' || echo "unknown")"
  ts="$(date -Iseconds)"

  payload=$(jq -n \
    --arg device "$DEVICE_NAME" \
    --arg ip "$ip" \
    --arg ts "$ts" \
    --arg role "recon" \
    '{device:$device,ip:$ip,timestamp:$ts,status:"online",role:$role,capabilities:["wifi","ble","rf","zigbee"]}')

  if curl $CURL_OPTS -X POST "$HEARTBEAT_URL" \
        -H "Content-Type: application/json" \
        -H "X-API-Key: $API_KEY" \
        -d "$payload" >/dev/null 2>&1; then
    log "💓 Heartbeat sent"
  else
    log "⚠️  Heartbeat failed"
  fi
}

# -------------------------
# NETWORK SCAN (ARP)
# -------------------------
scan_network() {
  log "🔍 Starting network scan..."
  local timestamp payload
  timestamp="$(date -Iseconds)"

  payload=$(jq -n \
    --arg source "$DEVICE_NAME" \
    --arg timestamp "$timestamp" \
    '{source:$source,timestamp:$timestamp,scan_count:0,scans:[]}')

  if ! command -v arp-scan >/dev/null 2>&1; then
    log "⚠️  arp-scan not installed"
    echo "$payload"
    return
  fi

  while IFS= read -r line; do
    [[ "$line" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+ ]] || continue
    ip="$(awk '{print $1}' <<<"$line")"
    mac="$(awk '{print $2}' <<<"$line" | tr '[:lower:]' '[:upper:]')"
    vendor="$(echo "$line" | sed -E 's/^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+[[:space:]]+[0-9a-fA-F:]+[[:space:]]+//')"

    dev_json=$(jq -n \
      --arg ip "$ip" --arg mac "$mac" --arg vendor "$vendor" \
      --arg ts "$timestamp" --arg scanner "$DEVICE_NAME" \
      '{ip:$ip,mac:$mac,vendor:$vendor,timestamp:$ts,scanner:$scanner}')

    payload=$(jq --argjson dev "$dev_json" '.scan_count += 1 | .scans += [$dev]' <<<"$payload")
  done < <(sudo /usr/sbin/arp-scan --localnet --plain 2>/dev/null || true)

  echo "$payload"
}

# -------------------------
# SEND TO POTATO
# -------------------------
send_to_potato() {
  local payload="$1"
  # Try local first, then Tailscale
  for ip in "$POTATO_IP" "$TAILSCALE_IP"; do
    if curl $CURL_OPTS -X POST "http://$ip:$API_PORT/api/scan/ingest" \
        -H "Content-Type: application/json" \
        -H "X-API-Key: $API_KEY" \
        -d "$payload" >/dev/null 2>&1; then
      log "✅ Scan sent to Potato ($ip)"
      return 0
    fi
  done
  log "❌ Failed to send to Potato"
  return 1
}

# -------------------------
# MAIN
# -------------------------
main() {
  log "🚀 Scout Scanner starting (stealth: $STEALTH_MODE)"
  send_heartbeat
  payload="$(scan_network)"
  send_to_potato "$payload"
  log "✅ Scan complete"
}

main

