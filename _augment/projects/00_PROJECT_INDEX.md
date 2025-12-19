# NetPet v3 Project Index

**Last Updated:** 2025-12-05
**Focus:** Device Identity System & Database Consolidation
**Documents:** 5 total (00, 01, 02, 03, 04)

---

## Mission Statement

NetPet needs **permanent device identity** like your computer has with Bluetooth. When you pair AirPods, they stay paired forever regardless of MAC address changes. NetPet must do the same.

The **anchor** is the identity. MAC, IP, hostname are just **attributes**.

---

## Documents

| # | Document | Purpose |
|---|----------|---------|
| 00 | This file | Project overview and quick reference |
| 01 | [01_DEVICE_IDENTITY_ARCHITECTURE.md](./01_DEVICE_IDENTITY_ARCHITECTURE.md) | Schema, anchor system, fingerprinting |
| 02 | [02_IMPLEMENTATION_GUIDE.md](./02_IMPLEMENTATION_GUIDE.md) | Step-by-step build guide for agents |
| 03 | [03_OTHER_TASKS.md](./03_OTHER_TASKS.md) | Non-identity tasks: USB daemon, RF, gamification, n8n |
| 04 | [04_DATABASE_CONSOLIDATION.md](./04_DATABASE_CONSOLIDATION.md) | **NEW** Single source of truth, classification writer |

---

## The Problem We're Solving

```
Current NetPet:
MAC AA:BB:CC:DD:EE:FF → Device "iPhone"
MAC 11:22:33:44:55:66 → Device "Unknown" (SAME iPhone, new random MAC)

What We Need:
Anchor: "serial_abc123"
  ├── MAC AA:BB:CC:DD:EE:FF ← linked
  ├── MAC 11:22:33:44:55:66 ← linked (auto-resolved via IRK)
  ├── Hostname: "Johns-iPhone"
  └── Name: "iPhone" (always recognized)
```

---

## Core Architecture

### Anchor Types (Identity Sources)

| Type | Source | Never Changes | Use For |
|------|--------|---------------|---------|
| `usb_serial` | USB descriptor | ✅ | Hardware friends (Flipper, Bruce, HackRF) |
| `ble_irk` | BLE bonding | ✅ | BLE devices with MAC randomization |
| `composite` | Fingerprint match | ✅ | WiFi-only devices (phones, laptops) |
| `user_assigned` | Manual | ✅ | When auto-detection fails |

### Connection Flexibility

Every friend device should support **as many connection methods as possible**:

| Device | USB Serial | BLE | WiFi | Notes |
|--------|------------|-----|------|-------|
| Flipper Zero | ✅ Primary | ✅ Secondary | ❌ | WiFi devboard doesn't expose serial |
| Bruce (T-Embed) | ✅ Primary | ❌ | ✅ ESP32 | Marauder firmware varies |
| HackRF PortaPack | ✅ Primary | ❌ | ❌ | Serial commands only |
| YARD Stick One | ✅ Only | ❌ | ❌ | rfcat library |

When USB connected: read serial number → **permanent anchor**
When BLE visible: try IRK match → link to existing anchor
When WiFi visible: try fingerprint match → link to existing anchor

---

## New Commands

### `/friend` - Friend Management

```
/friend                      List all friends (connected + offline)
/friend pair                 Enter pairing mode, wait for any device
/friend pair flipper         Wait specifically for Flipper
/friend info <name>          Show friend details and capabilities
/friend rename <name> <new>  Rename a friend
/friend forget <name>        Remove friend
/friend link <name> <mac>    Link a BLE/WiFi MAC to existing friend
/friend emoji <name> <emoji> Set custom emoji (🐬 for Flipper)
```

### `/play` - Interact with Friends

```
/play                        Show available friends and their spells
/play <friend>               Connect to friend, show available commands
/play <friend> <spell>       Execute a spell

# Flipper Spells
/play flipper info           Get device info, firmware version
/play flipper scan subghz    Scan SubGHz frequencies
/play flipper scan nfc       Scan for NFC tags
/play flipper scan rfid      Scan for RFID
/play flipper replay <file>  Replay captured signal
/play flipper shell          Open interactive CLI (forward to Telegram)

# Bruce Spells (Marauder firmware)
/play bruce info             Get device info
/play bruce scan wifi        Scan WiFi networks
/play bruce scan ble         Scan BLE devices
/play bruce deauth <bssid>   Deauth attack

# YARD Stick Spells
/play yard listen <freq>     Listen on frequency (MHz)
/play yard replay            Replay last capture
/play yard jam <freq>        Jam frequency (use responsibly)

# HackRF Spells
/play hackrf info            Get device info
/play hackrf spectrum        View spectrum (returns image)
/play hackrf replay <file>   Replay captured signal
```

---

## Friend Detection in the Wild

At hacker cons, people want to know who else has cool toys:

```
/nearby friends              Scan for friend-type devices in area
/nearby flippers             How many Flipper Zeros are around?
/nearby bruces               How many Bruce devices?

Output:
🐬 3 Flipper Zeros detected
   • flip_Zelda [ABCD] - 2m away (YOUR friend)
   • flip_Hacker1 [EF12] - 5m away (Unknown)
   • flip_Anonymous [3456] - 8m away (Unknown)

🦈 1 Bruce detected
   • bruce_CC1101 [7890] - 3m away (Unknown)

💡 Tip: Use /friend request <uid> to send friend request
```

### Pattern Recognition (Seed Data)

We learn patterns manually and add them to seed data:

```json
{
  "flipper_zero": {
    "usb_vendor": "0483",
    "usb_product": "5740",
    "ble_manufacturer": "Flipper Devices Inc.",
    "ble_services": ["8fe5b3d5-2e7f-4a98-2a48-7acc60fe0000"],
    "serial_prefix": "flip_"
  },
  "bruce_t_embed": {
    "usb_vendor": "303a",
    "usb_product": "1001",
    "ble_manufacturer": "Espressif",
    "hostname_pattern": "^ESP_|^bruce_"
  }
}
```

---

## Required Libraries

Install on Le Potato:

```bash
pip install pyusb           # USB serial numbers
pip install bleak           # Modern BLE
pip install scapy           # Packet fingerprinting
pip install zeroconf        # mDNS/Bonjour discovery
pip install python-nmap     # Service/OS detection
pip install netifaces       # Network interface enumeration
pip install pyserial        # Serial communication with friends

# Device-specific
pip install flipperzero-protobuf  # Flipper Zero RPC
pip install rfcat                  # YARD Stick One
pip install pyhackrf              # HackRF (if using without PortaPack)
```

---

## Database Tables (New)

| Table | Purpose |
|-------|---------|
| `device_anchors` | THE persistent identity - uid, anchor_type, anchor_value |
| `device_identifiers` | All MACs/IPs/hostnames linked to an anchor |
| `device_fingerprints` | DHCP, TCP, TLS, behavioral fingerprints |
| `friends` | Hardware friends with USB serial, capabilities, spells |
| `ble_bonds` | IRK storage for resolving random BLE MACs |
| `friend_sightings` | Wild friend detections (at hacker cons) |

Full schema in [01_DEVICE_IDENTITY_ARCHITECTURE.md](./01_DEVICE_IDENTITY_ARCHITECTURE.md)

---

## Implementation Phases

### Phase 1: USB Serial Foundation ⬅️ START HERE
- Install `pyusb` on Le Potato
- Read USB serial numbers from connected devices
- Create `device_anchors` and `friends` tables
- Build `/friend pair` command

### Phase 2: Friend Connectivity
- Serial connection to Flipper (`pyserial` + protobuf)
- Serial connection to Bruce (`pyserial`, Marauder commands)
- rfcat connection to YARD Stick
- Build `/play` command with basic spells

### Phase 3: BLE Identity Resolution
- Read BlueZ bonding data (`/var/lib/bluetooth/`)
- Create `ble_bonds` table with IRK storage
- Auto-resolve random MACs to known devices
- `/friend link` for manual BLE association

### Phase 4: Composite Fingerprinting
- Passive DHCP fingerprint capture (scapy)
- TCP fingerprint collection (p0f style)
- TLS fingerprint (JA3/JA4)
- Auto-linking based on fingerprint match

### Phase 5: Wild Friend Detection
- BLE scan for known friend patterns
- Create `friend_sightings` table
- `/nearby friends` command
- Gamification: collect friend encounters

Full implementation guide in [02_IMPLEMENTATION_GUIDE.md](./02_IMPLEMENTATION_GUIDE.md)

---

## Hardware Inventory

### Currently Connected to Le Potato

| Device | Port | Status |
|--------|------|--------|
| Adafruit BLE Sniffer (nRF51822) | /dev/ttyUSB0 | ✅ Detected |
| HomeSeer Z-Wave Plus | /dev/ttyACM0 | ✅ Detected |
| TP-Link UB500 Bluetooth 5.0 | Built-in | ✅ Detected |
| MediaTek WiFi (MT7610U) | wlan1 | ✅ Detected |
| YARD Stick One | USB | ✅ Detected |

### Your Friends (Pending Registration)

| Friend | USB ID | Status |
|--------|--------|--------|
| Flipper Zero | 0483:5740 | 🔜 Needs `/friend pair` |
| Flipper WiFi Devboard | - | 🔜 After Flipper paired |
| Bruce #1 (T-Embed) | 303a:1001 | 🔜 Needs `/friend pair` |
| Bruce #2 (T-Embed) | 303a:1001 | 🔜 Needs `/friend pair` |
| HackRF PortaPack (Cliff) | 1d50:6089 | 🔜 Needs `/friend pair` |

---

## Key Insights from This Session

1. **Anchor = Identity** - Serial number or IRK is the permanent anchor, everything else is an attribute
2. **Flexibility** - Support as many connection methods as possible per device
3. **Learn patterns** - Manually seed known patterns (like "Flipper Devices Inc.")
4. **Wild detection** - People want to find friends at hacker cons
5. **Gamification hook** - Collect friend encounters, earn points for new friend types
6. **Bruce firmware varies** - SCAN_WIFI is Marauder-specific, other firmwares may differ
7. **HackRF PortaPack serial ≠ raw RF** - Can only query/control, not stream baseband
8. **Use `\n` not `\r\n`** - Flipper prefers newline only

