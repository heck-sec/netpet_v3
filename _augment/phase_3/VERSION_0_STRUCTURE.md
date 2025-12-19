# NetPet Version 0 - Complete Folder Structure

**Philosophy:** Every folder has ONE purpose. If you can't describe it in 5 words, split it.

---

```
netpet/
├── core/                       # Business logic (NO UI code)
│   ├── commands/               # Interface-agnostic command handlers
│   │   ├── __init__.py
│   │   ├── devices.py          # /devices, /info, /classify
│   │   ├── investigate.py      # /investigate, /analyze
│   │   ├── location.py         # /location gps/add/compare
│   │   ├── network.py          # /scan, /wifi, /ble
│   │   ├── journal.py          # /journal, /todo
│   │   ├── profile.py          # /profile, /account
│   │   └── system.py           # /status, /nodes, /capabilities
│   │
│   ├── classifiers/            # Device identification logic
│   │   ├── __init__.py
│   │   ├── confidence_engine.py
│   │   ├── device_classifier.py
│   │   ├── pattern_engine.py
│   │   └── fingerprint_linker.py  # Link randomized MACs
│   │
│   ├── scanners/               # Protocol-specific scanning
│   │   ├── __init__.py
│   │   ├── wifi_scanner.py
│   │   ├── ble_scanner.py
│   │   ├── arp_scanner.py
│   │   └── passive_monitor.py
│   │
│   ├── services/               # Background daemons
│   │   ├── __init__.py
│   │   ├── stance_service.py   # Stance-based scanning
│   │   ├── alert_service.py    # New device alerts
│   │   └── sync_service.py     # Pi<->Potato sync
│   │
│   └── utils/                  # Shared utilities
│       ├── __init__.py
│       ├── db.py               # Database helpers
│       ├── formatting.py       # Message formatting
│       └── validation.py       # Input validation
│
├── interfaces/                 # UI adapters (all call core/commands/)
│   ├── telegram/
│   │   ├── __init__.py
│   │   ├── bot.py              # Main bot loop
│   │   ├── handlers.py         # Message handlers
│   │   └── formatting.py       # Telegram-specific formatting
│   │
│   ├── web/                    # Future web UI
│   │   ├── __init__.py
│   │   ├── app.py              # Flask/FastAPI app
│   │   ├── routes/
│   │   └── templates/
│   │
│   └── cli/                    # Command-line interface
│       ├── __init__.py
│       └── netpet.py           # CLI entry point
│
├── hardware/                   # Device-specific drivers
│   ├── __init__.py
│   ├── gps/
│   │   ├── __init__.py
│   │   └── gps_module.py       # NMEA parsing, fix handling
│   │
│   ├── wifi/
│   │   ├── __init__.py
│   │   ├── adapter_manager.py  # Auto-detect adapters
│   │   └── monitor_mode.py     # Enable/disable monitor
│   │
│   ├── sdr/                    # Software-defined radio
│   │   ├── __init__.py
│   │   ├── flipper.py          # Flipper Zero serial
│   │   ├── bruce.py            # LilyGo T-Embed
│   │   └── cc2531.py           # Zigbee dongle
│   │
│   └── protocols/              # Protocol handlers
│       ├── __init__.py
│       ├── wifi_handler.py
│       ├── ble_handler.py
│       ├── zigbee_handler.py
│       └── zwave_handler.py
│
├── data/                       # Static data files
│   ├── oui/                    # MAC vendor database
│   │   ├── manuf              # Wireshark OUI file
│   │   └── oui_lookup.py
│   │
│   ├── geoip/                  # IP geolocation
│   │   ├── GeoLite2-City.mmdb
│   │   └── GeoLite2-ASN.mmdb
│   │
│   ├── signatures/             # Device fingerprints
│   │   ├── device_signatures.json
│   │   ├── ble_services.json
│   │   ├── dhcp_fingerprints.json
│   │   └── port_services.json
│   │
│   ├── wordlists/              # Pentesting wordlists
│   │   ├── default-passwords.csv
│   │   └── wpa-wordlist.txt
│   │
│   └── assets/                 # UI assets
│       ├── icons/
│       └── themes/
│
├── db/                         # Database management
│   ├── grimoire.db             # Main database
│   ├── vault.db                # Encrypted secrets (SQLCipher)
│   ├── migrations/             # Schema versions
│   │   ├── 001_initial.sql
│   │   ├── 002_add_gps.sql
│   │   └── migrate.py
│   ├── seeds/                  # Initial data
│   │   ├── glossary_terms.json
│   │   └── seed_rules.json
│   └── backups/
│
├── config/                     # Configuration
│   ├── default.yaml            # Default settings
│   ├── potato.yaml             # Le Potato overrides
│   ├── pizero.yaml             # Pi Zero overrides
│   └── secrets.yaml.example    # Template (never commit real)
│
├── tests/                      # Test suite
│   ├── __init__.py
│   ├── conftest.py             # Pytest fixtures
│   ├── test_classifiers/
│   ├── test_commands/
│   └── test_hardware/
│
├── logs/                       # Runtime logs
│   ├── netpet.log
│   ├── investigation.log
│   └── scanner.log
│
├── captures/                   # Packet captures
│   ├── wifi/
│   ├── ble/
│   └── rf/
│
├── _augment/                   # AI context & docs
│   ├── 00_READ_THIS_FIRST.md
│   ├── SCHEMA_REFERENCE.md
│   ├── DEPLOYMENT.md
│   └── phase_3/
│
├── requirements.txt            # Python dependencies
├── pyproject.toml              # Project metadata
└── README.md
```

---

## 🔑 Key Principles

### 1. Commands are Interface-Agnostic
```python
# core/commands/devices.py
def list_devices(filters: dict) -> List[Device]:
    """Returns data, NOT formatted messages"""
    ...

# interfaces/telegram/handlers.py
def handle_devices(args):
    devices = list_devices(parse_filters(args))
    send_telegram_message(format_for_telegram(devices))

# interfaces/web/routes/devices.py
@app.get("/api/devices")
def api_devices():
    return jsonify(list_devices(request.args))
```

### 2. Hardware Abstraction
```python
# hardware/wifi/adapter_manager.py
def get_available_adapters() -> List[Adapter]:
    """Detect all WiFi adapters, return capabilities"""

def get_best_adapter(capability: str) -> Adapter:
    """Get best adapter for monitor_mode, injection, etc."""
```

### 3. Signatures are Data, Not Code
```json
// data/signatures/device_signatures.json
{
  "apple_iphone_randomized": {
    "indicators": {
      "locally_administered_mac": true,
      "dhcp_vendor_class": "MSFT 5.0",
      "hostname_pattern": "^iPhone$|^[A-Za-z]+'s-iPhone$",
      "ports": [62078]
    },
    "classification": {
      "type": "mobile",
      "vendor": "Apple",
      "ownership": "personal"
    },
    "confidence": 0.85
  }
}
```

---

## 📦 What Goes Where

| File Type | Location |
|-----------|----------|
| Business logic | `core/` |
| UI code | `interfaces/` |
| Device drivers | `hardware/` |
| Static data files | `data/` |
| Database stuff | `db/` |
| Test files | `tests/` |
| Config | `config/` |
| Docs for AI | `_augment/` |

---

## 🚫 Rules

1. **Never** put UI code in `core/`
2. **Never** hardcode device patterns in Python - use `data/signatures/`
3. **Never** commit secrets - use `config/secrets.yaml.example`
4. **Always** add new hardware to `KNOWN_HARDWARE.md`
5. **Always** update `SCHEMA_REFERENCE.md` after DB changes

