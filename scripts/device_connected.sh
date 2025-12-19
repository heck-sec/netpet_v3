#!/bin/bash
# NetPet USB Device Connected/Disconnected Handler
# Called by udev rules when hardware is plugged/unplugged
#
# Usage: device_connected.sh <device_key> <port> <action>
# Example: device_connected.sh flipper_zero ttyACM0 add

DEVICE_KEY="$1"
PORT="$2"
ACTION="$3"

DB_PATH="/opt/netpet/db/grimoire.db"
LOG_FILE="/opt/netpet/logs/hardware.log"
HOSTNAME=$(hostname)

# Get device_id for this node
get_device_id() {
    sqlite3 "$DB_PATH" "SELECT device_id FROM netpet_nodes WHERE nickname='$HOSTNAME' OR local_ip='127.0.0.1' LIMIT 1" 2>/dev/null
}

# Log with timestamp
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_FILE"
}

# Get hardware info from signatures
get_hardware_info() {
    local key="$1"
    # These could come from hardware_signatures.json but hardcoding common ones
    case "$key" in
        flipper_zero)     echo "Flipper Zero|subghz|friend" ;;
        hackrf_one)       echo "HackRF One|sdr|friend" ;;
        yardstick_one)    echo "YARD Stick One|subghz|appendage" ;;
        cc2531_zigbee)    echo "CC2531 Zigbee|zigbee|appendage" ;;
        homeseer_zwave)   echo "SmartStick+ Z-Wave|zwave|appendage" ;;
        adafruit_ble_sniffer) echo "Bluefruit LE Sniffer|ble_pcap|appendage" ;;
        ublox_gps)        echo "U-blox GPS|gps|appendage" ;;
        panda_pau09)      echo "Panda PAU09|wifi|appendage" ;;
        mt7601u_wifi)     echo "MT7601U WiFi|wifi|appendage" ;;
        alfa_awus036ach)  echo "Alfa AWUS036ACH|wifi|appendage" ;;
        tplink_ub500)     echo "TP-Link UB500|ble|appendage" ;;
        tdongle_s3)       echo "T-Dongle S3|sprite|sprite" ;;
        heltec_v3)        echo "Heltec V3 LoRa|lora|sprite" ;;
        *)                echo "Unknown Device|unknown|unknown" ;;
    esac
}

# Register hardware in database
register_hardware() {
    local device_id=$(get_device_id)
    if [ -z "$device_id" ]; then
        log "ERROR: Could not find device_id for this node"
        return 1
    fi
    
    local info=$(get_hardware_info "$DEVICE_KEY")
    local name=$(echo "$info" | cut -d'|' -f1)
    local protocol=$(echo "$info" | cut -d'|' -f2)
    local hw_type=$(echo "$info" | cut -d'|' -f3)
    
    # Check if already registered
    local existing=$(sqlite3 "$DB_PATH" "SELECT id FROM netpet_hardware WHERE device_id='$device_id' AND short_name='$DEVICE_KEY'" 2>/dev/null)
    
    if [ -n "$existing" ]; then
        # Update status and port
        sqlite3 "$DB_PATH" "UPDATE netpet_hardware SET status='active', port='/dev/$PORT', last_seen=datetime('now') WHERE id=$existing"
        log "UPDATED: $name on /dev/$PORT (id=$existing)"
    else
        # Insert new
        sqlite3 "$DB_PATH" "INSERT INTO netpet_hardware (device_id, usb_id, name, short_name, protocol, port, capabilities, status, first_seen, last_seen) VALUES ('$device_id', '$DEVICE_KEY', '$name', '$DEVICE_KEY', '$protocol', '/dev/$PORT', '[\"$protocol\"]', 'active', datetime('now'), datetime('now'))"
        log "REGISTERED: $name on /dev/$PORT"
    fi
    
    # Notify telegram bot via file (bot watches this)
    echo "{\"event\":\"hardware_add\",\"device\":\"$DEVICE_KEY\",\"name\":\"$name\",\"port\":\"/dev/$PORT\",\"node\":\"$HOSTNAME\",\"time\":\"$(date -Iseconds)\"}" >> /opt/netpet/data/hardware_events.jsonl
}

# Unregister/mark offline
unregister_hardware() {
    local device_id=$(get_device_id)
    if [ -z "$device_id" ]; then
        return 1
    fi
    
    sqlite3 "$DB_PATH" "UPDATE netpet_hardware SET status='disconnected', last_seen=datetime('now') WHERE device_id='$device_id' AND short_name='$DEVICE_KEY'"
    
    local info=$(get_hardware_info "$DEVICE_KEY")
    local name=$(echo "$info" | cut -d'|' -f1)
    log "DISCONNECTED: $name"
    
    # Notify
    echo "{\"event\":\"hardware_remove\",\"device\":\"$DEVICE_KEY\",\"name\":\"$name\",\"node\":\"$HOSTNAME\",\"time\":\"$(date -Iseconds)\"}" >> /opt/netpet/data/hardware_events.jsonl
}

# Main
mkdir -p "$(dirname "$LOG_FILE")"
mkdir -p /opt/netpet/data

log "EVENT: $ACTION $DEVICE_KEY on $PORT"

case "$ACTION" in
    add)
        register_hardware
        ;;
    remove)
        unregister_hardware
        ;;
    *)
        log "Unknown action: $ACTION"
        ;;
esac

