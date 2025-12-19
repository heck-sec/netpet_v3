# NetPet Command Reference

Quick reference for all 56+ Telegram bot commands.

## Table of Contents

| Category | Commands |
|----------|----------|
| **Devices** | `/devices` `/info` `/classify` `/claim` `/unclaim` `/link` |
| **Trust** | `/trust` `/adopt` `/allow` `/ignore` `/block` `/friend` `/enemy` |
| **Scanning** | `/scan` `/wifi` `/ble` `/rf` `/zigbee` `/zwave` |
| **Security** | `/investigate` `/audit` `/sniff` `/traffic` `/watch` `/risk` |
| **Research** | `/osint` `/web` `/research` |
| **AI** | `/ai` `/analyze` `/ingest` |
| **Location** | `/location` `/presence` `/mode` `/stance` |
| **Profile** | `/profile` `/account` `/prefs` `/auth` |
| **Notes** | `/journal` `/todo` `/note` `/tag` `/report` |
| **System** | `/status` `/capabilities` `/reload` `/hardware` `/config` `/logs` `/nodes` `/sync` `/health` `/settings` |
| **Game** | `/game` `/ceremony` |
| **Network** | `/network` |
| **Help** | `/help` `/start` `/stats` |

---

## Device Commands

| Command | Description |
|---------|-------------|
| `/devices` | List all discovered devices on network |
| `/devices -a` | Show ALL including containers |
| `/devices <uid>` | Show details for specific device |
| `/info <uid>` | Detailed device info |
| `/classify <uid> <type>` | Set device type (mobile/router/iot/etc) |
| `/claim <uid>` | Mark device as yours |
| `/unclaim <uid>` | Remove ownership claim |
| `/link <uid1> <uid2>` | Link two device IDs as same physical device |

## Trust Commands

| Command | Description |
|---------|-------------|
| `/trust <uid> <level>` | Set trust level (personal/friend/guest/enemy) |
| `/adopt <uid>` | Add device as personal |
| `/allow <uid>` | Add to allowlist (trusted) |
| `/ignore <uid>` | Mark to ignore (no alerts) |
| `/block <uid>` | Block device |
| `/friend add <name>` | Add a friend device (Flipper, Bruce, etc) |
| `/enemy add <uid>` | Mark as target for gamification |

## Scanning Commands

| Command | Description |
|---------|-------------|
| `/scan` | Quick passive scan (DNS/mDNS/ARP) |
| `/scan -v` | Verbose scan (+ nmap) |
| `/scan -a` | Advanced scan (+ masscan) |
| `/scan ports <uid>` | Port scan device |
| `/scan services <uid>` | Service detection |
| `/scan os <uid>` | OS fingerprinting |
| `/scan vuln <uid>` | Vulnerability scan |
| `/wifi scan` | Scan WiFi networks |
| `/ble scan` | Scan BLE devices |
| `/rf listen <freq>` | Listen on RF frequency (YardStick) |
| `/zigbee scan` | Scan Zigbee devices (CC2531) |
| `/zwave scan` | Scan Z-Wave devices |

## Security Commands

| Command | Description |
|---------|-------------|
| `/investigate <uid>` | Deep investigation of device |
| `/audit` | Quick network security audit |
| `/audit <uid>` | Full audit of specific device |
| `/sniff` | Live packet capture |
| `/sniff <uid>` | Capture packets for device |
| `/sniff dns` | DNS traffic only |
| `/traffic` | Show DNS traffic (Pi-hole) |
| `/traffic <uid>` | DNS traffic for device |
| `/watch add <uid>` | Monitor device for changes |
| `/watch list` | Show active watches |
| `/risk` | Network risk assessment |
| `/risk <uid>` | Device risk score |

## Research Commands (Bug Bounty)

| Command | Description |
|---------|-------------|
| `/osint domain <domain>` | OSINT on domain |
| `/osint ip <ip>` | OSINT on IP |
| `/osint email <email>` | Check email breaches |
| `/web headers <url>` | Security headers check |
| `/web ssl <url>` | SSL/TLS analysis |
| `/research add <target>` | Add bug bounty target |
| `/research list` | List targets |
| `/research findings` | Show findings |

## AI Commands

| Command | Description |
|---------|-------------|
| `/ai <message>` | Chat with AI assistant |
| `/ai horoscope` | Daily horoscope |
| `/analyze <uid>` | AI analysis of device |
| `/ingest <url>` | Ingest URL for AI |
| `/ingest <text>` | Ingest text for AI |
| `/ingest list` | Show ingested docs |

## Location & Stance

| Command | Description |
|---------|-------------|
| `/location add <name>` | Create location baseline |
| `/location compare <name>` | Compare current vs baseline |
| `/location list` | Show all locations |
| `/presence` | Check if personal devices are home |
| `/mode` | Show alert mode |
| `/mode <silent/away/always>` | Set alert mode |
| `/stance` | Show current security stance |
| `/stance set <level>` | Set stance (dormant/ambient/attentive/vigilant/guardian) |

## Profile & Account

| Command | Description |
|---------|-------------|
| `/profile` | Show your profile |
| `/profile devices` | Your devices |
| `/account add` | Add account credentials |
| `/account list` | List saved accounts |
| `/prefs` | User preferences |
| `/auth` | Authentication settings |

## Notes & Journal

| Command | Description |
|---------|-------------|
| `/journal <note>` | Add journal entry |
| `/journal list` | Show journal |
| `/todo add <task>` | Add task |
| `/todo list` | List tasks |
| `/todo mark <id>` | Complete task |
| `/note <uid> <text>` | Add note to device |
| `/tag <uid> <tag>` | Tag a device |
| `/report` | Daily report |

## System Commands

| Command | Description |
|---------|-------------|
| `/status` | System health & uptime |
| `/capabilities` | Show detected hardware |
| `/reload` | Rescan hardware |
| `/hardware` | Hardware details |
| `/config` | System configuration |
| `/logs` | Recent logs |
| `/logs error` | Error logs only |
| `/nodes` | NetPet node status |
| `/sync` | Sync databases |
| `/health` | Health checks |
| `/settings` | Bot settings |

## Game Commands

| Command | Description |
|---------|-------------|
| `/game` | Game status & XP |
| `/ceremony` | Daily ceremony |

## Network

| Command | Description |
|---------|-------------|
| `/network` | Network overview |
| `/network add <ssid>` | Add known network |

