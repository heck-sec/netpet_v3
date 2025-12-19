# NetPet Infrastructure Reference

## 🥔 Le Potato (Master Node)

**⚠️ CURRENT DEVICE: Potato #2** (Original Potato #1 died Dec 10, 2025 - thermal damage)

- **Tailscale IP**: 100.72.32.3
- **Local IP**: 192.168.1.203 (was .199 on old Potato)
- **SSH**: `root@192.168.1.203` or `root@100.72.32.3` (pw: 0pH@n1m)
- **Hostname**: lepotato
- **SSD**: Original 128GB SSD from Potato #1 (data intact, moved to new board)

### Services Running
| Service | Port | Container | Purpose |
|---------|------|-----------|---------|
| Telegram Bot | 5055 | - (systemd) | Commands, polling |
| n8n (Foundation) | 5678 | foundation | AI workflows |
| MQTT (Crown) | 1883 | crown_mqtt | Device events |
| Portainer | 9000 | portainer | Docker management |
| Watchtower | - | watchtower | Auto-updates |
| Dozzle | - | dozzle | Log viewer |

### Docker: Foundation (n8n)
```bash
docker run -d \
  --name foundation \
  -p 5678:5678 \
  -p 5679:5679 \
  -v n8n_data:/data \
  -v /opt/netpet/core:/opt/netpet/core \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -e N8N_BASIC_AUTH_ACTIVE=true \
  -e N8N_BASIC_AUTH_USER=netpet \
  -e N8N_BASIC_AUTH_PASSWORD=ritual \
  -e DB_TYPE=sqlite \
  -e DB_SQLITE_DATABASE=/data/database.sqlite \
  -e N8N_SECURE_COOKIE=false \
  -e N8N_ENCRYPTION_KEY=8uxlJ7MdU31yfLKLhuXyWQlk9BFYZKIX \
  -e TELEGRAM_CHAT_ID=-5085294926 \
  -e TELEGRAM_BOT_TOKEN=8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg \
  --restart unless-stopped \
  n8nio/n8n:latest
```

**n8n Auth**: netpet / ritual
**n8n Tunnel (old)**: https://ocgglysqqeytofzouwf0cxls.hooks.n8n.cloud/

---

## 🥧 Pi Zero (Scout Node)
- **Tailscale IP**: 100.117.227.81
- **Local IP**: 192.168.1.83
- **SSH**: `phenomenaut@100.117.227.81` (pw: 0pH@n1m)
- **Hostname**: pizero

### Crontabs
```cron
*/5 * * * *  /opt/netpet/rules/scan_wifi.sh
* * * * *    /opt/netpet/rules/network_diagnostics.sh
0 3 * * *    sudo /home/phenomenaut/backup-netpet.sh
*/10 * * * * /opt/netpet/scripts/pizero_scanner.sh
*/15 * * * * /opt/netpet/scripts/smart_sync.sh  # NEW - Tailscale sync
```

---

## 📡 Telegram Bot
- **Token**: 8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg
- **Chat ID**: -5085294926

---

## 🔐 API Keys
- **NetPet API Key**: netpet_ritual_key_2025
- **n8n Encryption**: 8uxlJ7MdU31yfLKLhuXyWQlk9BFYZKIX

---

## 📊 Databases
| DB | Path | Purpose |
|----|------|---------|
| grimoire.db | /opt/netpet/db/grimoire.db | Main NetPet data |
| n8n database.sqlite | /data/database.sqlite (in container) | n8n workflows |

---

## 🛠️ Hardware Connected to Potato
- BLE sniffer (Sena UD100)
- Z-Wave stick (Zooz ZST39 LR)
- Zigbee dongle (CC2531)
- GPS module
- WiFi adapter

---

## 🔄 Sync Architecture
```
Pi Zero (scout) --[Tailscale]--> Potato (master)
     |                              |
     v                              v
  grimoire.db <-- db_sync.py --> grimoire.db
```

Sync runs every 15 min via smart_sync.sh

