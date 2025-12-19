#!/bin/bash
# NetPet Le Potato Enhanced Scanner
# Scans network only when Pi Zero is offline (failover mode)
# Processes incoming scans from Zero and manages review queue

set -euo pipefail

# =====================================================
#  CONFIGURATION
# =====================================================
PIZERO_IP="${PIZERO_IP:-192.168.1.83}"
DB_PATH="/opt/netpet/db/grimoire.db"
LOG_DIR="/opt/netpet/logs"
DEVICE_NAME="lepotato"

# Telegram (from environment variables)
TELEGRAM_BOT_TOKEN="${TELEGRAM_BOT_TOKEN:-}"
TELEGRAM_CHAT_ID="${TELEGRAM_CHAT_ID:-}"

# Heartbeat timeout (seconds)
HEARTBEAT_TIMEOUT=180

# SQLite timeout for busy database (milliseconds)
SQLITE_TIMEOUT=30000

# =====================================================
#  LOGGING
# =====================================================
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/scanner_$(date +%Y%m%d).log"

# Log to file only (not stdout) during scans to keep JSON clean
log() {
  echo "[$(date -Iseconds)] $1" >> "$LOG_FILE"
}

# Log to both file and stderr (not stdout) for main script output
log_main() {
  echo "[$(date -Iseconds)] $1" | tee -a "$LOG_FILE" >&2
}

# Run sqlite3 with timeout to handle busy database
sqlite_run() {
  sqlite3 -cmd ".timeout $SQLITE_TIMEOUT" "$DB_PATH" "$@"
}

# =====================================================
#  CHECK ZERO STATUS
# =====================================================
check_zero_status() {
  # Check if Zero sent heartbeat recently
  if [ ! -f "$DB_PATH" ]; then
    echo "offline"
    return
  fi
  
  local last_heartbeat=$(sqlite_run \
    "SELECT last_seen FROM heartbeats WHERE device_name='pizero' ORDER BY last_seen DESC LIMIT 1;" 2>/dev/null || echo "")
  
  if [ -z "$last_heartbeat" ]; then
    echo "offline"
    return
  fi
  
  # Calculate seconds since last heartbeat
  local last_ts=$(date -d "$last_heartbeat" +%s 2>/dev/null || echo 0)
  local now_ts=$(date +%s)
  local diff=$((now_ts - last_ts))
  
  if [ $diff -gt $HEARTBEAT_TIMEOUT ]; then
    echo "offline"
  else
    echo "online"
  fi
}

# =====================================================
#  GET CURRENT MODE
# =====================================================
get_mode() {
  local zero_status=$(check_zero_status)
  
  if [ "$zero_status" = "online" ]; then
    echo "core"
  else
    echo "scout"
  fi
}

# =====================================================
#  UPDATE MODE IN DATABASE
# =====================================================
update_mode() {
  local new_mode="$1"
  
  sqlite_run "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES ('mode', '$new_mode', CURRENT_TIMESTAMP);"
  
  log "Mode updated to: $new_mode"
}

# =====================================================
#  NETWORK SCAN (ARP - connected devices only)
# =====================================================
scan_network_arp() {
  local timestamp=$(date -Iseconds)
  local devices=""
  local count=0

  while IFS= read -r line; do
    if [[ $line =~ ^([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)[[:space:]]+([0-9a-fA-F:]+)[[:space:]]+(.*) ]]; then
      local ip="${BASH_REMATCH[1]}"
      local mac="${BASH_REMATCH[2]}"
      local vendor="${BASH_REMATCH[3]}"

      # Clean vendor field - escape quotes and remove problematic chars
      vendor=$(echo "$vendor" | sed 's/[^a-zA-Z0-9 ._-]//g' | sed 's/"/\\"/g')

      # Get OUI
      local oui=$(echo "$mac" | cut -d: -f1-3 | tr '[:lower:]' '[:upper:]')

      # Try to get hostname
      local hostname=$(timeout 2 nslookup "$ip" 2>/dev/null | grep "name =" | awk '{print $4}' | sed 's/\.$//' || echo "unknown")
      hostname=$(echo "$hostname" | sed 's/[^a-zA-Z0-9._-]//g' | sed 's/"/\\"/g')

      # Add comma if not first device
      if [ $count -gt 0 ]; then
        devices="$devices,"
      fi

      # Build device JSON
      devices="$devices{\"ip\":\"$ip\",\"mac\":\"$mac\",\"vendor\":\"$vendor\",\"oui\":\"$oui\",\"hostname\":\"$hostname\",\"timestamp\":\"$timestamp\",\"interface\":\"ethernet\",\"protocol\":\"arp\",\"scanner\":\"$DEVICE_NAME\"}"
      count=$((count + 1))
    fi
  done < <(sudo arp-scan --localnet --plain 2>/dev/null)

  echo "$devices"
  return $count
}

# =====================================================
#  WIFI SCAN (iw scan - nearby APs)
# =====================================================
scan_wifi_aps() {
  local timestamp=$(date -Iseconds)
  local devices=""
  local count=0

  # Get first available wifi interface
  local wifi_iface=$(iw dev 2>/dev/null | grep Interface | head -1 | awk '{print $2}')

  if [ -z "$wifi_iface" ]; then
    log "No WiFi interface found"
    echo ""
    return 0
  fi

  # Run iw scan and parse results
  local current_bssid=""
  local current_ssid=""
  local current_signal=""
  local current_channel=""
  local current_freq=""

  while IFS= read -r line; do
    if [[ $line =~ ^BSS[[:space:]]([0-9a-fA-F:]+) ]]; then
      # Save previous AP if exists
      if [ -n "$current_bssid" ]; then
        if [ $count -gt 0 ]; then
          devices="$devices,"
        fi
        local uid=$(echo "$current_bssid" | tr -d ':' | tail -c 5)
        local ssid_clean=$(echo "$current_ssid" | sed 's/[^a-zA-Z0-9 ._-]//g' | sed 's/"/\\"/g')
        devices="$devices{\"mac\":\"$current_bssid\",\"uid\":\"$uid\",\"ssid\":\"$ssid_clean\",\"signal_strength\":\"$current_signal\",\"channel\":\"$current_channel\",\"frequency\":\"$current_freq\",\"timestamp\":\"$timestamp\",\"protocol\":\"wifi\",\"device_type\":\"ap\",\"scanner\":\"$DEVICE_NAME\"}"
        count=$((count + 1))
      fi

      # Start new AP
      current_bssid=$(echo "${BASH_REMATCH[1]}" | tr '[:lower:]' '[:upper:]')
      current_ssid=""
      current_signal=""
      current_channel=""
      current_freq=""

    elif [[ $line =~ SSID:[[:space:]]*(.*) ]]; then
      current_ssid="${BASH_REMATCH[1]}"
    elif [[ $line =~ signal:[[:space:]]*([-0-9.]+) ]]; then
      current_signal="${BASH_REMATCH[1]}"
    elif [[ $line =~ freq:[[:space:]]*([0-9]+) ]]; then
      current_freq="${BASH_REMATCH[1]}"
    elif [[ $line =~ DS\ Parameter\ set:\ channel[[:space:]]*([0-9]+) ]]; then
      current_channel="${BASH_REMATCH[1]}"
    fi
  done < <(sudo iw "$wifi_iface" scan 2>/dev/null)

  # Don't forget last AP
  if [ -n "$current_bssid" ]; then
    if [ $count -gt 0 ]; then
      devices="$devices,"
    fi
    local uid=$(echo "$current_bssid" | tr -d ':' | tail -c 5)
    local ssid_clean=$(echo "$current_ssid" | sed 's/[^a-zA-Z0-9 ._-]//g' | sed 's/"/\\"/g')
    devices="$devices{\"mac\":\"$current_bssid\",\"uid\":\"$uid\",\"ssid\":\"$ssid_clean\",\"signal_strength\":\"$current_signal\",\"channel\":\"$current_channel\",\"frequency\":\"$current_freq\",\"timestamp\":\"$timestamp\",\"protocol\":\"wifi\",\"device_type\":\"ap\",\"scanner\":\"$DEVICE_NAME\"}"
    count=$((count + 1))
  fi

  log "WiFi scan found $count APs"
  echo "$devices"
  return $count
}

# =====================================================
#  MONITOR MODE SCAN (Probe Requests - devices nearby)
# =====================================================
scan_probe_requests() {
  local timestamp=$(date -Iseconds)
  local duration=${1:-10}  # seconds to capture

  # Check if airodump-ng is available
  if ! command -v airodump-ng &>/dev/null; then
    log "airodump-ng not available, skipping probe request scan"
    return 0
  fi

  # Find WiFi interface and put in monitor mode
  local wifi_iface=$(iw dev 2>/dev/null | grep Interface | head -1 | awk '{print $2}')
  if [ -z "$wifi_iface" ]; then
    log "No WiFi interface for monitor mode"
    return 0
  fi

  # Create monitor interface if not exists
  local mon_iface="${wifi_iface}mon"
  if ! ip link show "$mon_iface" &>/dev/null; then
    sudo airmon-ng start "$wifi_iface" 2>/dev/null
    mon_iface=$(iw dev | grep -A1 "type monitor" | grep Interface | awk '{print $2}' | head -1)
  fi

  if [ -z "$mon_iface" ]; then
    log "Could not create monitor interface"
    return 0
  fi

  # Capture probe requests with timeout
  local tmpdir=$(mktemp -d)
  timeout "$duration" airodump-ng "$mon_iface" --write "$tmpdir/probes" --output-format csv 2>/dev/null

  # Parse client probes from CSV
  local probes=""
  local count=0
  if [ -f "$tmpdir/probes-01.csv" ]; then
    # Skip header lines, parse client section
    while IFS=, read -r mac first_seen last_seen power packets bssid probed_essids rest; do
      # Clean MAC
      mac=$(echo "$mac" | tr -d ' ' | tr '[:lower:]' '[:upper:]')
      if [[ $mac =~ ^[0-9A-F:]{17}$ ]] && [ "$mac" != "BSSID" ]; then
        probed_essids=$(echo "$probed_essids" | tr -d ' ')
        power=$(echo "$power" | tr -d ' ')

        if [ $count -gt 0 ]; then
          probes="$probes,"
        fi
        probes="$probes{\"mac\":\"$mac\",\"signal_strength\":\"$power\",\"ssid_probed\":\"$probed_essids\",\"timestamp\":\"$timestamp\",\"protocol\":\"probe\",\"scanner\":\"$DEVICE_NAME\"}"
        count=$((count + 1))
      fi
    done < "$tmpdir/probes-01.csv"
  fi

  rm -rf "$tmpdir"

  log "Probe scan found $count devices"
  echo "$probes"
  return $count
}

# =====================================================
#  BLE SCAN (Bluetooth devices nearby)
# =====================================================
BLE_LOCK_FILE="/tmp/netpet_ble.lock"

scan_ble_devices() {
  local timestamp=$(date -Iseconds)
  local duration=${1:-5}  # seconds to scan
  local devices=""
  local count=0

  # Check for existing BLE lock (another scan in progress)
  if [ -f "$BLE_LOCK_FILE" ]; then
    log "BLE lock exists, skipping scan"
    echo ""
    return 0
  fi

  # Create lock
  echo "$$" > "$BLE_LOCK_FILE"
  trap "rm -f $BLE_LOCK_FILE" EXIT

  # Try hcitool first (more reliable, no conflict issues)
  if command -v hcitool &>/dev/null && hciconfig hci0 &>/dev/null; then
    log "Running BLE scan with hcitool ($duration s)..."

    # Reset adapter first to clear any stuck state
    hciconfig hci0 down &>/dev/null
    sleep 0.5
    hciconfig hci0 up &>/dev/null
    sleep 0.5

    # Run lescan with timeout, capture output
    local scan_output
    scan_output=$(timeout "$duration" hcitool lescan --duplicates 2>/dev/null || true)

    # Parse hcitool output: "XX:XX:XX:XX:XX:XX Device Name"
    while IFS= read -r line; do
      if [[ $line =~ ^([0-9A-Fa-f:]{17})[[:space:]]+(.*)$ ]]; then
        local mac="${BASH_REMATCH[1]}"
        local name="${BASH_REMATCH[2]}"
        mac=$(echo "$mac" | tr '[:lower:]' '[:upper:]')
        name=$(echo "$name" | sed 's/[^a-zA-Z0-9 ._-]//g' | sed 's/"/\\"/g')
        [ -z "$name" ] && name="Unknown"

        if [ $count -gt 0 ]; then
          devices="$devices,"
        fi
        devices="$devices{\"mac\":\"$mac\",\"name\":\"$name\",\"timestamp\":\"$timestamp\",\"protocol\":\"ble\",\"scanner\":\"$DEVICE_NAME\"}"
        count=$((count + 1))
      fi
    done <<< "$scan_output"

  # Fallback to bluetoothctl
  elif command -v bluetoothctl &>/dev/null; then
    log "Running BLE scan with bluetoothctl ($duration s)..."

    # Stop any existing scan first
    bluetoothctl scan off &>/dev/null
    sleep 0.5

    # Start fresh scan
    timeout "$duration" bluetoothctl scan on &>/dev/null &
    sleep "$duration"

    # Get discovered devices
    while IFS= read -r line; do
      if [[ $line =~ Device[[:space:]]([0-9A-Fa-f:]+)[[:space:]](.+) ]]; then
        local mac="${BASH_REMATCH[1]}"
        local name="${BASH_REMATCH[2]}"
        mac=$(echo "$mac" | tr '[:lower:]' '[:upper:]')
        name=$(echo "$name" | sed 's/[^a-zA-Z0-9 ._-]//g' | sed 's/"/\\"/g')

        if [ $count -gt 0 ]; then
          devices="$devices,"
        fi
        devices="$devices{\"mac\":\"$mac\",\"name\":\"$name\",\"timestamp\":\"$timestamp\",\"protocol\":\"ble\",\"scanner\":\"$DEVICE_NAME\"}"
        count=$((count + 1))
      fi
    done < <(bluetoothctl devices 2>/dev/null)

    bluetoothctl scan off &>/dev/null
  else
    log "No BLE tools available, skipping scan"
  fi

  # Remove lock
  rm -f "$BLE_LOCK_FILE"

  log "BLE scan found $count devices"
  echo "$devices"
  return $count
}

# =====================================================
#  COMBINED SCAN (ARP + WiFi APs + Probes + BLE)
# =====================================================
scan_network() {
  local timestamp=$(date -Iseconds)
  local mode=${1:-"standard"}  # standard, full, quick

  # Get ARP devices (always)
  log "Running ARP scan..."
  local arp_devices=$(scan_network_arp)

  # Get WiFi APs (always)
  log "Running WiFi AP scan..."
  local wifi_devices=$(scan_wifi_aps)

  # Optional: Probe requests (only in full mode - takes time)
  local probe_devices=""
  if [ "$mode" = "full" ]; then
    log "Running probe request scan (10s)..."
    probe_devices=$(scan_probe_requests 10)
  fi

  # Optional: BLE scan (standard and full modes)
  local ble_devices=""
  if [ "$mode" != "quick" ]; then
    log "Running BLE scan (5s)..."
    ble_devices=$(scan_ble_devices 5)
  fi

  # Combine all sources
  local all_devices=""
  for src in "$arp_devices" "$wifi_devices" "$probe_devices" "$ble_devices"; do
    if [ -n "$src" ]; then
      if [ -n "$all_devices" ]; then
        all_devices="$all_devices,$src"
      else
        all_devices="$src"
      fi
    fi
  done

  # Count devices
  local count=$(echo "$all_devices" | grep -o '"mac"' | wc -l)

  # Build final JSON payload
  echo "{\"source\":\"$DEVICE_NAME\",\"timestamp\":\"$timestamp\",\"scan_count\":$count,\"scans\":[$all_devices]}"
}

# =====================================================
#  PROCESS SCAN DATA (SIGNAL-FIRST ARCHITECTURE)
# =====================================================
process_scan_data() {
  local payload="$1"

  if [ ! -f "$DB_PATH" ]; then
    log "Database not found at $DB_PATH"
    return 1
  fi

  local arp_count=0
  local wifi_count=0
  local ble_count=0
  local probe_count=0
  local now=$(date -Iseconds)

  # Process ARP signals
  local arp_signals=$(echo "$payload" | jq -r '.scans[] | select(.protocol == "arp") | @json' 2>/dev/null)
  while IFS= read -r device; do
    [ -z "$device" ] && continue
    local mac=$(echo "$device" | jq -r '.mac' | tr '[:lower:]' '[:upper:]')
    local ip=$(echo "$device" | jq -r '.ip // ""')
    local vendor=$(echo "$device" | jq -r '.vendor // ""')
    local hostname=$(echo "$device" | jq -r '.hostname // ""')
    [ -z "$mac" ] || [ -z "$ip" ] && continue
    sqlite_run "INSERT INTO arp_scans (mac, ip, vendor, hostname, seen_at, scanner_node) VALUES ('$mac', '$ip', NULLIF('$vendor',''), NULLIF('$hostname',''), '$now', '$DEVICE_NAME');"
    arp_count=$((arp_count + 1))
  done <<< "$arp_signals"

  # Process WiFi signals
  local wifi_signals=$(echo "$payload" | jq -r '.scans[] | select(.protocol == "wifi") | @json' 2>/dev/null)
  while IFS= read -r device; do
    [ -z "$device" ] && continue
    local mac=$(echo "$device" | jq -r '.mac' | tr '[:lower:]' '[:upper:]')
    local ssid=$(echo "$device" | jq -r '.ssid // ""')
    local channel=$(echo "$device" | jq -r '.channel // ""')
    local signal=$(echo "$device" | jq -r '.signal_strength // ""')
    local vendor=$(echo "$device" | jq -r '.vendor // ""')
    [ -z "$mac" ] && continue
    sqlite_run "INSERT INTO wifi_scans (mac, ssid, channel, signal_strength, vendor, seen_at, scanner_node) VALUES ('$mac', NULLIF('$ssid',''), NULLIF('$channel',''), NULLIF('$signal',''), NULLIF('$vendor',''), '$now', '$DEVICE_NAME');"
    wifi_count=$((wifi_count + 1))
  done <<< "$wifi_signals"

  # Process BLE signals
  local ble_signals=$(echo "$payload" | jq -r '.scans[] | select(.protocol == "ble") | @json' 2>/dev/null)
  while IFS= read -r device; do
    [ -z "$device" ] && continue
    local mac=$(echo "$device" | jq -r '.mac' | tr '[:lower:]' '[:upper:]')
    local name=$(echo "$device" | jq -r '.name // ""')
    local rssi=$(echo "$device" | jq -r '.signal_strength // ""')
    [ -z "$mac" ] && continue
    sqlite_run "INSERT INTO ble_sightings (mac, name, rssi, seen_at, adapter) VALUES ('$mac', NULLIF('$name',''), NULLIF('$rssi',''), '$now', '$DEVICE_NAME');"
    ble_count=$((ble_count + 1))
  done <<< "$ble_signals"

  log "Signals recorded: ARP=$arp_count WiFi=$wifi_count BLE=$ble_count"

  # Run correlator to create/update physical devices
  log "Running device correlator..."
  cd /opt/netpet && python3 -c "from core.device_correlator import run_correlation; run_correlation()" 2>/dev/null || log "Correlator failed"

  log "Scan data processed"
}

# =====================================================
#  ENQUEUE NEW DEVICES FOR REVIEW (NORMALIZED SCHEMA)
# =====================================================
enqueue_new_devices() {
  log "Checking for new devices to enqueue..."

  # Find unknown devices not already in queue (using device_classifications table)
  local new_devices=$(sqlite_run "SELECT d.id, d.mac, CASE WHEN COUNT(s.id) > 1 OR MAX(s.rssi) > -50 THEN 50 ELSE 100 END as priority FROM devices d LEFT JOIN device_classifications dc ON d.id = dc.device_id LEFT JOIN sightings s ON d.id = s.device_id LEFT JOIN review_queue q ON q.device_id = d.id AND q.status != 'done' WHERE (dc.device_type = 'unknown' OR dc.device_type IS NULL) AND q.id IS NULL GROUP BY d.id;")

  if [ -z "$new_devices" ]; then
    log "No new devices to enqueue"
    return 0
  fi

  # Insert into review queue
  echo "$new_devices" | while IFS='|' read -r device_id mac priority; do
    sqlite_run "INSERT INTO review_queue (device_id, mac, priority, status, enqueued_at) VALUES ($device_id, '$mac', $priority, 'pending', CURRENT_TIMESTAMP);"
    log "Enqueued device: $mac (priority: $priority)"
  done

  # Count pending items
  local pending_count=$(sqlite_run "SELECT COUNT(*) FROM review_queue WHERE status='pending';" 2>/dev/null || echo "0")

  if [ $pending_count -gt 0 ]; then
    send_telegram_notification "$pending_count new device(s) detected and queued for review. Use /devices to see them."
  fi
}

# =====================================================
#  SEND TELEGRAM NOTIFICATION
# =====================================================
send_telegram_notification() {
  local message="$1"
  
  if [ -z "$TELEGRAM_BOT_TOKEN" ] || [ -z "$TELEGRAM_CHAT_ID" ]; then
    log "Telegram not configured, skipping notification"
    return 0
  fi
  
  curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    -d chat_id="$TELEGRAM_CHAT_ID" \
    -d text="$message" \
    -d parse_mode="HTML" &>/dev/null
  
  log "Telegram notification sent"
}

# =====================================================
#  MAIN EXECUTION
# =====================================================
main() {
  log_main "NetPet Potato Scanner starting..."

  # Check Zero status
  zero_status=$(check_zero_status)
  log_main "Pi Zero status: $zero_status"

  # Determine mode
  current_mode=$(get_mode)
  log_main "Current mode: $current_mode"

  # Update mode in database
  update_mode "$current_mode"

  # If Zero is offline, Potato takes over scanning
  if [ "$zero_status" = "offline" ]; then
    log_main "Pi Zero offline - Potato taking over scanning duties"
    log_main "Starting network scan (Potato failover mode)..."

    # Perform scan
    scan_payload=$(scan_network)

    # Validate JSON (better check)
    if [ -z "$scan_payload" ] || [[ ! "$scan_payload" =~ ^\{.*\"scans\":\[.*\]\}$ ]]; then
      log_main "Invalid JSON generated: $scan_payload"
      exit 1
    fi

    log_main "Valid JSON generated with $(echo "$scan_payload" | grep -o '"mac":' | wc -l) devices"

    # Process scan data
    process_scan_data "$scan_payload"

    # Enqueue new devices
    enqueue_new_devices
  else
    log_main "Pi Zero is active - Potato in standby mode"

    # Still check for new devices to enqueue (from Zero's scans)
    enqueue_new_devices
  fi

  log_main "Potato scanner cycle complete"
}

main