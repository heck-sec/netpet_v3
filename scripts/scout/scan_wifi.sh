#!/bin/bash
# NetPet Scout WiFi Scanner - Dual adapter support
# Scout has: RT5370 (2.4GHz) + MediaTek MT7610U (5GHz capable)

MQTT_BROKER="${MQTT_BROKER:-192.168.1.199}"
MQTT_TOPIC="netpet/devices/scan"
DEVICE_NAME="scout"
LOG_FILE="/opt/netpet/logs/services/wifi_scan.log"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"
}

mkdir -p /opt/netpet/logs/services

# Run arp-scan
log "Starting WiFi scan..."

sudo arp-scan --localnet --plain 2>/dev/null | while read -r line; do
  if [[ $line =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+ ]]; then
    IP=$(echo "$line" | awk '{print $1}')
    MAC=$(echo "$line" | awk '{print $2}' | tr '[:lower:]' '[:upper:]')
    VENDOR=$(echo "$line" | cut -d$'\t' -f3-)
    
    PAYLOAD=$(cat <<JSON
{
  "ip": "$IP",
  "mac": "$MAC",
  "vendor": "$VENDOR",
  "timestamp": $(date +%s),
  "scanner": "$DEVICE_NAME"
}
JSON
)
    
    # Try MQTT if available
    if command -v mosquitto_pub >/dev/null 2>&1; then
        mosquitto_pub -h "$MQTT_BROKER" -t "$MQTT_TOPIC" -m "$PAYLOAD" 2>/dev/null || true
    fi
    
    log "Found: $IP ($MAC) - $VENDOR"
  fi
done

log "WiFi scan complete"

