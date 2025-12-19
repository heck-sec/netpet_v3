#!/bin/sh
MESSAGE=$(cat)
echo "$MESSAGE" | docker exec -i foundation /opt/netpet/core/send_to_mesh_stdin.sh
