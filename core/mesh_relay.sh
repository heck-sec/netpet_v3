#!/bin/sh
# -------------------------------------------------------
# mesh_relay.sh — Clean HTTP-to-Mesh relay (fixed quoting)
# -------------------------------------------------------

PORT=5055
LOG=/opt/netpet/logs/mesh_relay.log
RECEIVER=/opt/netpet/core/send_to_mesh_stdin.sh

pkill -f "socat.*$PORT" 2>/dev/null
echo "[INFO] Starting clean relay on port $PORT..." >&2

# Correctly escape AWK so shell does not eat the braces
exec socat -v tcp-l:$PORT,reuseaddr,fork \
  SYSTEM:"awk 'BEGIN {inbody=0} /^\\r?$/ {inbody=1; next} inbody {print}' | tr -d '\\r' | $RECEIVER" \
  >>$LOG 2>&1
