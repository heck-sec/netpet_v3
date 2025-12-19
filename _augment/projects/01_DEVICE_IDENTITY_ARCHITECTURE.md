# 01 - Device Identity Architecture

**Document:** Schema, Anchor System, Fingerprinting
**Status:** 🔴 PLANNING - Schema must be approved before implementation
**Created:** 2025-12-03

---

## Overview

This document defines the **device identity system** - how NetPet permanently identifies devices even when their MAC addresses change.

**Key Concept:** The **anchor** is the identity. MAC, IP, hostname are just **attributes** that link to the anchor.

---

## The Core Problem

NetPet currently stores `MAC → device`. When MAC changes, it's a "new device."
Your computer doesn't have this problem because it uses **composite fingerprinting** and **bonding keys**.

### How Your Computer Remembers Devices

**USB Devices:**
```bash
# USB devices have SERIAL NUMBERS that NEVER change
lsusb -v -d 0483:5740 | grep iSerial
#   iSerial   3 flip_Zelda    <-- THIS is the anchor
```

**BLE Devices (BlueZ):**
```bash
# Linux stores bonding data with IRK (Identity Resolving Key)
cat /var/lib/bluetooth/<adapter>/<device>/info

[IdentityResolvingKey]
Key=<32-byte hex>    # Decrypts random MACs back to real identity
```

**What NetPet Needs:**
1. **USB Serial Numbers** - Anchor for hardware friends (Flipper, Bruce, HackRF)
2. **BLE IRK Storage** - For resolving randomized MACs
3. **Composite Fingerprinting** - Multiple signals → single identity
4. **Device Confidence Scoring** - How sure are we this is the same device?

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                     DEVICE IDENTITY SYSTEM                      │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐        │
│  │ USB Serial  │    │  BLE IRK    │    │ Composite   │        │
│  │ Numbers     │    │  Storage    │    │ Fingerprint │        │
│  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘        │
│         │                  │                  │                │
│         └──────────────────┼──────────────────┘                │
│                            ▼                                   │
│                  ┌─────────────────┐                           │
│                  │ DEVICE ANCHOR   │                           │
│                  │ (Persistent ID) │                           │
│                  └────────┬────────┘                           │
│                           │                                    │
│         ┌─────────────────┼─────────────────┐                  │
│         ▼                 ▼                 ▼                  │
│  ┌─────────────┐   ┌─────────────┐   ┌─────────────┐          │
│  │   MACs      │   │   Names     │   │   IPs       │          │
│  │  (many)     │   │  (many)     │   │  (many)     │          │
│  └─────────────┘   └─────────────┘   └─────────────┘          │
│                                                                 │
│  Device can have MANY identifiers, but ONE anchor              │
└─────────────────────────────────────────────────────────────────┘
```

---

## Required Libraries

| Library | Purpose | Install |
|---------|---------|---------|
| `pyusb` | Read USB serial numbers, descriptors | `pip install pyusb` |
| `bleak` | Modern BLE scanning/connection | `pip install bleak` |
| `scapy` | Packet fingerprinting (DHCP, TCP/IP) | `pip install scapy` |
| `zeroconf` | mDNS/Bonjour discovery | `pip install zeroconf` |
| `python-nmap` | Service/OS detection | `pip install python-nmap` |
| `netifaces` | Network interface enumeration | `pip install netifaces` |
| `pyserial` | Serial communication with friends | `pip install pyserial` |

---

## Database Schema

### `device_anchors` - The Persistent Identity

```sql
CREATE TABLE device_anchors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT UNIQUE NOT NULL,              -- 4-char UID (primary reference)
    anchor_type TEXT NOT NULL,             -- 'usb_serial', 'ble_irk', 'composite', 'user_assigned'
    anchor_value TEXT NOT NULL,            -- The actual anchor (serial number, IRK hash, etc.)
    
    -- Device info
    device_class TEXT,                     -- 'friend', 'personal', 'network', 'unknown'
    friendly_name TEXT,                    -- "Flipper", "Bruce", "iPhone"
    emoji TEXT,                            -- 🐬, 🦈, 📱
    
    -- Ownership
    profile_id INTEGER,
    
    -- Metadata
    confidence REAL DEFAULT 1.0,           -- How confident we are in this anchor
    first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP,
    
    FOREIGN KEY (profile_id) REFERENCES user_profiles(id)
);
```

### `device_identifiers` - All Known Identifiers for a Device

```sql
CREATE TABLE device_identifiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_id INTEGER NOT NULL,            -- Links to device_anchors
    identifier_type TEXT NOT NULL,         -- 'mac', 'ip', 'hostname', 'ble_mac', 'usb_port'
    identifier_value TEXT NOT NULL,        -- The actual identifier
    
    -- How we linked it
    linked_by TEXT,                         -- 'auto', 'user', 'irk', 'fingerprint'
    confidence REAL DEFAULT 0.5,
    first_seen TIMESTAMP,
    last_seen TIMESTAMP,
    seen_count INTEGER DEFAULT 1,
    
    FOREIGN KEY (anchor_id) REFERENCES device_anchors(id) ON DELETE CASCADE,
    UNIQUE(identifier_type, identifier_value)
);
```

### `device_fingerprints` - Composite Fingerprinting Data

```sql
CREATE TABLE device_fingerprints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_id INTEGER NOT NULL,
    
    -- Hardware signatures (persist across MAC changes)
    dhcp_fingerprint TEXT,                 -- Option 55 parameter list
    dhcp_vendor_class TEXT,                -- Option 60
    tcp_fingerprint TEXT,                  -- TTL, window size, options (p0f style)
    tls_fingerprint TEXT,                  -- JA3/JA4 hash
    http_user_agent TEXT,
    
    -- BLE-specific
    ble_service_uuids TEXT,                -- JSON array of advertised services
    ble_manufacturer_data TEXT,            -- Raw manufacturer data
    ble_irk TEXT,                          -- Identity Resolving Key (encrypted)
    
    -- Behavioral patterns
    timing_pattern TEXT,                   -- JSON: typical connection times
    dns_queries TEXT,                      -- JSON: typical DNS patterns
    
    -- Confidence
    fingerprint_confidence REAL DEFAULT 0.5,
    last_matched TIMESTAMP,
    match_count INTEGER DEFAULT 0,
    
    FOREIGN KEY (anchor_id) REFERENCES device_anchors(id) ON DELETE CASCADE
);
```

### `friends` - Hardware Friends (Flipper, Bruce, HackRF, etc.)

```sql
CREATE TABLE friends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_id INTEGER NOT NULL,            -- Links to device_anchors

    -- USB Identity (the ANCHOR for hardware friends)
    usb_serial TEXT UNIQUE,                -- The actual USB serial number
    usb_vendor_id TEXT,                    -- e.g., "0483"
    usb_product_id TEXT,                   -- e.g., "5740"

    -- Friend info
    friend_type TEXT NOT NULL,             -- 'flipper', 'bruce', 'hackrf', 'yardstick', 'portapack'
    firmware_version TEXT,

    -- Connection
    connection_type TEXT,                  -- 'usb_serial', 'ble', 'wifi'
    serial_port TEXT,                      -- Current port: /dev/ttyACM0
    baud_rate INTEGER DEFAULT 115200,

    -- Capabilities
    capabilities TEXT,                     -- JSON: ["subghz", "nfc", "ble", "ir"]
    spells TEXT,                           -- JSON: available /play commands

    -- State
    is_connected INTEGER DEFAULT 0,
    last_command TEXT,
    last_response TEXT,
    last_activity TIMESTAMP,

    FOREIGN KEY (anchor_id) REFERENCES device_anchors(id) ON DELETE CASCADE
);
```

### `ble_bonds` - BLE Bonding Data (IRK Storage)

```sql
CREATE TABLE ble_bonds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_id INTEGER NOT NULL,

    -- Identity
    public_address TEXT,                   -- Original public MAC (if known)
    irk TEXT,                              -- Identity Resolving Key (encrypted)

    -- Keys
    ltk TEXT,                              -- Long Term Key (encrypted)
    csrk TEXT,                             -- Connection Signature Resolving Key

    -- Connection info
    last_random_mac TEXT,                  -- Most recent random MAC seen
    bonded_at TIMESTAMP,
    last_connected TIMESTAMP,

    FOREIGN KEY (anchor_id) REFERENCES device_anchors(id) ON DELETE CASCADE
);
```

---

## Friend Types & Capabilities

| Friend | USB ID | Serial Port | Library | Capabilities |
|--------|--------|-------------|---------|--------------|
| Flipper Zero | 0483:5740 | /dev/ttyACM* | `flipperzero-protobuf`, `pyserial` | subghz, nfc, rfid, ir, ble, gpio |
| Bruce (T-Embed) | 303a:1001 | /dev/ttyUSB* | `pyserial` | subghz, wifi, ir (firmware-dependent) |
| HackRF PortaPack | 1d50:6089 | /dev/ttyACM* | `pyserial` | 1MHz-6GHz RX/TX, replay |
| YARD Stick One | 1d50:605b | USB | `rfcat` | subghz (300-928MHz) |
| Ubertooth One | 1d50:6002 | USB | `ubertooth` | ble_sniff, spectrum |

---

## Commands

### `/friend` - Friend Management

```
/friend                     - List all friends (connected + offline)
/friend pair                - Enter pairing mode, wait for device
/friend pair flipper        - Wait specifically for Flipper
/friend info <name>         - Show friend details
/friend rename <name> <new> - Rename a friend
/friend forget <name>       - Remove friend (keeps anchor for re-pairing)
/friend link <name> <mac>   - Link a BLE MAC to existing friend
```

### `/play` - Interact with Friends

```
/play                       - Show available friends and their spells
/play <friend>              - Connect to friend, show available commands
/play <friend> <spell>      - Execute a spell/command

# Flipper Examples
/play flipper scan subghz   - Scan SubGHz frequencies
/play flipper scan nfc      - Scan for NFC tags
/play flipper replay <file> - Replay captured signal
/play flipper shell         - Open interactive CLI

# Bruce Examples
/play bruce scan wifi       - Scan WiFi networks
/play bruce deauth <bssid>  - Deauth attack (if firmware supports)

# YARD Stick Examples
/play yard listen 315       - Listen on 315 MHz
/play yard replay           - Replay last capture
```

---

## Identity Resolution Flow

```
New device appears (MAC: AA:BB:CC:DD:EE:FF)
                    │
                    ▼
    ┌───────────────────────────────┐
    │ 1. Check device_identifiers   │
    │    for this MAC               │
    └───────────────┬───────────────┘
                    │
          ┌─────────┴─────────┐
          │ Found?            │
          └─────────┬─────────┘
                    │
         ┌──────────┴──────────┐
         ▼                     ▼
      [YES]                  [NO]
    Return                     │
    anchor_id                  ▼
                    ┌───────────────────────────────┐
                    │ 2. Try BLE IRK resolution     │
                    │    (if BLE device)            │
                    └───────────────┬───────────────┘
                                    │
                          ┌─────────┴─────────┐
                          │ IRK match?        │
                          └─────────┬─────────┘
                                    │
                         ┌──────────┴──────────┐
                         ▼                     ▼
                      [YES]                  [NO]
                    Link MAC                   │
                    to anchor                  ▼
                                    ┌───────────────────────────────┐
                                    │ 3. Composite fingerprinting   │
                                    │    - DHCP fingerprint         │
                                    │    - TCP/IP fingerprint       │
                                    │    - Timing patterns          │
                                    │    - DNS behavior             │
                                    └───────────────┬───────────────┘
                                                    │
                                          ┌─────────┴─────────┐
                                          │ Confidence > 0.8? │
                                          └─────────┬─────────┘
                                                    │
                                         ┌──────────┴──────────┐
                                         ▼                     ▼
                                      [YES]                  [NO]
                                    Link MAC               Create new
                                    to anchor              device_anchor
```

---

## Implementation Phases

### Phase 1: USB Serial Numbers (Foundation)
- [ ] Install `pyusb`
- [ ] Read USB serial numbers from connected devices
- [ ] Create `device_anchors` table
- [ ] Create `friends` table
- [ ] `/friend pair` reads serial and stores permanently

### Phase 2: Friend Connectivity
- [ ] Serial connection to Flipper (`pyserial` + protobuf)
- [ ] Serial connection to Bruce (`pyserial`)
- [ ] rfcat connection to YARD Stick
- [ ] `/play` command with basic spells

### Phase 3: BLE Identity Resolution
- [ ] Read BlueZ bonding data (`/var/lib/bluetooth/`)
- [ ] Create `ble_bonds` table
- [ ] IRK-based MAC resolution
- [ ] `/friend link` for manual BLE association

### Phase 4: Composite Fingerprinting
- [ ] DHCP fingerprint capture (scapy passive sniff)
- [ ] TCP fingerprint (p0f integration or scapy)
- [ ] Create `device_fingerprints` table
- [ ] Auto-linking based on fingerprint match

### Phase 5: Integration
- [ ] Migrate existing `devices` table to use anchors
- [ ] Update all scanners to use identity resolution
- [ ] Profile linking via anchors
- [ ] `/devices` shows anchor-based identity

---

## Files to Create

```
core/
├── identity/
│   ├── __init__.py
│   ├── anchor_manager.py      # Device anchor CRUD
│   ├── usb_identity.py        # Read USB serial numbers (pyusb)
│   ├── ble_identity.py        # BLE IRK resolution (BlueZ data)
│   ├── fingerprinter.py       # Composite fingerprinting
│   └── resolver.py            # Main identity resolution logic
├── friends/
│   ├── __init__.py
│   ├── friend_manager.py      # Friend CRUD, pairing
│   ├── flipper.py             # Flipper Zero interface
│   ├── bruce.py               # Bruce/T-Embed interface
│   ├── hackrf.py              # HackRF PortaPack interface
│   └── yardstick.py           # YARD Stick One interface
```

---

## Key Insight

**The anchor is the identity. Everything else is just an attribute.**

```
Device Anchor (uid: "FLIP")
├── Anchor Type: usb_serial
├── Anchor Value: "flip_Zelda"
├── Friendly Name: "Flipper"
├── Emoji: 🐬
│
├── Identifiers:
│   ├── MAC: AA:BB:CC:DD:EE:FF (USB)
│   ├── BLE MAC: 11:22:33:44:55:66 (random)
│   ├── BLE MAC: 77:88:99:AA:BB:CC (random, same device)
│   └── Hostname: "flipper-zelda"
│
└── Fingerprints:
    ├── BLE Services: [battery, device_info, flipper_rpc]
    └── BLE Manufacturer: "Flipper Devices Inc."
```

When Flipper broadcasts with a NEW random MAC, we:
1. Check if MAC is known → No
2. Try IRK resolution → Match!
3. Link new MAC to existing anchor "FLIP"
4. Device is still recognized as "Flipper" 🐬

---

## Seed Data & Pattern Learning

### Known Friend Patterns (seed_patterns.json)

These patterns help auto-detect friend-type devices in the wild:

```json
{
  "flipper_zero": {
    "usb_vendor": "0483",
    "usb_product": "5740",
    "ble_manufacturer": "Flipper Devices Inc.",
    "ble_manufacturer_id": "0x0001",
    "ble_services": ["8fe5b3d5-2e7f-4a98-2a48-7acc60fe0000"],
    "serial_prefix": "flip_",
    "hostname_pattern": "^flipper",
    "capabilities": ["subghz", "nfc", "rfid", "ir", "ble", "gpio"],
    "emoji": "🐬"
  },
  "bruce_t_embed": {
    "usb_vendor": "303a",
    "usb_product": "1001",
    "ble_manufacturer": "Espressif",
    "hostname_pattern": "^ESP_|^bruce_|^marauder",
    "capabilities": ["subghz", "wifi", "ir"],
    "firmware_variants": ["marauder", "nemo", "stock"],
    "emoji": "🦈"
  },
  "hackrf_portapack": {
    "usb_vendor": "1d50",
    "usb_product": "6089",
    "serial_prefix": "hackrf",
    "capabilities": ["spectrum", "replay", "1mhz_6ghz"],
    "emoji": "📡"
  },
  "yardstick_one": {
    "usb_vendor": "1d50",
    "usb_product": "605b",
    "capabilities": ["subghz", "300_928mhz"],
    "emoji": "🦆"
  },
  "ubertooth_one": {
    "usb_vendor": "1d50",
    "usb_product": "6002",
    "capabilities": ["ble_sniff", "spectrum"],
    "emoji": "🦷"
  }
}
```

### Learning New Patterns

When user classifies a device, extract patterns and add to learned_patterns.json:

```python
# User classifies device as "flipper"
# System extracts:
{
  "source": "user_classification",
  "device_uid": "ABCD",
  "extracted_patterns": {
    "ble_manufacturer": "Flipper Devices Inc.",
    "ble_services": ["8fe5b3d5-..."],
    "hostname": "flip_Zelda"
  },
  "confidence": 1.0,  # User-confirmed
  "learned_at": "2025-12-03T12:00:00Z"
}
```

---

## Wild Friend Detection

### `friend_sightings` Table

Track friend-type devices seen in the wild (at hacker cons, etc.):

```sql
CREATE TABLE friend_sightings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- What we detected
    detected_type TEXT NOT NULL,           -- 'flipper', 'bruce', 'hackrf'
    detection_method TEXT,                 -- 'ble_manufacturer', 'ble_services', 'pattern_match'
    confidence REAL DEFAULT 0.5,

    -- Device info (may be partial)
    mac TEXT,
    ble_name TEXT,
    serial_hint TEXT,                      -- If visible in BLE name (e.g., "flip_Zelda")
    rssi INTEGER,                          -- Signal strength (distance estimate)

    -- Location context
    latitude REAL,
    longitude REAL,
    location_name TEXT,                    -- "DEF CON 2025", "Home", etc.

    -- Timing
    first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP,
    seen_count INTEGER DEFAULT 1,

    -- Is this YOUR friend or someone else's?
    is_known_friend INTEGER DEFAULT 0,     -- Links to friends table
    friend_id INTEGER,

    FOREIGN KEY (friend_id) REFERENCES friends(id)
);

CREATE INDEX idx_sightings_type ON friend_sightings(detected_type);
CREATE INDEX idx_sightings_location ON friend_sightings(location_name);
```

### Wild Detection Flow

```
BLE scan running...
                    │
                    ▼
    ┌───────────────────────────────┐
    │ Check manufacturer data       │
    │ against seed_patterns.json    │
    └───────────────┬───────────────┘
                    │
          ┌─────────┴─────────┐
          │ Pattern match?    │
          └─────────┬─────────┘
                    │
         ┌──────────┴──────────┐
         ▼                     ▼
      [YES]                  [NO]
    Add to                   Normal
    friend_sightings         device scan
         │
         ▼
    ┌───────────────────────────────┐
    │ Check if it's YOUR friend     │
    │ (match against friends table) │
    └───────────────┬───────────────┘
                    │
         ┌──────────┴──────────┐
         ▼                     ▼
    [KNOWN]               [UNKNOWN]
    Mark as                Log as
    "your friend"          "wild friend"
    is_known=1             is_known=0
```

---

## Behavioral Pattern Fingerprinting

### `device_behaviors` Table

Track behavioral patterns that persist across MAC changes:

```sql
CREATE TABLE device_behaviors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_id INTEGER NOT NULL,

    -- Connection timing patterns
    typical_connect_times TEXT,            -- JSON: ["07:00-09:00", "17:00-19:00"]
    typical_disconnect_times TEXT,
    avg_session_duration_minutes INTEGER,
    connection_frequency TEXT,             -- 'always_on', 'daily', 'sporadic'

    -- Network behavior
    typical_dns_servers TEXT,              -- JSON: ["8.8.8.8", "1.1.1.1"]
    dns_query_patterns TEXT,               -- JSON: common domains queried
    typical_ntp_servers TEXT,
    clock_skew_ms INTEGER,                 -- Unique clock drift signature

    -- Protocol usage
    uses_mdns INTEGER DEFAULT 0,
    uses_ssdp INTEGER DEFAULT 0,
    uses_upnp INTEGER DEFAULT 0,
    uses_llmnr INTEGER DEFAULT 0,

    -- Traffic patterns
    typical_ports TEXT,                    -- JSON: commonly used ports
    avg_packets_per_minute INTEGER,
    traffic_profile TEXT,                  -- 'chatty', 'quiet', 'bursty'

    -- Learning
    samples_collected INTEGER DEFAULT 0,
    confidence REAL DEFAULT 0.0,
    last_updated TIMESTAMP,

    FOREIGN KEY (anchor_id) REFERENCES device_anchors(id) ON DELETE CASCADE
);
```

### Behavioral Fingerprint Matching

```python
def match_behavior(new_device_behavior: dict, known_behaviors: list) -> tuple:
    """
    Match a new device's behavior against known patterns.
    Returns (anchor_id, confidence) or (None, 0.0)
    """
    best_match = None
    best_score = 0.0

    for known in known_behaviors:
        score = 0.0
        weights = {
            'clock_skew': 0.3,      # Very unique per device
            'dns_patterns': 0.2,    # Fairly unique
            'timing_patterns': 0.2, # User-dependent
            'traffic_profile': 0.15,
            'protocol_usage': 0.15
        }

        # Clock skew is like a fingerprint
        if abs(new_device['clock_skew_ms'] - known['clock_skew_ms']) < 50:
            score += weights['clock_skew']

        # DNS patterns
        dns_overlap = set(new_device['dns_queries']) & set(known['dns_queries'])
        score += weights['dns_patterns'] * (len(dns_overlap) / max(len(known['dns_queries']), 1))

        # ... more comparisons

        if score > best_score:
            best_score = score
            best_match = known['anchor_id']

    return (best_match, best_score) if best_score > 0.7 else (None, 0.0)
```

---

## Connection Methods Per Device

### Flexibility Matrix

| Device | USB Serial | BLE | WiFi | Best For |
|--------|------------|-----|------|----------|
| Flipper Zero | ✅ Primary (ttyACM) | ✅ Secondary | ❌ | Pairing via USB, remote via BLE |
| Bruce (T-Embed) | ✅ Primary (ttyUSB) | ✅ ESP32 BLE | ✅ ESP32 | Any method works |
| HackRF PortaPack | ✅ Only (ttyACM) | ❌ | ❌ | USB only |
| YARD Stick One | ✅ Only (rfcat) | ❌ | ❌ | USB only |
| Ubertooth | ✅ Only | ❌ | ❌ | USB only |

### Connection Priority

```python
CONNECTION_PRIORITY = {
    'flipper': ['usb_serial', 'ble'],
    'bruce': ['usb_serial', 'ble', 'wifi'],
    'hackrf': ['usb_serial'],
    'yardstick': ['usb'],
    'ubertooth': ['usb']
}

def connect_to_friend(friend_type: str, friend_data: dict) -> Connection:
    """Try connection methods in priority order"""
    for method in CONNECTION_PRIORITY.get(friend_type, ['usb_serial']):
        try:
            if method == 'usb_serial' and friend_data.get('serial_port'):
                return USBSerialConnection(friend_data['serial_port'])
            elif method == 'ble' and friend_data.get('ble_mac'):
                return BLEConnection(friend_data['ble_mac'])
            elif method == 'wifi' and friend_data.get('wifi_ip'):
                return WiFiConnection(friend_data['wifi_ip'])
        except ConnectionError:
            continue
    raise NoConnectionAvailable(f"Could not connect to {friend_type}")
```

---

## Gamification Hooks

### Friend Encounters

```sql
-- Track encounters for gamification
CREATE TABLE friend_encounters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL,
    sighting_id INTEGER NOT NULL,

    -- Encounter type
    encounter_type TEXT,                   -- 'first_sighting', 'repeat', 'met_owner'
    points_awarded INTEGER,

    -- Context
    location_name TEXT,
    event_name TEXT,                       -- "DEF CON 2025", "Local Meetup"

    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (profile_id) REFERENCES user_profiles(id),
    FOREIGN KEY (sighting_id) REFERENCES friend_sightings(id)
);
```

### Point Values

```json
{
  "first_flipper_sighting": 10,
  "first_bruce_sighting": 15,
  "first_hackrf_sighting": 20,
  "new_friend_type": 50,
  "friend_at_conference": 25,
  "collect_10_flippers": 100,
  "pair_your_first_friend": 50,
  "use_play_command": 10
}
```

