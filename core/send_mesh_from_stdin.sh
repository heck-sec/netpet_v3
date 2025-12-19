#!/bin/sh
# Read from stdin and send to mesh (handles ALL special chars)

MESSAGE=$(cat)

/usr/bin/meshtastic --host 192.168.1.82 --dest '!9ea0e908' --ch-index 1 --sendtext "$MESSAGE" 2>&1
