#!/bin/bash
# Queue-based mesh sender (prevents collisions)

QUEUE_FILE="/opt/netpet/db/mesh_queue.txt"
LOCK_FILE="/tmp/mesh_send.lock"

# Exit if already sending
[ -f "$LOCK_FILE" ] && exit 0

# Create lock
touch "$LOCK_FILE"

# Process ONE message from queue
if [ -f "$QUEUE_FILE" ] && [ -s "$QUEUE_FILE" ]; then
  MESSAGE=$(head -n 1 "$QUEUE_FILE")
  
  if [ -n "$MESSAGE" ]; then
    # Send to mesh
    /usr/local/bin/meshtastic --host 192.168.1.82 --dest '!9ea0e908' --ch-index 1 --sendtext "$MESSAGE" 2>&1 | logger -t netpet-mesh
    
    # Remove from queue
    tail -n +2 "$QUEUE_FILE" > "${QUEUE_FILE}.tmp"
    mv "${QUEUE_FILE}.tmp" "$QUEUE_FILE"
    
    # Wait 60 seconds before next send (critical for LongFast)
    sleep 60
  fi
fi

rm -f "$LOCK_FILE"
