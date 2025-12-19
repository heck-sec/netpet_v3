# NetPet Security Operations Manual

> **Your pocket-sized OPSEC companion**
> Version 0.4 | Last Updated: 2024-12-14

Quick reference for pen testing, privacy protection, and security research.

---

## 📑 TABLE OF CONTENTS

1. [Emergency Response](#-emergency-response)
2. [Pen Testing Workflow](#-pen-testing-workflow)
3. [Privacy Protection](#️-privacy-protection)
4. [Spyware Identification](#-spyware-identification)
5. [Signal Reconnaissance](#-signal-reconnaissance)
6. [Hardware Setup](#-hardware-setup)
7. [Gamification](#-gamification)
8. [Command Reference](#-command-reference)

---

## 🚨 EMERGENCY RESPONSE

### Being Tracked RIGHT NOW?

**⏱️ FIRST 30 SECONDS:**
```
1. ✈️ Airplane mode ON (all devices)
2. 📍 Location services OFF
3. ⚡ Power OFF (not restart)
4. 🔋 Remove battery if possible
```

**⏱️ FIRST 5 MINUTES:**
```
1. 🚶 Leave immediate area
2. 🔍 Check for physical trackers:
   - Under car (wheel wells, bumper)
   - Inside bag pockets
   - Clothing seams
   - Recent "gifts"
3. 🚪 Use DIFFERENT exit than entry
4. 🚗 Don't go directly home
```

**⏱️ FIRST HOUR:**
```
1. 📱 Get to a safe location
2. 🔧 Scan belongings with NetPet
3. 💳 Pay cash only (no cards)
4. 📞 Contact trusted person via Signal
```

### Quick Scan for Trackers
```
/ble scan                    # AirTags, Tiles show up here
/devices                     # Unknown devices on network?
/rf listen 315 60            # Listen for tracker pings
```

---

## 🎯 PEN TESTING WORKFLOW

### Pre-Attack Recon
```
/devices                     # See all network devices
/devices online              # Active targets only
/recon <uid>                 # Passive intel on device
/recon <uid> -h              # Historical data only
/recon <uid> -a              # Anomaly detection
/recon <uid> -A              # AI-enhanced analysis (Oracle)
/investigate <uid>           # Active deep scan
/wifi scan                   # Full network sweep
```

### Target Selection
```
/target drone find           # Hunt for specific device types
/target phone find           # Find phones/mobile
/target tracker find         # AirTags, Tiles, etc
/target <uid> track          # Monitor specific device
/classify <uid> enemy        # Mark as adversary for game points
```

### Attack Modes

**Passive (Safe)**
```
/proxy start passive         # Sniff traffic only
/capture start               # Start pcap recording
/ble listen                  # BLE beacon capture
/rf listen 315               # US RF signals (315 MHz)
```

**Active (Dangerous)**
```
/proxy start active          # Full MITM (requires cert)
/wifi deauth <bssid>         # Kick device off network
/ble spoof                   # BLE impersonation
```

### Post-Attack
```
/proxy stop                  # Stop intercept
/capture stop                # Stop pcap
/investigate <uid> -a        # Get comprehensive report
```

---

## 🛡️ PRIVACY PROTECTION

### Device Hardening Checklist

**📱 Phone Settings**
| Setting | iOS | Android |
|---------|-----|---------|
| Private MAC | Settings → WiFi → ℹ️ → Private Address | Settings → WiFi → ⚙️ → Privacy → Randomized |
| Limit Tracking | Settings → Privacy → Tracking OFF | Settings → Privacy → Ads → Opt out |
| Location per-app | Settings → Privacy → Location | Settings → Location → App permissions |
| Bluetooth off | Control Center | Quick Settings |

**💻 Computer Settings**
```
- VPN always on (Mullvad, ProtonVPN)
- Browser: Brave or Firefox + uBlock Origin
- DNS: Pi-hole (you have this now!)
- Disable telemetry in OS settings
```

### Network Privacy
```
/network scan spyware        # Check network for trackers
/devices                     # Look for unknown devices
/investigate <uid>           # Deep check suspicious devices
```

### Long-term OPSEC

**Identity Separation**
| Layer | Purpose | Tools |
|-------|---------|-------|
| Real Identity | Banking, government | Real phone, real email |
| Work Identity | Professional | Work email, LinkedIn |
| Private Identity | Personal projects | ProtonMail, VPN |
| Anon Identity | Research, testing | Burner, Tor, cash |

**New Device Checklist**
- [ ] Buy with cash
- [ ] Don't link to real identity
- [ ] Fresh email (no recovery phone)
- [ ] VPN before any browsing
- [ ] Disable all telemetry

---

## 🔍 3. SPYWARE IDENTIFICATION

### Quick Network Scan
```
/network scan spyware        # Automated spyware check
/devices                     # List all devices
```

### Suspicious Indicators
- Unknown devices with names like:
  - "Ring", "Nest", "Wyze" (cameras you don't own)
  - Generic "ESP32", "ESP8266" (IoT trackers)
  - "Tile", "AirTag" (location trackers)
  - Unknown MAC prefixes

### Deep Investigation
```
/investigate <uid> -a        # Full port scan + fingerprint
/capture start               # Record all traffic
/analyze traffic <uid>       # AI analysis of behavior
```

### What to Look For in Traffic
- Connections to:
  - `*.cloudflare.com` (often legitimate, but check)
  - `*.amazonaws.com` (cloud backends)
  - Unknown IPs in foreign countries
  - High-frequency small packets (beaconing)
  - DNS requests for tracking domains

---

## 📡 4. ELECTROMAGNETIC SIGNAL RECON

### WiFi (2.4/5 GHz)
```
/wifi scan                   # See all access points
/wifi scan -a                # Advanced: hidden SSIDs, clients
/wifi listen <channel>       # Monitor specific channel
/capture wifi                # Full pcap capture
```

### Bluetooth/BLE
```
/ble scan                    # Find BLE devices
/ble listen                  # Continuous BLE monitoring
/ble services <uid>          # Check what services device exposes
```

### Sub-GHz RF (315/433/868/915 MHz)
```
/rf listen 315               # US garage doors, car fobs
/rf listen 433               # EU devices, some US
/rf listen 915               # LoRa, Meshtastic
```
**Hardware**: YARD Stick One, Flipper Zero, Bruce (T-Embed)

### Zigbee (2.4 GHz)
```
/zigbee scan                 # Find Zigbee networks
/zigbee listen               # Capture Zigbee traffic
```
**Hardware**: CC2531 USB dongle

### Z-Wave (908.42 MHz US)
```
/zwave scan                  # Find Z-Wave devices
/zwave listen                # Capture Z-Wave traffic
```
**Hardware**: Z-Wave USB dongle

---

## 🛠️ TOOLS REFERENCE

| Tool | Location | Purpose |
|------|----------|---------|
| bettercap | Potato | MITM, network attacks |
| Wireshark | Mac | Packet analysis |
| nmap | Potato | Port scanning |
| masscan | Potato | Fast port scanning |
| Flipper Zero | Handheld | RF, NFC, IR, BadUSB |
| Bruce (T-Embed) | Handheld | WiFi, BLE, RF |
| YARD Stick One | Scout | Sub-GHz RF |
| CC2531 | Pi Zero | Zigbee sniffing |

---

---

## 🔌 HARDWARE SETUP

### Flipper Zero
```
1. Install Momentum firmware (unleashed alternative)
2. Sub-GHz → Read RAW → Save to /captures/
3. NFC → Read → Save tags for replay
4. IR → Learn Remote → TV-B-Gone mode
5. BadUSB → Run payloads from SD card
```

### Bruce (T-Embed CC1101)
```
1. Flash Bruce firmware via USB
2. WiFi → Sniffer → Select channel → Start
3. BLE → Scanner → Continuous mode
4. RF → Analyzer → 315/433/915 MHz
5. Results auto-save to SD card
```

### YARD Stick One (YS1)
```
# On Scout (Spud) - USB connected
rfcat -r                     # Enter rfcat shell
d.setFreq(315000000)         # Set to 315 MHz (US)
d.setMdmModulation(MOD_ASK_OOK)
d.RFlisten()                 # Start listening
```

### CC2531 Zigbee Dongle
```
# Flash with Zigbee sniffer firmware
# Use with Wireshark + zigbee2mqtt
/zigbee scan                 # NetPet command
```

### Meshtastic Devices
```
# For air-gapped communication
# Heltec v3, T-Echo, etc.
meshtastic --info            # Check device
meshtastic --sendtext "test" # Send message
```

---

## 🎮 GAMIFICATION

### XP Rewards
| Action | XP | Notes |
|--------|-----|-------|
| First spyware found | +500 | One-time bonus |
| Vulnerability discovered | +1000 | Per unique vuln |
| Network fully mapped | +200 | All devices classified |
| New device classified | +50 | Manual classification |
| Account closed (OPSEC) | +100 | Privacy win |
| Subscription cancelled | +25 | Saved money |
| Daily scan completed | +10 | Consistency bonus |
| Perfect OPSEC week | +500 | 7 days clean |

### Achievements 🏆

**Privacy Tier**
- 🏆 **Ghost Protocol** - Remain undetected for 24 hours
- 🏆 **Digital Minimalist** - Close 10 unused accounts
- 🏆 **Subscription Slayer** - Cancel 5 subscriptions
- 🏆 **VPN Warrior** - 30 days always-on VPN

**Hunter Tier**
- 🏆 **Tracker Hunter** - Find 10 tracking devices
- 🏆 **Spyware Slayer** - Remove 5 spyware instances
- 🏆 **Network Guardian** - Protect network 7 days straight
- 🏆 **Signal Scout** - Capture 100 RF signals

**Hacker Tier**
- 🏆 **Port Master** - Scan 1000 ports
- 🏆 **Packet Prophet** - Capture 1GB traffic
- 🏆 **Zero Day** - Find a real vulnerability
- 🏆 **Full Compromise** - Complete attack chain (own devices only!)

### Levels
```
Level 1:   0 - 500 XP      Noob
Level 2:   500 - 2000      Script Kiddie
Level 3:   2000 - 5000     Hacker
Level 4:   5000 - 10000    Elite
Level 5:   10000 - 25000   L33t
Level 6:   25000 - 50000   Shadow
Level 7:   50000+          Ghost
```

---

## 📋 COMMAND REFERENCE

### Core Commands
| Command | Description |
|---------|-------------|
| `/devices` | List all network devices |
| `/devices online` | Show only active devices |
| `/devices <type>` | Filter by type (router, mobile, iot) |
| `/classify <uid> <type>` | Manually classify device |
| `/investigate <uid>` | Deep scan device |
| `/investigate <uid> -a` | Advanced/aggressive scan |

### Network Commands
| Command | Description |
|---------|-------------|
| `/network scan` | Full network sweep |
| `/network <location> <ssid>` | Link network to location |
| `/wifi scan` | Show all access points |
| `/wifi scan -a` | Include hidden networks |
| `/wifi deauth <bssid>` | Kick device (⚠️ active) |

### Wireless Commands
| Command | Description |
|---------|-------------|
| `/ble scan` | Bluetooth LE scan |
| `/ble listen` | Continuous BLE monitor |
| `/rf listen <freq> [duration]` | Sub-GHz monitoring |
| `/zigbee scan` | Find Zigbee networks |
| `/zwave scan` | Find Z-Wave devices |

### Attack Commands
| Command | Description |
|---------|-------------|
| `/proxy start` | Start MITM proxy |
| `/proxy start passive` | Sniff only (no modify) |
| `/proxy stop` | Stop MITM |
| `/capture start` | Start pcap recording |
| `/capture stop` | Stop and save pcap |
| `/target <uid> add` | Mark as attack target |
| `/target list` | Show current targets |

### OPSEC Commands (Coming Soon)
| Command | Description |
|---------|-------------|
| `/osint <query>` | OSINT reconnaissance |
| `/privacy scan` | Check your exposure |
| `/accounts list` | Show tracked accounts |
| `/accounts close <id>` | Guide to close account |
| `/subscriptions` | List found subscriptions |
| `/meditate` | Start focused OPSEC session |

### Utility Commands
| Command | Description |
|---------|-------------|
| `/q <question>` | Ask AI assistant |
| `/journal` | Daily notes/logs |
| `/todo` | Task management |
| `/game` | Check XP and achievements |
| `/alert spyware on` | Enable spyware alerts |

---

## 🛠️ TOOLS REFERENCE

| Tool | Location | Purpose |
|------|----------|---------|
| bettercap | Potato | MITM, network attacks |
| Wireshark | Mac | Packet analysis |
| nmap | Potato | Port scanning |
| masscan | Potato | Fast port scanning |
| Flipper Zero | Handheld | RF, NFC, IR, BadUSB |
| Bruce (T-Embed) | Handheld | WiFi, BLE, RF |
| YARD Stick One | Scout | Sub-GHz RF |
| CC2531 | Pi Zero | Zigbee sniffing |

---

## ⚠️ LEGAL REMINDER

- Only test on YOUR OWN devices and networks
- Get written permission for any external testing
- This is for educational and defensive purposes
- NetPet is a tool - use it responsibly

---

*NetPet Security Operations Manual v0.4*
*"Your privacy is your power"*

