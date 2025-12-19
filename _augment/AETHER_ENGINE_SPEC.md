# Aether Engine - NetPet System Architecture

> "Aether isn't a system - it's the medium everything flows through."

**Version:** 2.0 | **Updated:** 2025-12-09

---

## What is Aether?

Aether is the **whole architecture** - the rules, data flows, and enforcement policies that make NetPet work. It's not a 6th component sitting next to the others; it's the framework that connects all five systems.

Think of it like the Matrix: the systems exist WITHIN Aether. When we say "Aether Engine," we mean the complete operating model.

In-game, Aether is the explorable space - the network map, the "world" where your companion lives.

---

## The Five Systems

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              AETHER ENGINE                                   │
│    ┌─────────────────────────────────────────────────────────────────────┐  │
│    │                                                                      │  │
│    │  ┌─────────┐     ┌─────────┐     ┌─────────┐     ┌─────────────┐   │  │
│    │  │  CROWN  │────▶│ ORACLE  │────▶│  CORE   │◀────│ FOUNDATION  │   │  │
│    │  │  (edge) │     │ (brain) │     │ (vault) │     │   (hands)   │   │  │
│    │  └─────────┘     └─────────┘     └─────────┘     └──────┬──────┘   │  │
│    │       │                                                  │          │  │
│    │       │              DUMB ◀──┬──▶ SMART                  │          │  │
│    │       │                      │                           │          │  │
│    │       └──────────────────────┼───────────────────────────┘          │  │
│    │                              ▼                                       │  │
│    │                        ┌─────────┐                                   │  │
│    │                        │ KINGDOM │                                   │  │
│    │                        │  (face) │                                   │  │
│    │                        └─────────┘                                   │  │
│    └─────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

| System | Role | Smart/Dumb | Hardware | Description |
|--------|------|------------|----------|-------------|
| **Crown** | Edge monitoring | DUMB | Pi Zero, ESP32 | Packet capture, device discovery, DNS filtering |
| **Oracle** | Analytics/AI | SMART | Le Potato | Pattern detection, anomaly analysis, classification |
| **Core** | Vault + Policy | DUMB | Le Potato | Storage, identity, policy enforcement, audit log |
| **Foundation** | Orchestration | SMART | Le Potato (n8n) | Task execution, workflows, Telegram interface |
| **Kingdom** | User Interface | DUMB | MacBook, Phone | Display, input, visualization |

### DUMB vs SMART

**DUMB systems** don't make decisions. They receive, store, display, or capture - but they don't analyze or choose. They're deterministic, predictable, secure.

**SMART systems** make decisions. They analyze patterns, classify devices, choose what to say. They're where the intelligence lives.

---

## Data Flow

```
                         ╔═══════════════════╗
   WiFi/BLE/RF/Zigbee ──▶║      CROWN        ║──── MQTT ────┐
   (raw captures)        ╚═══════════════════╝               │
                                                              ▼
                                                   ╔═══════════════════╗
                                                   ║      ORACLE       ║
                                                   ║  • classify       ║
                                                   ║  • detect anomaly ║
                                                   ║  • predict        ║
                                                   ╚════════╤══════════╝
                                                            │
              ╔═══════════════════╗                         │ signed observations
   Telegram ──║    FOUNDATION     ║◀────────────────────────┘
   commands   ║  • validate       ║
              ║  • orchestrate    ║
              ║  • execute        ║
              ╚════════╤══════════╝
                       │
                       │ signed intents
                       ▼
              ╔═══════════════════╗
              ║       CORE        ║
              ║  • policy check   ║
              ║  • store/retrieve ║
              ║  • audit log      ║
              ╚════════╤══════════╝
                       │
                       │ formatted output
                       ▼
              ╔═══════════════════╗
              ║      KINGDOM      ║
              ║  • display        ║
              ║  • visualize      ║
              ╚═══════════════════╝
```

### Example: User Types `/devices`

1. **Kingdom** → User sends `/devices` via Telegram
2. **Foundation** → Validates command, checks rate limit
3. **Foundation** → Asks Core: "Can this user see devices?"
4. **Core** → Policy check: YES (user has profile, no restrictions)
5. **Core** → Returns device list from grimoire.db
6. **Oracle** → (optional) Enriches with real-time status
7. **Foundation** → Formats response with game companion voice
8. **Kingdom** → Displays formatted message to user

---

## Cross-Cutting Modules

These capabilities span multiple systems - they're not separate boxes, they're threads that weave through the architecture:

| Module | Primary System | Secondary | What It Does |
|--------|----------------|-----------|--------------|
| **Identity** | Core (stores) | Foundation (manages) | Device/user profiles, persona links, profile→device mappings |
| **Behavior** | Oracle (analyzes) | Foundation (acts) | Pattern detection, anomaly flagging, temporal analysis |
| **Game** | Kingdom (displays) | Foundation (XP logic) | Stages, achievements, companion mood, Tree of Life progression |
| **Category** | Oracle (classifies) | Core (stores) | Self-learning device classification (vendor, patterns, rules) |
| **Prediction** | Oracle | Foundation (alerts) | "What SHOULD happen next" based on learned patterns |

---

## Tree of Life Mapping

The Tree of Life isn't mysticism - it's the data flow architecture:

```
    KETHER (1)           ← Raw input (scans, commands, sensors)
       │
   ┌───┴───┐
CHOKHMAH  BINAH         ← First transform (OUI lookup, schema rules)
   │       │
   └───┬───┘
   TIPHERETH (6)        ← Semantic core (identity resolution, meaning)
       │
   ┌───┴───┐
NETZACH   HOD           ← Drive/Refinement (automation, logging)
   │       │
   └───┬───┘
    YESOD (9)           ← Prediction (what should happen next)
       │
   MALKUTH (10)         ← Manifest output (what user sees)

   ═══════════
   DAATH (hidden)       ← AI bridge (n8n RAG, classifier, attention)
```

### Module Locations

| Sephirah | Layer | Code Location | Function |
|----------|-------|---------------|----------|
| Kether | 1 | `scripts/scanners/*.py` | Raw sensor input |
| Chokhmah | 2 | `core/oui_manager.py` | Vendor/protocol decode |
| Binah | 3 | `db/schema.sql`, `device_signatures.json` | Structure/rules |
| Chesed | 4 | `scripts/devices_command.py -a` | See everything |
| Gevurah | 5 | `core/confidence_engine.py` | Filtering/trust |
| Tiphereth | 6 | `core/aether/narrative_state.py` | Identity + companion state |
| Netzach | 7 | `core/stance_scanner.py` | Continuous monitoring |
| Hod | 8 | `logging`, `classification_writer` | Refinement |
| Yesod | 9 | `core/aether/dialogue_pool.py` | Generate candidate lines |
| Malkuth | 10 | `core/aether/output_formatter.py` | Final user output |
| Daath | 11 | `core/aether/ai_selector.py`, n8n | AI selection/RAG |

---

## Current Implementation Status

### ✅ Built and Working

| Component | Location | Status |
|-----------|----------|--------|
| Device scanning (WiFi/BLE) | `scripts/` | Working |
| OUI vendor lookup | `core/oui_manager.py` | Working |
| Classification system | `scripts/classify_command.py` | Working |
| Self-learning categories | `core/category_learner.py` | **NEW** - Working |
| `/devices` command | `scripts/devices_command.py` | Working |
| `/target` command | `scripts/target_command.py` | Working |
| `/category` command | `scripts/category_command.py` | **NEW** - Working |
| Telegram bot | `scripts/telegram_bot.py` | Working |
| Game state tables | `db/grimoire.db` | Working |
| Aether narrative modules | `core/aether/` | **Built, NOT HOOKED UP** |

### ⚠️ Built But Not Connected

| Component | Location | What's Missing |
|-----------|----------|----------------|
| `narrative_state.py` | `core/aether/` | No commands call it |
| `dialogue_pool.py` | `core/aether/` | Not generating lines for responses |
| `output_formatter.py` | `core/aether/` | Not formatting any output |
| `ai_selector.py` | `core/aether/` | No mood analysis happening |
| `NarrativeEngine` class | `core/aether/__init__.py` | Orchestrator exists, unused |

### ❌ Not Yet Built

| Component | Priority | Notes |
|-----------|----------|-------|
| `/companion` command | HIGH | Direct companion interaction |
| XP rewards on actions | HIGH | Scans/journals should give XP |
| n8n RAG integration | MEDIUM | AI context builder |
| Core gatekeeper | MEDIUM | Validates all cross-system messages |
| WireGuard mesh | LOW | Network isolation between systems |
| Kingdom web UI | LOW | Next.js dashboard |

---

## Game Progression

### Stages 1-10 (Tree of Life Journey)

| Stage | Name | Phase | Companion Mode |
|-------|------|-------|----------------|
| 1 | Awakening | WHISPERS | Symbols only |
| 2 | Impulse | WHISPERS | Symbols + fragments |
| 3 | Structure | WHISPERS | Short fragments |
| 4 | Expansion | WORDS | Simple sentences |
| 5 | Boundaries | WORDS | Direct guidance |
| 6 | Meaning | WORDS | Reflective speech |
| 7 | Drive | CONVERSATION | Full dialogue |
| 8 | Refinement | CONVERSATION | Teaching mode |
| 9 | Prediction | CONVERSATION | Prophetic voice |
| 10 | Manifestation | MANIFESTATION | Full clarity |

### XP Sources (Canonical - in narrative_state.py)

```python
EVENT_XP = {
    'scan': 5,              # WiFi/BLE scans
    'ble_scan': 5,          # BLE specific
    'classify': 10,         # Device classification
    'investigate': 15,      # Investigation
    'journal': 10,          # Journal entry
    'morning_report': 10,   # Morning ritual
    'breathe': 5,           # Breathing exercise
    'alert_acknowledged': 8,
    'threat_blocked': 20,
}
```

---

## Symbol System

NetPet speaks through symbols before words. The companion's vocabulary grows as the player advances.

### Symbol Database

Located at `data/wordlists/`:
- `netpet_symbols.tsv` - 150+ occult/mystical symbols with meanings
- `symbol_relationships.tsv` - Hermetic correspondences between symbols
- `NETPET_SYMBOL_SYSTEM.md` - Full documentation

### WHISPERS Phase Symbols (Stages 1-3)

```
PRESENCE:  𓁹 ☉ ⊙ ◯ ∴    (eye, sun, center)
ALERT:     ⚠︎ ⚡︎ △ ⛤ ⚿    (warning, lightning, pentagram, key)
ATMOSPHERE: ☽ ☾ ∞ ☯︎ ◌    (moon phases, infinity, balance)
CONNECTION: ⊕ ⊗ ★ ✧ ◎    (union, interaction, stars)
ELEMENTS:  🜂 🜄 🜁 🜃 🜲    (fire, water, air, earth, spirit)
```

### Example Companion Messages by Stage

| Stage | Phase | Example Output |
|-------|-------|----------------|
| 1 | WHISPERS | `𓁹 ☉ ∴` |
| 2 | WHISPERS | `☽ watching...` |
| 3 | WHISPERS | `⚡︎ something stirs` |
| 4 | WORDS | `☿ A message approaches.` |
| 5 | WORDS | `♂ Time to act on what you've seen.` |
| 6 | WORDS | `♆ The patterns are becoming clear.` |
| 7+ | CONVERSATION | Full sentences with minimal symbols |

### Journal Syntax

Users can insert symbols in journal entries:

```
{{sun}}   → ☉
{{fire}}  → 🜂
{{moon}}  → ☽
{{key}}   → ⚿
```

### Code Location

- `core/symbol_manager.py` - Symbol lookup, {{slug}} parsing
- `core/aether/output_formatter.py` - Phase-based formatting with symbol pools
- `db/migrations/004_symbols.sql` - Database schema

---

## Database Tables

### Existing (grimoire.db)

- `devices` - Device registry
- `device_classifications` - Device types/categories
- `device_categories` - Self-learning category definitions
- `category_patterns` - Learned patterns per category
- `user_profiles` - User/profile data
- `game_profiles` - XP, alignment scores
- `narrative_state` - Stage, phase, trust, archon pressure
- `journal_entries` - Daily journal content
- `symbols` - Occult/mystical symbol dictionary (NEW)
- `symbol_relationships` - Hermetic correspondences (NEW)
- `symbol_aliases` - User custom shortcuts (NEW)

### Needed

```sql
-- Event logging with sephirah tracking
CREATE TABLE event_log (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER,
    event_type TEXT NOT NULL,
    sephirah INTEGER,           -- 1-10 which layer generated this
    source_module TEXT,
    data TEXT,                  -- JSON payload
    planetary_context TEXT,     -- moon phase, planetary hour
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Unified entity system (future)
CREATE TABLE entities (
    id INTEGER PRIMARY KEY,
    entity_type TEXT NOT NULL,  -- device|user|bot|service
    canonical_name TEXT,
    confidence REAL DEFAULT 0.0,
    is_locked BOOLEAN DEFAULT 0,
    profile_id INTEGER REFERENCES user_profiles(id)
);

-- Entity identifiers (many→one mapping)
CREATE TABLE entity_identifiers (
    entity_id INTEGER REFERENCES entities(id),
    identifier_type TEXT NOT NULL,
    identifier_value TEXT NOT NULL,
    confidence REAL DEFAULT 0.5,
    first_seen DATETIME,
    last_seen DATETIME,
    PRIMARY KEY (entity_id, identifier_type, identifier_value)
);
```

---

## Hardware Deployment

| Device | Systems | IP | Notes |
|--------|---------|-----|-------|
| Le Potato | Core + Foundation + Oracle | 100.72.32.3 (Tailscale) | Master node, all colocated |
| Pi Zero | Crown | 100.117.227.81 | Mobile scout, packet capture |
| MacBook | Kingdom (dev) | Local | UI development only |
| ESP32-CAM | Crown (sensor) | — | Future: motion → MQTT |
| Flipper Zero | Friend | — | Collaborative pentest |
| Bruce (T-Embed) | Friend | — | RF/BLE collaboration |

---

## Phase 1 Priority: Wire the Aether

The most important next step is connecting the existing `core/aether/` modules to the Telegram bot so the companion actually speaks.

### Hook Points Needed

1. **On scan completion** → `NarrativeEngine.apply_event()` with XP
2. **On classify** → Already learns categories, add XP reward
3. **On journal** → Feed to dialogue pool for context
4. **Before any response** → Run through `output_formatter` based on stage
5. **Add `/companion` command** → Direct companion interaction

### Success Criteria

- Running `/scan` gives XP and companion acknowledgment
- Stage 1-3 responses use symbols/fragments
- `/companion` command lets you talk to NetPet directly
- `/game` shows current stage, XP, companion mood

---

## Agent Handoff Prompt

Use this prompt when handing the Aether Engine work to another AI agent:

```
# NetPet Aether Engine - Development Task

You are working on NetPet, a security toolkit running on a Le Potato ARM device.
Your task is to wire up the existing game/companion modules to the Telegram bot.

## Context

NetPet has 5 systems: Crown (edge), Oracle (brain), Core (vault), Foundation (hands), Kingdom (face).
The "Aether Engine" is the whole architecture - not a 6th component.

Game modules exist at `/opt/netpet/core/aether/` but are NOT connected:
- narrative_state.py - Tracks player stage (1-10), phase (WHISPERS→MANIFESTATION), trust, XP
- dialogue_pool.py - Generates 3-4 candidate companion lines based on context
- output_formatter.py - Formats output for current phase (symbols→full text)
- ai_selector.py - Chooses best line based on mood/context
- __init__.py - NarrativeEngine class orchestrates all four

## Your Tasks (in order)

### 1. Hook XP Rewards to Commands
In telegram_bot.py, after successful commands, call:
```python
from core.aether import NarrativeEngine
engine = NarrativeEngine()
engine.apply_event(profile_id, {'type': 'scan', 'xp': 5})
```

XP values: scan=5, classify=10, investigate=15, journal=10

### 2. Add Companion Acknowledgments
After XP is awarded, generate a companion response:
```python
context = {'last_event': 'scan', 'scan_results': results_summary}
companion_msg = engine.generate_companion_response(profile_id, context, 'telegram')
send_telegram_message(companion_msg)
```

### 3. Create /companion Command
```python
elif command == '/companion':
    # If no args, just greet
    # If args, pass as "user_message" in context for dialogue
    context = {'user_message': ' '.join(args)}
    response = engine.generate_companion_response(profile_id, context)
    send_telegram_message(response)
```

### 4. Enhance /game Command
Show current stage, phase, XP, and companion mood from narrative_state table.

## Key Files

- `/opt/netpet/scripts/telegram_bot.py` - Main bot, add hooks here
- `/opt/netpet/core/aether/` - Game modules (read these first)
- `/opt/netpet/db/grimoire.db` - SQLite database
- `netpet_v3/_augment/AETHER_ENGINE_SPEC.md` - Full architecture doc

## Deployment

```bash
# Edit files locally in netpet_v3/
# Deploy to Potato:
sshpass -p '0pH@n1m' scp -o StrictHostKeyChecking=no <file> root@100.72.32.3:/opt/netpet/<path>
sshpass -p '0pH@n1m' ssh root@100.72.32.3 "systemctl restart netpet-telegram"
```

## Constraints

- NEVER modify telegram_bot.py core command routing - only add hooks
- Keep companion responses SHORT in early stages (symbols/fragments)
- Test by SSH-ing to Potato: `python3 -c "from core.aether import NarrativeEngine; ..."`
- Check existing schema before adding tables: `sqlite3 /opt/netpet/db/grimoire.db ".schema"`

## Phase Order

Phase 1 means WHISPERS (stages 1-3): companion speaks in symbols like ∴ λ Ω ⊕
Phase 2 means WORDS (stages 4-6): short cryptic sentences
Phase 3 means CONVERSATION (stages 7-9): full dialogue
Phase 4 means MANIFESTATION (stage 10): teacher/guide voice

The player starts at Stage 1. The system already tracks this in narrative_state table.

## Success Criteria

1. `/scan` results in XP gain + companion acknowledgment
2. `/companion hello` returns appropriate phase-based response
3. `/game` shows stage, XP, phase, and companion mood
4. Early stage responses use text symbols (∴ λ Ω ∞ ⊕ ⊗ ∆ ◊)
```

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 2.0 | 2025-12-09 | Complete rewrite with 5-system architecture, cross-cutting modules, agent handoff |
| 1.0 | 2025-12-01 | Initial behavioral intelligence spec |
