#!/bin/bash
# Queue a message for the Mesh sender (channel defaults to 1)
# Usage: send_mesh.sh "Your message" [channel_index]
QUEUE_FILE="/opt/netpet/core/mesh_queue.txt"
CHANNEL="${2:-1}"
MESSAGE="$1"

if [ -z "$MESSAGE" ]; then
  echo "Usage: $0 <message> [channel_index]"
  exit 1
fi

# Format: epoch|channel|message
echo "$(date +%s)|$CHANNEL|$MESSAGE" >> "$QUEUE_FILE"
echo "Queued: '$MESSAGE' on channel $CHANNEL"
