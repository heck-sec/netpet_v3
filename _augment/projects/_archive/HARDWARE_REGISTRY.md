# Hardware Registry System

**Status:** Planning  
**Priority:** P1 - Foundation for WiFi pineapple, BLE friends, multi-adapter fallback  
**Depends On:** Grimoire schema migration  

---

## Overview

Track all known USB/hardware devices with unique identification, plug/unplug detection, profile linking, and capability management.

**Core Goals:**
1. Know what's plugged in RIGHT NOW
2. Track hardware across reboots/re-plugs
3. Support multiple of same model (unique IDs)
4. Fallback logic when adapter fails
5. Profile-linked hardware ownership

---

## Database Schema

### `hardware_devices` - Known Hardware Inventory

```sql
CREATE TABLE hardware_devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT UNIQUE NOT NULL,           -- 4-char UID (last 4 of serial or generated)
    serial_number TEXT,                 -- USB serial (if available)
    usb_vendor_id TEXT,                 -- e.g., "148f" (MediaTek)
    usb_product_id TEXT,                -- e.g., "7601"
    device_type TEXT NOT NULL,          -- 'wifi_adapter', 'ble_dongle', 'flipper', 'bruce', etc.
    model_name TEXT,                    -- Human-friendly name: "Alfa AWUS036ACH"
    manufacturer TEXT,                  -- "Alfa", "Adafruit", etc.
    nickname TEXT,                      -- User-assigned name: "Main WiFi"
    capabilities TEXT,                  -- JSON: ["monitor_mode", "injection", "5ghz"]
    interface_name TEXT,                -- Current interface: "wlx9eefd5f95de2"
    mac_address TEXT,                   -- If applicable
    firmware_version TEXT,              -- If detectable
    first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP,
    is_connected INTEGER DEFAULT 0,     -- Currently plugged in?
    trust_level TEXT DEFAULT 'personal', -- personal/friend/tool
    profile_id INTEGER,                 -- Owner profile
    notes TEXT,
    FOREIGN KEY (profile_id) REFERENCES user_profiles(id)
);

CREATE INDEX idx_hw_type ON hardware_devices(device_type);
CREATE INDEX idx_hw_connected ON hardware_devices(is_connected);
CREATE INDEX idx_hw_serial ON hardware_devices(serial_number);
```

### `hardware_events` - Plug/Unplug History

```sql
CREATE TABLE hardware_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hardware_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,           -- 'connected', 'disconnected', 'error', 'capability_check'
    event_data TEXT,                    -- JSON with details
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (hardware_id) REFERENCES hardware_devices(id)
);

CREATE INDEX idx_hw_events_time ON hardware_events(timestamp);
```

### `hardware_type_signatures` - Auto-Detection Patterns

```sql
CREATE TABLE hardware_type_signatures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usb_vendor_id TEXT NOT NULL,
    usb_product_id TEXT NOT NULL,
    device_type TEXT NOT NULL,
    model_name TEXT,
    manufacturer TEXT,
    default_capabilities TEXT,          -- JSON array
    driver_name TEXT,                   -- Expected kernel driver
    notes TEXT,
    UNIQUE(usb_vendor_id, usb_product_id)
);
```

---

## Device Types

| Type | Description | Examples |
|------|-------------|----------|
| `wifi_adapter` | WiFi radios | Alfa, Panda, TP-Link |
| `ble_dongle` | BLE adapters | Sena UD100, built-in |
| `ble_sniffer` | BLE packet capture | Adafruit nRF51822 |
| `flipper` | Flipper Zero | - |
| `bruce` | LilyGo T-Embed CC1101 | - |
| `usb_army_knife` | LilyGo T-Dongle | - |
| `zigbee_dongle` | ZigBee adapters | CC2531 |
| `zwave_dongle` | Z-Wave adapters | - |
| `gps_dongle` | GPS receivers | u-blox |
| `sdr` | Software Defined Radio | RTL-SDR, HackRF |
| `yardstick` | YARD Stick One | - |

---

## Detection Methods

### 1. USB Device Detection (Primary)

```bash
# List USB devices with IDs
lsusb -v 2>/dev/null | grep -E "idVendor|idProduct|iSerial|iManufacturer|iProduct"

# Get detailed info
udevadm info -a /dev/bus/usb/001/005
```

### 2. Network Interface Detection (WiFi)

```bash
# List wireless interfaces
iw dev
ip link show

# Get interface details
iw dev wlx9eefd5f95de2 info
```

### 3. Bluetooth Detection (BLE)

```bash
hciconfig -a
btmgmt info
```

### 4. Serial Port Detection (Flipper, Bruce)

```bash
ls -la /dev/ttyACM* /dev/ttyUSB*
udevadm info -a /dev/ttyACM0
```

---

## Known Hardware Signatures (Seed Data)

```json
[
  {"vendor": "148f", "product": "7601", "type": "wifi_adapter", "model": "MediaTek MT7601U", "caps": ["monitor_mode"]},
  {"vendor": "0483", "product": "5740", "type": "flipper", "model": "Flipper Zero", "caps": ["subghz", "rfid", "nfc", "ir", "ble"]},
  {"vendor": "303a", "product": "1001", "type": "bruce", "model": "LilyGo T-Embed CC1101", "caps": ["subghz", "wifi"]},
  {"vendor": "10c4", "product": "ea60", "type": "zigbee_dongle", "model": "CC2531", "caps": ["zigbee_sniff"]},
  {"vendor": "239a", "product": "0029", "type": "ble_sniffer", "model": "Adafruit nRF51822", "caps": ["ble_pcap"]}
]
```

---

## Commands

### `/hw` or `/hardware`

```
/hw                    - List connected hardware
/hw all                - List all known hardware (connected + offline)
/hw scan               - Rescan USB for new devices  
/hw info <uid>         - Details on specific device
/hw name <uid> <name>  - Set nickname
/hw test <uid>         - Test device capabilities
/hw forget <uid>       - Remove from registry
```

### Output Format

```
🔌 Connected Hardware (3)

1. wlx [95E2] 🟢
   MediaTek MT7601U (Main WiFi)
   monitor_mode | injection

2. Flipper [AB12] 🟢
   Flipper Zero
   subghz | nfc | ble | ir

3. BLE [1FA8] 🟢
   Built-in Bluetooth
   ble_scan | ble_connect
```

---

## Fallback Logic

```python
def get_wifi_adapter(prefer_monitor=True):
    """Get best available WiFi adapter with fallback"""
    adapters = get_connected_by_type('wifi_adapter')
    
    if prefer_monitor:
        # Prefer adapters with monitor mode
        for a in adapters:
            if 'monitor_mode' in a['capabilities']:
                return a
    
    # Return any available
    return adapters[0] if adapters else None
```

---

## Integration Points

1. **WiFi Handler** - Auto-select adapter, fallback on failure
2. **BLE Handler** - Use correct BLE adapter
3. **Stance Scanner** - Know which protocols available
4. **Pineapple Mode** - Require 2-3 WiFi adapters
5. **Friends Detection** - Know when Flipper/Bruce connected

---

## Implementation Phases

### Phase 1: Core Registry
- [ ] Create schema tables
- [ ] USB detection script (`/opt/netpet/scripts/hw_detect.py`)
- [ ] Seed data for known devices
- [ ] `/hw` basic commands

### Phase 2: Auto-Detection
- [ ] udev rules for plug/unplug events
- [ ] Background service for monitoring
- [ ] Capability testing

### Phase 3: Integration
- [ ] WiFi handler uses registry
- [ ] BLE handler uses registry
- [ ] `/status` shows hardware
- [ ] Friends detection

---

## Files

- `core/hardware_registry.py` - Registry class
- `scripts/hw_detect.py` - Detection script
- `data/hardware_signatures.json` - Seed patterns
- `/etc/udev/rules.d/99-netpet.rules` - udev rules

