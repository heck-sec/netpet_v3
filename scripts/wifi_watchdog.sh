#!/bin/bash
# WiFi Watchdog for Pi Zero W
# Monitors WiFi connection and auto-reconnects if dropped
# Run via cron every 2 minutes

INTERFACE="wlan0"
GATEWAY=$(ip route | grep default | awk '{print $3}')
LOG="/opt/netpet/logs/wifi_watchdog.log"
MAX_LOG_SIZE=102400  # 100KB

# Rotate log if too big
if [ -f "$LOG" ] && [ $(stat -f%z "$LOG" 2>/dev/null || stat -c%s "$LOG" 2>/dev/null) -gt $MAX_LOG_SIZE ]; then
    mv "$LOG" "${LOG}.old"
fi

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') - $1" >> "$LOG"
}

# Check if interface exists
if ! ip link show "$INTERFACE" &>/dev/null; then
    log "ERROR: Interface $INTERFACE not found"
    exit 1
fi

# Check if interface is up
if ! ip link show "$INTERFACE" | grep -q "state UP"; then
    log "WARN: Interface $INTERFACE is DOWN, bringing up..."
    sudo ip link set "$INTERFACE" up
    sleep 5
fi

# Check if we have an IP
IP=$(ip addr show "$INTERFACE" | grep "inet " | awk '{print $2}' | cut -d/ -f1)
if [ -z "$IP" ]; then
    log "WARN: No IP on $INTERFACE, requesting DHCP..."
    sudo dhclient -r "$INTERFACE" 2>/dev/null
    sudo dhclient "$INTERFACE" 2>/dev/null
    sleep 5
    IP=$(ip addr show "$INTERFACE" | grep "inet " | awk '{print $2}' | cut -d/ -f1)
    if [ -z "$IP" ]; then
        log "ERROR: Failed to get IP, restarting networking..."
        sudo systemctl restart networking
        sleep 10
    else
        log "OK: Got IP $IP via DHCP"
    fi
fi

# Check gateway connectivity
if [ -n "$GATEWAY" ]; then
    if ! ping -c 2 -W 5 "$GATEWAY" &>/dev/null; then
        log "WARN: Cannot reach gateway $GATEWAY"
        
        # Try to reconnect WiFi
        log "Attempting WiFi reconnect..."
        sudo wpa_cli -i "$INTERFACE" reassociate &>/dev/null
        sleep 10
        
        if ! ping -c 2 -W 5 "$GATEWAY" &>/dev/null; then
            log "ERROR: Still cannot reach gateway, restarting wpa_supplicant..."
            sudo systemctl restart wpa_supplicant
            sleep 10
            
            if ! ping -c 2 -W 5 "$GATEWAY" &>/dev/null; then
                log "CRITICAL: WiFi recovery failed, rebooting in 60s..."
                # Give time for remote intervention
                sleep 60
                sudo reboot
            fi
        else
            log "OK: WiFi reconnected successfully"
        fi
    fi
else
    log "WARN: No default gateway found"
fi

# Check internet connectivity (optional - only if gateway works)
if ping -c 1 -W 5 1.1.1.1 &>/dev/null; then
    # All good, log only every 30 minutes (15 runs)
    COUNTER_FILE="/tmp/wifi_watchdog_counter"
    COUNT=$(cat "$COUNTER_FILE" 2>/dev/null || echo 0)
    COUNT=$((COUNT + 1))
    if [ $COUNT -ge 15 ]; then
        log "OK: WiFi healthy - IP=$IP Gateway=$GATEWAY"
        COUNT=0
    fi
    echo $COUNT > "$COUNTER_FILE"
else
    log "WARN: Internet unreachable but gateway OK"
fi

