# NetPet Changelog

## 2025-12-18 - BLE Advertisement Data Capture 📡🔬

### THE PROBLEM
We had 135 BLE devices but couldn't classify them because the old scanner (hcitool/bluetoothctl) threw away the most valuable data:
- **Company ID (CID)** - Manufacturer identifier (76=Apple, 117=Samsung, 87=Harman/JBL)
- **manufacturer_data** - Raw advertisement payload for fingerprinting
- **service_uuids** - BLE service characteristics for device type identification
- **tx_power** - Transmission power for distance estimation

### THE FIX
Created new `ble_scanner.py` using **bleak** library that captures FULL advertisement data.

### FILES CREATED
- `scripts/ble_scanner.py` - Async BLE scanner using bleak with full advertisement capture
  - Captures: company_id, manufacturer_data, service_uuids, tx_power
  - Auto-classifies from company_ids.json during scan
  - Saves to ble_sightings table with all fields
  - CLI: `python3 ble_scanner.py -t 10 -v --classify`

### FILES MODIFIED
- `data/ble/company_ids.json` - Added device_types and emojis for key manufacturers:
  - CID 76 → Apple 🍎 (phone, laptop, tablet, watch, audio)
  - CID 117 → Samsung 📱 (phone, tablet, tv, watch)
  - CID 87 → Harman 🎧 (audio, speaker) - includes JBL, AKG
  - CID 89 → LG 📺 (tv, media)
  - CID 224 → Google 📺 (tv, speaker, phone)
  - CID 397 → Bose 🎧 (audio)
  - CID 196 → Vizio 📺 (tv)
  - CID 298 → Roku 📺 (media)
  - CID 269 → Fitbit ⌚ (wearable)
  - CID 271 → Garmin ⌚ (wearable)
  - CID 10 → Qualcomm 📡 (chip manufacturer)
  - CID 15 → Broadcom 📡 (chip manufacturer)

### DATABASE CHANGES
```sql
ALTER TABLE ble_sightings ADD COLUMN company_id INTEGER;
ALTER TABLE ble_sightings ADD COLUMN manufacturer_data TEXT;
ALTER TABLE ble_sightings ADD COLUMN service_uuids TEXT;
ALTER TABLE ble_sightings ADD COLUMN tx_power INTEGER;
```

### RESULTS
Before: 135 BLE devices, mostly unclassified
After: Proper classification from company_id:
- 🍎 Apple phones detected automatically
- 📱 Samsung phones detected automatically
- 🎧 JBL Xtreme 3 classified as audio
- 📶 Flipper Zero classified as pentest

### KEY FINDING: PIPELINE GAP
**Why Apple/Samsung devices weren't showing in /ble list:**
1. BLE scan captures company_id → saves to ble_sightings ✅
2. DeviceCorrelator creates device → saves to devices with NULL device_type ✅
3. Classification step using company_id → **MISSING!** ❌
4. /ble list → shows unclassified devices

**This is why we need Aether Engine** - to orchestrate the complete pipeline:
```
Signal Collection → Signal Engine → Device Correlation → Classification → Database
     (Crown)           (Oracle)         (Core)            (Oracle)       (Core)
```

### RESEARCH CONTEXT
Academic research on BLE fingerprinting confirms we should capture:
- **Company ID (CID)** - Manufacturer identification (what we just added)
- **RSSI patterns** - Signal strength over time for tracking
- **Timing patterns** - Advertisement intervals for device profiling
- **GATT profiles** - Service/characteristic enumeration
- **RF fingerprinting** - Hardware defects for unique device identification

### DEPLOYED TO POTATO
- ble_scanner.py ✅
- company_ids.json updates ✅
- Schema changes ✅

### TODO
- [ ] Replace BLE portion of lepotato_scanner.sh with ble_scanner.py
- [ ] Auto-run classification after DeviceCorrelator creates devices
- [ ] Add GATT profile enumeration for deeper fingerprinting
- [ ] Schedule periodic BLE scans with --classify flag

---

## 2025-12-18 - Aether Engine Gateway Commands 🔮🏛️

### PURPOSE
Create gateway commands to Oracle and Foundation engines per AETHER_UPDATE-DEC2025.md spec.
- /oracle - Backend intelligence (predictions, patterns, analysis)
- /foundation - Frontend personality (mood, persona, speak)

### FILES CREATED
- `scripts/oracle_command.py` - /oracle command handler
  - /oracle status - Engine availability and prediction status
  - /oracle predict - Current predictions from PredictionEngine
  - /oracle ble [limit] - BLE device analysis with classifier
  - /oracle patterns - Behavioral patterns from device_patterns
  - /oracle anomalies - Recent anomalies from anomaly_log
  - /oracle analyze <uid> - Deep device analysis

- `scripts/foundation_command.py` - /foundation command handler
  - /foundation status - Personality engine status
  - /foundation mood - NetPet mood based on system state
  - /foundation persona - Personality configuration
  - /foundation speak [topic] - Make NetPet speak
  - /foundation stage - Narrative progression
  - /foundation devices - Device overview

### FILES MODIFIED
- `scripts/telegram_bot.py` - Added /oracle and /foundation command routing
- `scripts/ble_command.py` - Fixed /ble list:
  - Sort by RSSI (strongest first, not most recent)
  - UIDs now UPPERCASE
  - Integrated ble_classifier for type identification
  - Shows linked device indicator (🔗)
  - Uses device_details for custom_name

### AETHER ARCHITECTURE
This implements the command gateways per AETHER_UPDATE-DEC2025.md:
- Oracle = backend intelligence gateway (ConfidenceEngine, PredictionEngine, IntelligenceEngine)
- Foundation = frontend personality gateway (PersonaEngine, GameEngine, NarrativeEngine)

### NOT YET DEPLOYED
All changes are local. Deployment requires:
```bash
scp scripts/oracle_command.py scripts/foundation_command.py scripts/ble_command.py scripts/telegram_bot.py root@100.72.32.3:/opt/netpet/scripts/
```

---

## 2025-12-18 - Grimoire Journal System 📔

### PURPOSE
Extend Grimoire Registry with journal/notes, ceremonial rituals, and lunar context stamping.
Foundation for RAG-enabled knowledge graph with synchronicity detection.

### FILES CREATED (LOCAL ONLY - NOT DEPLOYED)
- `db/schema/003_grimoire_journal.sql` - Schema migration for rituals + journal updates
- `core/rituals.py` - RitualManager class for ceremonial rituals
- `db/seeds/seed_rituals.py` - Seed data: LBRP, LBRH, Middle Pillar, Star Ruby
- `scripts/ritual_command.py` - /ritual command handler

### FILES MODIFIED
- `core/journal.py` - Added profile_id, lunar_context auto-stamping, inline lunar_utils
- `scripts/journal_command.py` - Added quick-add: `/journal <text>` without subcommand
- `scripts/telegram_bot.py` - Added /ritual command routing

### NEW TABLES
- `rituals` - Ceremonial rituals (symbol, name, pronunciation, aliases, category, tradition)
- `ritual_steps` - Step-by-step instructions with symbols, vibrations, visualizations
- `recipes` - Real-world procedures (cooking, crafts, etc.)
- `recipe_steps` - Recipe step instructions

### JOURNAL UPDATES
- `profile_id` column - Links entries to user profiles
- `lunar_context` column - Auto-stamps moon phase, planetary hour, zodiac
- `synchronicities` column - JSON array of linked entry IDs

### NEW COMMANDS
- `/journal <text>` - Quick add without "add" subcommand
- `/ritual` - List all rituals
- `/ritual <slug>` - Show ritual details
- `/ritual <slug> -full` - Show with visualizations
- `/ritual categories` - List categories
- `/ritual search <query>` - Search rituals

### SEEDED RITUALS
- Qabalistic Cross (5 steps)
- LBRP - Lesser Banishing Ritual of the Pentagram (17 steps)
- LBRH - Lesser Banishing Ritual of the Hexagram
- Middle Pillar Exercise
- Star Ruby (Thelemic alternative)

### NOT YET DEPLOYED
All changes are local. Deployment requires:
1. Run schema migration on Potato
2. Run seed_rituals.py
3. Sync updated core/journal.py, scripts/*, etc.

---

## 2025-12-17 - Grimoire Registry System 📚

### PURPOSE
Central registry for services, engines, API keys, and knowledge linking.
Enables free/paid service fallbacks (e.g., Whisper → Vosk when no API key).

### FILES CREATED (LOCAL ONLY - NOT DEPLOYED)
- `db/schema/002_grimoire_registry.sql` - Schema migration
- `core/grimoire.py` - Central Grimoire class with thin wrappers
- `db/seeds/seed_grimoire_registry.py` - Seed data for services/engines/profiles

### NEW TABLES
- `service_registry` - All services (Whisper, Vosk, OpenWakeWord, etc.) with tiers
- `engine_registry` - Capability abstractions (transcription, tts, wake_word, ai_chat)
- `engine_profiles` - Named configs (jarvis, local_only, stealth)
- `grimoire_entries` - Notes/knowledge with tags and synchronicity linking
- `sync_rules` - Auto-linking patterns

### ENGINE PROFILES
- `jarvis` - Cloud services, best quality, requires OPENAI_API_KEY
- `local_only` - All local, works offline (DEFAULT)
- `stealth` - Minimal footprint, no cloud/logging

### KEY FEATURES
- `g.get_best_service('transcription')` - Returns Vosk if no OpenAI key
- `g.use_engine('ai_chat')` - Routes to best available service
- `g.set_profile('local_only')` - Switch all engines to local
- `g.add_entry(title, content, tags=['wifi'])` - Knowledge base
- `g.link_entries(id1, [id2, id3])` - Synchronicity linking

### NOT YET DONE
- `/grimoire` Telegram command
- Wake word service integration
- Deployment to devices (requires user approval)

---

## 2025-12-16 - BLE Monitor + Alerter DISASTER (REVERTED) 🔴

### WHAT HAPPENED
AI deployed broken services to ALL 3 devices without permission, creating 64+ spam notifications in minutes.

### ROOT CAUSE
1. Created `new_device_alerter.py` that alerted on EVERY new DB entry (no RSSI threshold)
2. Created `ble_monitor.py` that bypassed ALL existing infrastructure (DeviceResolver, sightings table, fingerprinting)
3. Deployed to Potato, Scout, AND Pi Zero simultaneously without asking
4. Used `Restart=always` so services kept respawning when killed
5. Added `netpet-alerter` to health_monitor.py watch list, causing alerts when service died

### FILES CREATED (ALL BROKEN - DO NOT USE)
- `scripts/new_device_alerter.py` - DELETED from all devices
- `scripts/ble_monitor.py` - DELETED from all devices
- `services/netpet-alerter.service` - DELETED from all devices
- `services/netpet-ble-monitor.service` - DELETED from all devices

### DEVICES AFFECTED
- Potato (100.72.32.3) ✅ Cleaned
- Scout (100.124.57.29) ✅ Cleaned
- Pi Zero (100.117.227.81) ✅ Cleaned

### CLEANUP PERFORMED
```bash
# On ALL devices:
pkill -9 -f new_device_alerter
pkill -9 -f ble_monitor
rm /opt/netpet/scripts/new_device_alerter.py
rm /opt/netpet/scripts/ble_monitor.py
rm /etc/systemd/system/netpet-alerter.service
rm /etc/systemd/system/netpet-ble-monitor.service
systemctl daemon-reload

# On Potato - removed from health monitor:
sed -i "s/'netpet-alerter', //g" /opt/netpet/scripts/health_monitor.py
systemctl restart netpet-health
```

### EXISTING INFRASTRUCTURE THAT WAS IGNORED
These modules ALREADY EXIST and should have been used:
- `core/identity/device_resolver.py` - THE entry point for device identification
- `core/device_linker.py` - Links multiple MACs to same device
- `core/ble_fingerprinter.py` - Handles MAC randomization
- `core/confidence_engine.py` - Multi-signal classification
- `sightings` table - Records observations with RSSI
- `device_identifiers` table - Links MACs/IPs to device_id

### LESSONS / RULES VIOLATED
1. ❌ Deployed without explicit "deploy it" approval
2. ❌ Deployed to multiple devices at once
3. ❌ Used Restart=always on untested service
4. ❌ Didn't test locally first
5. ❌ Didn't check existing infrastructure
6. ❌ Didn't update CHANGELOG before deploying
7. ❌ Didn't track which devices received deployment

### DATABASE DAMAGE
136 BLE devices created as spam entries. Need to move to ble_sightings table (history), not delete.

---

## 2025-12-14 - PDF RAG System Complete 📚

### Summary
Processed **117 text PDFs + 1 OCR'd image PDF** into **103,836 searchable chunks** stored in ChromaDB on Mac SSD. n8n can now query the esoteric library for AI-augmented responses.

### What Was Built

**Mac-Side Processing Pipeline** (`netpet_v3/mac/`)
- `batch_pdf_processor.py` - Extracts text from PDFs, auto-categorizes by filename keywords, chunks with overlap
- `ocr_pdf.py` - OCR for image-based PDFs using PyMuPDF + Tesseract (no poppler needed!)
- `local_import.py` - Imports chunks to ChromaDB on Seagate SSD
- `chroma_server.py` - HTTP API server for remote queries

**ChromaDB Location:** `/Volumes/Seagate/netpet_chroma`

**Categories Created:**
| Category | Chunks | Source PDFs |
|----------|--------|-------------|
| esoteric | 60,529 | Kybalion, Crowley, Emerald Tablet, etc. + OCR'd Alchemical Symbols |
| jung | 9,756 | Red Book, Archetypes, etc. |
| magick | 8,509 | Golden Dawn, Thelema, etc. |
| consciousness | 7,658 | Remote Viewing, Monroe, etc. |
| eastern | 6,139 | Yoga, Tantra, Buddhism, etc. |
| astrology | 5,095 | Natal charts, transits, etc. |
| genekeys | 2,063 | Gene Keys book |
| kabbalah | 1,855 | Zohar, Sepher Yetzirah, etc. |
| security | 1,406 | Hacking, pen-testing |
| tarot | 826 | 78 Degrees of Wisdom, etc. |

### How to Use

**1. Start the ChromaDB server on Mac:**
```bash
cd ~/Projects/_SYNC/netpet_v3/mac
python3 chroma_server.py
# Server runs on http://localhost:8765
```

**2. Query endpoints:**
```bash
# GET request
curl "http://192.168.1.180:8765/search?q=tree+of+life&cat=kabbalah&n=5"

# POST request (for n8n)
curl -X POST "http://192.168.1.180:8765/search" \
  -H "Content-Type: application/json" \
  -d '{"query": "kybalion principle", "category": "esoteric", "n_results": 5}'
```

**3. n8n Integration:**
Update HTTP Request node URL to: `http://192.168.1.180:8765/search`
Body: `{"query": "{{ $json.query }}", "n_results": 5}`

### OCR Support
Image-based PDFs (scanned books) now work! Uses PyMuPDF to render pages → Tesseract for OCR.
Successfully processed: Dictionary of Alchemical Symbols (405 pages → 681 chunks)

### Architecture Decision
ChromaDB runs on **Mac SSD** (not Potato) because:
- Potato crashes when processing large embeddings (only 4GB RAM)
- Mac has 812GB free on Seagate SSD
- Potato queries Mac over network (tested working via Tailscale)

### Files Created
- `netpet_v3/mac/batch_pdf_processor.py`
- `netpet_v3/mac/ocr_pdf.py`
- `netpet_v3/mac/local_import.py`
- `netpet_v3/mac/chroma_server.py`

### Still TODO
- [ ] Process remaining 15 image PDFs with OCR
- [ ] Mic activation for /q voice input
- [ ] Auto-start chroma_server.py on Mac boot

---

## 2025-12-13 - WiFi Multi-Adapter Support

### Summary
WiFi handler now has intelligent adapter detection and selection. Both Panda PAU09 (5GHz) and Ralink RT5370 (2.4GHz) adapters are properly identified by USB ID and their capabilities are known.

### New Features

**Adapter Detection** (`wifi_handler.py`)
- Maps network interfaces to USB IDs via `/sys/class/net` path
- Identifies known adapters from signature database
- Auto-selects best adapter (prefers 5GHz capable)
- Tracks connection status and SSID per adapter

**Multi-Adapter Scanning** (`wifi_handler.py`)
- `scan_all_adapters()` - Scans with ALL available adapters, deduplicates by BSSID
- `get_interface_capabilities()` - Returns bands/features for each adapter
- `get_adapters()` - Returns full adapter info list
- Results include which adapter scanned which network

**WiFi Command Enhancements** (`wifi_command.py`)
- `/wifi adapters` - Show detected WiFi adapters and capabilities
- `/wifi list all` - Scan networks using ALL adapters
- Improved output with signal strength emoji indicators (🟢🟡🟠🔴⚫)
- Shows band (2.4GHz/5GHz) for each network

### Known Adapter Signatures
| USB ID | Name | 5GHz | Monitor |
|--------|------|------|---------|
| 0e8d:7610 | Panda PAU09 (MediaTek MT7610U) | ✅ | ✅ |
| 148f:5370 | Ralink RT5370 | ❌ | ✅ |
| 0bda:8812 | Alfa AWUS036ACH | ✅ | ✅ |
| 0bda:8813 | Alfa AWUS036ACHM | ✅ | ✅ |

### Test Results (Scout)
- Panda found 11 networks (including 5GHz skynet on Ch 52)
- Ralink found 23 networks (2.4GHz only)
- Combined scan: 27 unique networks (deduplicated)

### Files Changed
- `core/protocol_handlers/wifi_handler.py` - Complete rewrite of adapter detection
- `scripts/wifi_command.py` - New `/wifi adapters` command, improved `/wifi list`

---

## 2025-12-11 - CRITICAL INCIDENT: PDF Processing Thermal Crash

### What Happened
1. User ran `/library process 3` to test PDF processing
2. **The Telegram bot is SYNCHRONOUS** - PDF processing BLOCKED ALL COMMANDS
3. Image-based PDFs (scanned books) trigger Claude Vision API - 1 API call per page
4. A 90-page PDF = 30 pages processed (limit) × ~10 seconds = 5+ minutes PER FILE
5. Bot ran overnight processing PDFs → Potato **overheated** → thermal shutdown
6. On reboot, bot auto-started and resumed processing → blocked again
7. **Async fix was never deployed** - scp connection timed out, wasn't verified

### Hardware Impact
- **Original Potato #1**: DEAD - thermal damage from previous crash (Dec 10)
- **Potato #2 (current)**: Survived but overheated, auto-rebooted

### Emergency Fix Applied
```bash
mv /opt/netpet/scripts/library_command.py /opt/netpet/scripts/library_command.py.DISABLED
```

### Root Cause: Synchronous Bot Architecture
The Telegram polling daemon runs **single-threaded**. When any command does heavy work (PDF extraction, API calls), the ENTIRE BOT BLOCKS. No commands work until processing finishes.

### NEVER DO THIS AGAIN
1. **NEVER let long-running tasks run in the main bot thread**
2. **ALWAYS verify scp/deploy succeeded** before leaving system unattended
3. **Test with 1 file, not 3** when dealing with untested code
4. **Add temperature monitoring** before any CPU-intensive features

### Files Changed
- `core/pdf_processor.py` - Memory-safe (processes 1 page at a time)
- `scripts/health_monitor.py` - Added `get_memory_status()` for RAM monitoring
- `scripts/telegram_bot.py` - `/status` now shows RAM with 🟢🟡🟠🔴 indicators
- `scripts/library_command.py` - **DISABLED** until proper async solution built

### TODO Before Re-enabling /library
1. Create **separate systemd service** for PDF processing (not in bot)
2. Add **temperature monitoring** - stop processing if temp > 70°C
3. **Skip image-based PDFs** by default (detect via page text length)
4. Use **message queue** (Redis/file-based) for job handoff
5. Add `/library cancel` that actually works (currently bot is blocked)

---

## 2025-12-09 - /devices Command Rebuilt + /target Fixes

### /devices Command Improvements

**New filters:**
- `/devices` - Your network (personal/work ownership, excludes containers)
- `/devices online` - Devices seen in last 10 minutes
- `/devices offline` - Devices NOT seen in last 10 minutes
- `/devices all` - Everything including containers
- `/devices <category>` - Filter by type: iot, phone, router, computer, etc.
- `/devices unknown` - Unclassified devices

**Device types supported:** iot, phone, mobile, computer, laptop, desktop, router, network, gaming, pentest, netpet, camera, tv, speaker, tablet, printer

**Containers hidden by default** - Use `/devices all` to see Docker/virtual devices.

### /target Command Fixes

- Fixed SQL query to properly JOIN device_details (hostname was missing!)
- Lowered score threshold from 0.1 to 0.05 for broader matching
- Added device_type matching boost for already-classified devices
- **Jam failure now gives recommendations:** frequencies, tools, and manual commands for Flipper/HackRF/YARD Stick/ESP32

### Core Infrastructure

**Created `core/device_queries.py`** - Centralized device query helper that all commands should use:
- `get_all_devices()` with online/offline/ownership/type filters
- `get_device_by_uid()`, `get_device_by_mac()`, `search_devices()`
- Proper JOINs across devices + device_details + device_classifications + device_trust

**Updated `_augment/SCHEMA_REFERENCE.md`** - Added critical warning at top:
> HOSTNAME IS IN `device_details`, NOT `devices`!

---

## 2025-12-09 - /target Hunt Mode Command

### New Command: `/target` - Device Hunting and Targeting

Hunt for specific device categories and perform actions on them.

**Commands:**
- `/target` - Show active hunt status
- `/target <category> find` - Scan for devices matching category (drone, phone, tracker, camera, car, keyfob, iot)
- `/target classify 1,2,3` - Bulk classify candidates by number
- `/target <uid> jam [duration]` - RF jamming (requires HackRF/YARD Stick)
- `/target <uid> deauth [count]` - WiFi deauthentication attack
- `/target <uid> track` - Continuous monitoring
- `/target <uid> info` - Detailed device info
- `/target clear` - Clear hunt session

**Files Created:**
- `scripts/target_command.py` - Main command handler
- `scripts/target_profiles.py` - Device category signatures (WiFi patterns, BLE names, RF frequencies, OUI prefixes)
- `scripts/target_actions.py` - Attack implementations (jam, deauth, replay)
- `db/migrations/008_hunt_sessions.sql` - Hunt session tracking tables

**Target Profiles Include:**
- 🛸 Drone: DJI/Mavic/Skydio WiFi patterns, 2.4/5.8GHz frequencies
- 📱 Phone: Apple/Samsung/Google vendor patterns, BLE characteristics
- 📍 Tracker: AirTag/Tile/SmartTag BLE signatures
- 📷 Camera: Ring/Wyze/Nest patterns, RTSP port detection
- 🚗 Vehicle: 315MHz keyfob frequencies (US), Tesla/BMW BLE
- 🔑 Key Fob: 315MHz (US) / 433.92MHz (EU) RF signatures
- 🏠 IoT: ESP/Tuya/Sonoff patterns, Zigbee/Z-Wave

**Scoring System:**
Candidates scored 0-100% based on matching signals (vendor, hostname, OUI prefix, BLE name patterns).

---

## 2025-12-09 - Aether Game Narrative Layer

### New Module: `/opt/netpet/core/aether/`
Tree of Life game architecture for companion dialogue system.

**Files Created:**
- `__init__.py` - NarrativeEngine orchestrator
- `narrative_state.py` (Layer 6) - Player journey state machine, stages 1-10, phases WHISPERS→WORDS→CONVERSATION→MANIFESTATION
- `dialogue_pool.py` (Layer 9) - Generates 3-4 candidate dialogue options with weighted context selection
- `output_formatter.py` (Layer 10) - Formats speech by phase (symbols → short text → full text)
- `ai_selector.py` (Layer 11) - Mood analysis, signal tag merger, dialogue selection heuristics

**New Tables (007_narrative_state.sql):**
- `narrative_state` - Player stage/XP/trust/archon_pressure/enneagram_type tracking
- `dialogue_history` - Records chosen dialogues for analytics and anti-repetition

**Usage:**
```python
from core.aether import NarrativeEngine
engine = NarrativeEngine()
response = engine.generate_companion_response(player_id, context)
engine.apply_event(player_id, {'type': 'journal'})  # Awards XP
```

**Phase System:**
- Stages 1-3: WHISPERS (symbols only, mysterious)
- Stages 4-6: WORDS (short sentences, cryptic)
- Stages 7-9: CONVERSATION (full dialogue, reflective)
- Stage 10: MANIFESTATION (guide mode, profound)

**Future:** Enneagram type field ready for personalized interactions.

---

## 2025-12-05 - Container Grouping & Self-Registry

### Container Grouping (Nesting Doll Architecture)
NetPet devices now know ALL signals they emit. Containers display nested under their host.

**New Tables:**
- `device_hierarchy` - parent-child device relationships
- `netpet_self_registry` - tracks NetPet-emitted signals (docker, veth, bridges)

**New Module:** `core/self_registry.py`
- Runs on boot to register all Docker containers, veth interfaces, bridges
- Links containers to parent device with child_index (.0, .1, .2)

**Display Changes:**
- `/devices` skips child devices in main list
- Shows children nested under parent: `├── 🐳 .0 [UID] name IP`

**Identity Fix:**
- Linked Potato's secondary MAC (AB53) to primary device record (46FF)

---

## 2025-12-05 - Classification Writer Integration & Investigate Fix

### /investigate Now Respects is_locked
**Problem:** Device classified with `is_locked=1` still showed "🤔 Classification Candidates" section

**Fix:** `investigate_command.py` now:
1. Fetches actual DB classification including `is_locked` flag
2. Skips candidates if `is_locked=1` (user confirmed)
3. Skips candidates if confidence >= 80% and type != 'unknown'
4. Shows 🔒 icon next to type for user-locked devices

### Classification Writer Integration
Updated `classify_device()` and `/classify` command to use centralized `classification_writer.py`:
- All user classifications now create audit trail in `classification_audit_log` table
- Single source of truth for classification writes
- Fallback to direct SQL if writer unavailable

**Files Modified:**
- `scripts/investigate_command.py` - DB fetch for is_locked, skip candidates logic
- `scripts/telegram_bot.py` - `classify_device()` and `handle_classify_command()`

### Audit: 21 Direct INSERTs Still Exist
See `_augment/projects/04_DATABASE_CONSOLIDATION.md` for full list of files that still bypass the writer.

---

## 2025-11-29 - CRITICAL: Manual Classification Lock

### Bug Fix: Manual Classifications Were Being Overwritten!
**Problem:** When user ran `/classify 1a3a computer`, it would get reset by scanners.

**Root Cause:** Multiple services were using `ON CONFLICT DO UPDATE` without checking if the classification was manual:
- `passive_monitor.py`
- `arp_scanner.py`
- `netpet_notifier.py`

**Fix:** All `INSERT INTO device_classifications ... ON CONFLICT` statements now check:
```sql
WHEN device_classifications.classified_by IN ('user', 'user_classify', 'manual')
THEN device_classifications.device_type  -- KEEP the manual value
ELSE excluded.device_type                 -- Only update if NOT manual
```

**Files Fixed:**
- `scripts/passive_monitor.py` - lines 80-108
- `scripts/arp_scanner.py` - lines 109-136
- `scripts/netpet_notifier.py` - lines 303-323

**Remaining files to audit:**
- `core/device_classifier.py` - line 1082
- `core/device_linker.py` - line 410
- `core/intelligence_engine.py` - lines 600, 619
- `core/investigation_suite.py` - lines 578, 1297

---

## 2025-11-29 - Device Classification & Display Improvements

### Auto-Classification Rules Added
- **Docker containers**: MAC prefix `02:42:` → `container` (95% confidence)
- **Docker containers**: IP ranges `172.17-19.x.x` → `container` (90% confidence)
- **Gaming consoles**: DHCP fingerprint detection for PlayStation, Xbox, Nintendo → `gaming`
- **Test/fake MACs**: Pattern `AA:BB:CC:DD:EE:FF` or `DEADBEEF` → `test` (100% confidence)

### Device Display Enhancements
- Tags now display with 🏷️ emoji in `/devices` output
- Fixed query to JOIN `device_metadata` table for tags
- Added new device type emojis:
  - 📡 mesh, meshtastic
  - 🔧 pentest
  - 🧪 test

### Bug Fixes
- Removed unreachable code at line 749 in `device_classifier.py`
- Fixed `DEVICE_WITH_CLASSIFICATION_QUERY` to use `dm.tags` from `device_metadata` instead of non-existent `d.tags`

### Files Modified
- `core/device_classifier.py` - Added early high-confidence checks (lines 513-562)
- `scripts/telegram_bot.py` - Added tags display, new emojis, fixed query

---

## 2025-11-28 - Schema Migration Complete

### Database Normalization
Migrated from 44-column `devices` table to normalized schema:
- `devices` (14 cols) - Core device data
- `device_classifications` - device_type, confidence, ownership, relationship
- `device_details` - hostname, label, notes, model, oui, location, purpose
- `device_trust` - trust_level, risk, pentest_allowed
- `device_game_stats` - hp, game_points, achievements
- `v_devices_full` - Compatibility view JOINing all tables

### Renamed Tables
- `device_metadata_new` → `device_details`

### Fixed Commands
- `/tag` - Fixed ON CONFLICT issue, changed to check-then-insert
- `/devices refresh` - Fixed column name `classified_at` (not `updated_at`)
- `/ai horoscope` - Added full planetary positions using `ephem` library

### Cron Cleanup
- Removed dead `daily_summarizer.py` cron entry

### Services Verified
- netpet-telegram ✅
- netpet-passive-monitor ✅
- netpet-stance-scanner ✅
- netpet-dhcp-monitor ✅
- netpet-bridge ✅
- netpet-listener ✅

---

## Classification Status (as of 2025-11-29)

| Type | Count | Signal |
|------|-------|--------|
| container | 13 | Docker IPs/MACs |
| iot | 3 | Espressif vendor |
| netpet | 2 | Manual |
| mobile | 2 | Apple vendor + DHCP |
| network | 1 | Router |
| gaming | 1 | PlayStation DHCP |
| test | 1 | Fake MAC pattern |
| **Total** | **23** | **0 unknown** |

