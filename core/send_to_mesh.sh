#!/bin/sh
# Send message to Meshtastic (reads from file to avoid shell escaping issues)

MSG_FILE="/tmp/mesh_message.txt"

# Read message from file
if [ -f "$MSG_FILE" ]; then
  MESSAGE=$(cat "$MSG_FILE")
  rm "$MSG_FILE"
else
  echo "Error: No message file found"
  exit 1
fi

/usr/bin/meshtastic --host 192.168.1.82 --dest '!9ea0e908' --ch-index 1 --sendtext "$MESSAGE" 2>&1
