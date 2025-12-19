#!/bin/bash

DB="/opt/netpet/db/grimoire.db"

# Cleanup sightings older than 90 days
sqlite3 "$DB" "
DELETE FROM sightings WHERE seen_at < datetime('now', '-90 days');
"

# Compact DB file
sqlite3 "$DB" "VACUUM;"

echo "$(date): Cleaned up old sightings and vacuumed DB" >> /opt/netpet/logs/cleanup.log
