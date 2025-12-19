# NetPet Services Reference

## Active Systemd Services

| Service | Purpose | Script |
|---------|---------|--------|
| `netpet-telegram` | Main Telegram bot (polling) | `telegram_bot.py` |
| `netpet-presence` | Home/Away detection via ping | `scripts/presence_detector.py` |
| `netpet-stance-scanner` | Network scanning based on stance | `scripts/stance_scanner.py` → calls `lepotato_scanner.sh` |
| `netpet-alerter` | New device alerts | `scripts/new_device_alerter.py` |
| `netpet-passive-monitor` | DHCP/mDNS/ARP intelligence | `scripts/passive_monitor.py` |
| `netpet-dhcp-monitor` | DHCP fingerprinting | `scripts/dhcp_monitor.py` |
| `netpet-listener` | REST API (port 5055) | `scripts/netpet_api.py` |
| `netpet-scheduler` | User-configurable scheduled tasks | `scripts/scheduler_service.py` |
| `netpet-mesh` | Meshtastic MQTT bridge | `core/mesh_bridge.py` |
| `netpet-mcp` | MCP server | `scripts/mcp_server.py` |
| `netpet-bridge` | MQTT-SSE bridge | `core/mqtt_sse_bridge.py` |
| `netpet-health` | Health monitoring | `scripts/health_monitor.py` |

## Cron Jobs (Remaining)

| Schedule | Script | Purpose |
|----------|--------|---------|
| `0 3 * * *` | `backup-netpet.sh` | Daily database backup |
| `0 * * * *` | `sync_database.sh` | Hourly Pi Zero sync |
| `0 3 * * *` | `cleanup_old_sightings.sh` | Clean 90+ day old data |

## Removed/Disabled Crons (Now Services)

| Old Cron | Replaced By |
|----------|-------------|
| `*/10 * lepotato_scanner.sh` | `netpet-stance-scanner.service` |
| `*/10 * netpet_notifier.py` | `netpet-telegram.service` |
| `*/5 * auto_investigate.sh` | Disabled (old IP, needs review) |
| `0 8 * morning_report.sh` | `netpet-scheduler.service` |
| `0 20 * evening_reminder.sh` | `netpet-scheduler.service` |

## Service Management Commands

```bash
# View all NetPet services
systemctl list-units --type=service | grep netpet

# Check specific service
systemctl status netpet-presence

# View logs
journalctl -u netpet-presence -n 50 --no-pager

# Restart a service
systemctl restart netpet-telegram

# View failed services
systemctl --failed | grep netpet
```

## Database Tables

### user_schedule (for scheduler_service)
```sql
CREATE TABLE user_schedule (
    id INTEGER PRIMARY KEY,
    schedule_type TEXT UNIQUE,  -- morning_report, evening_reminder
    hour INTEGER,               -- 0-23
    minute INTEGER DEFAULT 0,   -- 0-59
    enabled INTEGER DEFAULT 1,
    last_run TIMESTAMP,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
```

## Telegram Commands for Management

| Command | Purpose |
|---------|---------|
| `/schedule` | View/edit scheduled tasks |
| `/schedule morning 7am` | Set morning report time |
| `/schedule evening 9pm` | Set evening reminder time |
| `/schedule morning off` | Disable morning report |
| `/presence` | Check presence status |
| `/stance` | View current stance |

## Service Dependencies

```
netpet-telegram (main bot)
├── Requires: network.target
├── Uses: grimoire.db
└── Sends notifications

netpet-presence (home/away)
├── Requires: network.target
├── Pings: presence_indicators devices
├── Updates: presence_state table
└── Triggers: stance changes

netpet-stance-scanner
├── Requires: network.target
├── Calls: lepotato_scanner.sh
├── Frequency: Based on stance (30s-600s)
└── Updates: devices, sightings tables

netpet-scheduler
├── Requires: network.target
├── Reads: user_schedule table
├── Calls: morning/evening scripts
└── Updates: last_run timestamps
```

## Tailscale IPs

| Device | Tailscale IP | Local IP |
|--------|--------------|----------|
| Le Potato (main) | 100.72.32.3 | 192.168.1.203 |
| Pi Zero | 100.117.227.81 | 192.168.1.83 |
| New Potato | 100.124.57.29 | - |

---
*Last updated: 2025-12-12*

