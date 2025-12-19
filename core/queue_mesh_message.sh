#!/bin/bash
# Add message to mesh queue

QUEUE_FILE="/opt/netpet/db/mesh_queue.txt"
MESSAGE="$1"
PRIORITY="${2:-normal}"

[ -z "$MESSAGE" ] && exit 1

# Emergency = prepend, Normal = append
if [ "$PRIORITY" = "emergency" ]; then
  echo "$MESSAGE" | cat - "$QUEUE_FILE" > /tmp/queue.tmp
  mv /tmp/queue.tmp "$QUEUE_FILE"
else
  echo "$MESSAGE" >> "$QUEUE_FILE"
fi
