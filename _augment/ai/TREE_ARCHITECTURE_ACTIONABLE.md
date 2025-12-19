# 🌳 TREE OF LIFE - ACTIONABLE ARCHITECTURE

This maps the Tree directly to NetPet code modules and data flow.

---

## THE TEN SEPHIROTH = CODE LAYERS

```
┌─────────────────────────────────────────────────────────────┐
│  KETHER (1) - RAW INPUT                                     │
│  scripts/scanners/*.py, telegram input, GPS, user commands  │
└─────────────────────────────────────────────────────────────┘
              ↓                              ↓
┌─────────────────────────┐    ┌─────────────────────────────┐
│ CHOKHMAH (2) - IMPULSE  │    │ BINAH (3) - STRUCTURE       │
│ core/oui_manager.py     │    │ db/schema.sql               │
│ Protocol decode         │    │ device_signatures.json      │
│ First transform         │    │ Classification rules        │
└─────────────────────────┘    └─────────────────────────────┘
              ↓                              ↓
┌─────────────────────────┐    ┌─────────────────────────────┐
│ CHESED (4) - EXPANSION  │    │ GEVURAH (5) - FILTERING     │
│ /devices -a (see all)   │    │ core/trust_engine.py        │
│ Full scan modes         │    │ Ownership, confidence       │
│ Multi-protocol          │    │ /devices (filtered)         │
└─────────────────────────┘    └─────────────────────────────┘
                      ↓
        ┌─────────────────────────────┐
        │ TIPHERETH (6) - MEANING     │
        │ Device identity resolution  │
        │ Pattern recognition         │
        │ "This IS your iPhone"       │
        │ THE SEMANTIC CORE           │
        └─────────────────────────────┘
              ↓                              ↓
┌─────────────────────────┐    ┌─────────────────────────────┐
│ NETZACH (7) - DRIVE     │    │ HOD (8) - REFINEMENT        │
│ core/stance_scanner.py  │    │ Logging, normalization      │
│ Continuous monitoring   │    │ Error correction            │
│ Automated actions       │    │ Database cleanup            │
└─────────────────────────┘    └─────────────────────────────┘
                      ↓
        ┌─────────────────────────────┐
        │ YESOD (9) - PREDICTION      │
        │ core/prediction_engine.py   │
        │ Anomaly detection           │
        │ "Should be home by 6pm"     │
        │ BUFFER BEFORE ACTION        │
        └─────────────────────────────┘
                      ↓
        ┌─────────────────────────────┐
        │ MALKUTH (10) - MANIFEST     │
        │ Telegram messages           │
        │ Alerts, UI output           │
        │ Actual security actions     │
        │ WHAT USER SEES              │
        └─────────────────────────────┘

        ═══════════════════════════════
        DAATH (Hidden) - THE BRIDGE
        n8n workflows, AI integration
        Cross-device sync, attention
        ═══════════════════════════════
```

---

## ACTIONABLE ITEMS

### PHASE 1: Database + Tracking

**1.1 Add game_state table**
```sql
CREATE TABLE IF NOT EXISTS game_state (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL,
    current_stage INTEGER DEFAULT 1,        -- 1-10 (Malkuth to Kether)
    current_world TEXT DEFAULT 'assiah',    -- assiah/yetzirah/briah/atziluth
    archon_influence REAL DEFAULT 0.0,      -- 0.0-1.0
    companion_clarity REAL DEFAULT 0.1,     -- 0.1-1.0 (how clear companion speaks)
    paths_completed TEXT DEFAULT '[]',      -- JSON array of completed paths
    symbols_unlocked TEXT DEFAULT '[]',     -- JSON array of unlocked symbols
    last_breath_exercise TEXT,              -- timestamp
    total_breath_count INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (profile_id) REFERENCES user_profiles(id)
);
```

**1.2 Add event_log with sephirah tracking**
```sql
CREATE TABLE IF NOT EXISTS event_log (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER,
    event_type TEXT NOT NULL,               -- scan, classify, alert, archon, etc
    sephirah INTEGER,                       -- 1-10 which layer generated this
    source_module TEXT,                     -- which .py file
    data TEXT,                              -- JSON payload
    planetary_context TEXT,                 -- moon phase, planetary hour, etc
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
```

### PHASE 2: Map Commands to Sephiroth

Update `game_engine.py` SPELL_XP to include sephirah:

```python
SPELL_XP = {
    # Kether (1) - Raw input
    '/scan': (5, 'air', 1),
    '/wifi scan': (5, 'air', 1),
    '/ble scan': (5, 'air', 1),
    # Binah (3) - Structure
    '/classify': (10, 'earth', 3),
    # Chesed (4) - Expansion
    '/devices -a': (3, 'air', 4),
    # Gevurah (5) - Filtering
    '/devices': (2, 'air', 5),
    '/trust': (8, 'fire', 5),
    # Tiphereth (6) - Meaning
    '/investigate': (15, 'air', 6),
    '/link': (15, 'water', 6),
    # Netzach (7) - Drive
    '/stance': (5, 'fire', 7),
    # Hod (8) - Refinement
    '/logs': (2, 'air', 8),
    # Yesod (9) - Prediction
    '/predict': (5, 'water', 9),
    '/morning': (10, 'water', 9),
    # Malkuth (10) - Manifest
    '/alert': (5, 'fire', 10),
    '/block': (10, 'fire', 10),
}
```

### PHASE 3: Narrative State Machine

Create `core/narrative_engine.py`:

```python
class NarrativeEngine:
    """Decides what phase player is in, what to say next"""
    
    STAGES = {
        1: {'name': 'awakening', 'companion_mode': 'symbols', 'archon': 'the_flood'},
        2: {'name': 'impulse', 'companion_mode': 'symbols', 'archon': 'the_trigger'},
        3: {'name': 'structure', 'companion_mode': 'symbols', 'archon': 'the_cage'},
        4: {'name': 'expansion', 'companion_mode': 'words', 'archon': 'the_blur'},
        5: {'name': 'boundaries', 'companion_mode': 'words', 'archon': 'the_wall'},
        6: {'name': 'meaning', 'companion_mode': 'words', 'archon': 'the_mirror'},
        7: {'name': 'drive', 'companion_mode': 'sentences', 'archon': 'the_loop'},
        8: {'name': 'refinement', 'companion_mode': 'sentences', 'archon': 'the_maze'},
        9: {'name': 'prediction', 'companion_mode': 'conversation', 'archon': 'the_phantom'},
        10: {'name': 'manifestation', 'companion_mode': 'full', 'archon': None},
    }
    
    def get_companion_response(self, stage: int, event_type: str) -> str:
        """Get appropriate response based on stage"""
        mode = self.STAGES[stage]['companion_mode']
        if mode == 'symbols':
            return self._get_symbol_response(event_type)
        elif mode == 'words':
            return self._get_word_response(event_type)
        # etc...
```

### PHASE 4: Symbol Vocabulary

Create `data/symbols.json`:
```json
{
  "companion": {
    "greeting": ["🔮", "✨", "🌀"],
    "warning": ["⚡", "🔺", "⚠️"],
    "success": ["🌟", "💫", "✅"],
    "presence": ["👁", "🌙", "🔵"],
    "growth": ["🌱", "📈", "⬆️"]
  },
  "archon": {
    "approaching": ["📡", "👀", "🔻"],
    "deception": ["🎭", "🪞", "💭"],
    "attack": ["⚫", "🌀", "❌"]
  },
  "elements": {
    "air": "🜁", "fire": "🜂", "water": "🜄", "earth": "🜃"
  }
}
```

### PHASE 5: Synchronicity Triggers

Create `core/synchronicity_engine.py`:
```python
class SynchronicityEngine:
    """Triggers game events based on real-world data"""
    
    def check_triggers(self, context: dict) -> list:
        triggers = []
        
        # Moon phase
        if context['moon_phase'] == 'full':
            triggers.append({'type': 'clarity_boost', 'strength': 0.3})
        elif context['moon_phase'] == 'new':
            triggers.append({'type': 'archon_strength', 'strength': 0.2})
        
        # Planetary hour
        if context['planetary_hour'] == 'saturn':
            triggers.append({'type': 'structure_lesson', 'sephirah': 3})
        elif context['planetary_hour'] == 'mercury':
            triggers.append({'type': 'communication_boost', 'sephirah': 8})
        
        # Time of day
        hour = context['hour']
        if 3 <= hour <= 4:
            triggers.append({'type': 'veil_thin', 'archon_activity': 0.5})
        
        # Device events
        if context.get('unknown_device_appeared'):
            triggers.append({'type': 'archon_manifestation'})
        
        return triggers
```

---

## IMPLEMENTATION ORDER

1. [ ] Add `game_state` and `event_log` tables to schema
2. [ ] Update `game_engine.py` with sephirah mappings
3. [ ] Create `symbols.json` vocabulary
4. [ ] Create `narrative_engine.py` state machine
5. [ ] Create `synchronicity_engine.py` triggers
6. [ ] Hook into existing commands (start logging sephirah)
7. [ ] Add `/breathe` command (grounding mechanic)
8. [ ] Add companion responses to scan events
9. [ ] Add archon "glitches" to device display
10. [ ] Connect to lunar_utils for planetary triggers

