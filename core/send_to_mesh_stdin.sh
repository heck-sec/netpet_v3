#!/bin/sh
# ------------------------------------------------------------
# send_to_mesh_stdin.sh — Quiet sender for relay
# ------------------------------------------------------------
MESSAGE=$(cat)
MESHTASTIC_BIN="/usr/local/bin/meshtastic"
HOST_IP="192.168.1.82"
DEST_ID="!9ea0e908"
CHANNEL_INDEX="1"

if [ -x "$MESHTASTIC_BIN" ]; then
  echo "[HOST] Sending via host Meshtastic..."
  echo "$MESSAGE" | $MESHTASTIC_BIN \
    --host "$HOST_IP" \
    --dest "$DEST_ID" \
    --ch-index "$CHANNEL_INDEX" \
    --sendtext "$MESSAGE" \
    >/dev/null 2>&1 || true
else
  echo "[WARN] Meshtastic binary not found at $MESHTASTIC_BIN"
fi
