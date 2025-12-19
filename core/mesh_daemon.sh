#!/bin/bash
# Persistent Meshtastic sender daemon with proper queue handling

MESH_HOST="192.168.1.82"
QUEUE_FILE="/opt/netpet/core/mesh_queue.txt"
LOG_FILE="/opt/netpet/logs/mesh_daemon.log"

mkdir -p "$(dirname "$LOG_FILE")"
echo "=== Mesh Daemon started $(date) ===" >> "$LOG_FILE"

while true; do
  # Skip loop if queue is empty
  if [ ! -s "$QUEUE_FILE" ]; then
    sleep 5
    continue
  fi

  # Read ALL queued lines at once to avoid concurrent writes
  mapfile -t MESSAGES < "$QUEUE_FILE"
  > "$QUEUE_FILE"   # clear the queue immediately (prevent duplication)

  for LINE in "${MESSAGES[@]}"; do
    TIMESTAMP=$(echo "$LINE" | cut -d'|' -f1)
    CHANNEL=$(echo "$LINE" | cut -d'|' -f2)
    MESSAGE=$(echo "$LINE" | cut -d'|' -f3-)

    echo "$(date): Sending '$MESSAGE' on channel $CHANNEL" >> "$LOG_FILE"

    ATTEMPT=0
    SUCCESS=false
    while [ "$ATTEMPT" -lt 3 ]; do
      if meshtastic --host "$MESH_HOST" --ch-index "$CHANNEL" --sendtext "$MESSAGE" >> "$LOG_FILE" 2>&1; then
        SUCCESS=true
        break
      else
        ATTEMPT=$((ATTEMPT+1))
        echo "$(date): Attempt $ATTEMPT failed for '$MESSAGE', retrying..." >> "$LOG_FILE"
        sleep 5
      fi
    done

    if [ "$SUCCESS" = true ]; then
      echo "$(date): Sent successfully: '$MESSAGE'" >> "$LOG_FILE"
    else
      echo "$(date): Failed after 3 tries, requeueing '$MESSAGE'" >> "$LOG_FILE"
      echo "$LINE" >> "$QUEUE_FILE"
    fi

    sleep 15  # give LoRa time to breathe before next send
  done
done
