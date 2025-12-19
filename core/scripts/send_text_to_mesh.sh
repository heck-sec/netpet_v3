#!/bin/sh
# Safe message forwarder to mesh
# Reads stdin or a temp file and pipes cleanly to send_to_mesh_stdin.sh

TMPFILE=$(mktemp /tmp/netpet_msg.XXXXXX)

# Read all input and store in temp file
cat > "$TMPFILE"

# Pipe to mesh safely
/opt/netpet/core/send_to_mesh_stdin.sh < "$TMPFILE"

rm -f "$TMPFILE"
