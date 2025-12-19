# Grimoire Journal System Specification
## 🔮 The Phenomenaut's Knowledge Graph

**Project**: Grimoire Journal + Rituals + Synchronicity System  
**Status**: PLANNING  
**Created**: 2025-12-17  
**Depends On**: Grimoire Registry System (✅ COMPLETE)

---

## Overview

Extend the Grimoire Registry to include a unified **Journal/Notes/Knowledge** system with:
- Project-categorized notes
- Profile-linked entries (for multi-user)
- Lunar context auto-stamping
- Ritual/recipe storage with structured format
- Symbol dictionary integration
- RAG-ready tagging for synchronicity detection

---

## Existing Infrastructure (DO NOT REBUILD)

### Already Built:
| Component | Location | Status |
|-----------|----------|--------|
| `journal_entries` table | grimoire.db | ✅ Exists (needs FK to profile) |
| `core/journal.py` | netpet_v3/core/ | ✅ Working |
| `journal_command.py` | netpet_v3/scripts/ | ✅ Working |
| `lunar_utils.py` | _sync/core/ | ✅ Python version |
| `lunar-utils.js` | HeckSec/web-vault/utils/ | ✅ JS version |
| `symbol_manager.py` | netpet_v3/core/ | ✅ Working |
| `symbols` table | grimoire.db | ✅ ~100 symbols seeded |
| `NETPET_SYMBOL_SYSTEM.md` | netpet_v3/data/wordlists/ | ✅ Documentation |
| `esoteric_scheduler.py` | netpet_v3/core/ | ✅ Moon phases for scans |
| HeckSec journal.js | web-vault/journal.js | ✅ GUI module |

### New Tables Needed:
| Table | Purpose |
|-------|---------|
| `rituals` | Ceremonial magick procedures (pentagram, hexagram, etc.) |
| `recipes` | Real-world recipes (cooking, potions, etc.) |
| `ritual_steps` | Step-by-step instructions with symbols |

---

## Phase 1: Schema Migration (003_grimoire_journal.sql)

### 1.1 Update journal_entries
```sql
-- Add profile_id FK and lunar context
ALTER TABLE journal_entries ADD COLUMN profile_id INTEGER REFERENCES user_profiles(id);
ALTER TABLE journal_entries ADD COLUMN lunar_context TEXT; -- JSON
ALTER TABLE journal_entries ADD COLUMN synchronicities TEXT; -- JSON array of entry IDs
```

### 1.2 Rituals Table
```sql
CREATE TABLE rituals (
  id TEXT PRIMARY KEY,           -- rit_<uuid8>
  name TEXT NOT NULL,            -- "Lesser Banishing Ritual of the Pentagram"
  slug TEXT UNIQUE NOT NULL,     -- "lbrp"
  category TEXT NOT NULL,        -- banishing, invoking, consecration
  tradition TEXT,                -- golden_dawn, thelema, chaos, personal
  element TEXT,                  -- fire, water, air, earth, spirit
  planet TEXT,                   -- linked planet
  purpose TEXT,                  -- What it accomplishes
  duration_minutes INTEGER,
  difficulty INTEGER DEFAULT 1,  -- 1-5
  tags TEXT,                     -- JSON array
  notes TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE ritual_steps (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ritual_id TEXT NOT NULL REFERENCES rituals(id),
  step_order INTEGER NOT NULL,
  direction TEXT,                -- east, south, west, north, center
  action TEXT NOT NULL,          -- "Trace pentagram", "Vibrate name"
  vibration TEXT,                -- Word/name to vibrate
  symbol_slug TEXT,              -- Reference to symbols table
  gesture TEXT,                  -- "Sign of Enterer", "Sign of Silence"
  visualization TEXT,            -- What to visualize
  notes TEXT
);
```

---

## Phase 2: Core Module Updates

### 2.1 Update core/journal.py
- Add `profile_id` parameter to `add_entry()`
- Auto-stamp `lunar_context` on every entry
- Add `link_synchronicities()` method

### 2.2 Create core/rituals.py
- `RitualManager` class
- `get_ritual(slug)` → full ritual with steps
- `list_rituals(category=, tradition=)`
- `format_ritual_display()` → Telegram/CLI format
- `format_ritual_gui()` → HeckSec GUI format

### 2.3 Update core/grimoire.py
- Add `get_lunar_context()` (import from lunar_utils)
- Add `add_journal_entry()` convenience method
- Add `get_ritual()` convenience method

---

## Phase 3: Seed Data

### 3.1 Rituals to Seed
| Slug | Name | Tradition | Steps |
|------|------|-----------|-------|
| `lbrp` | Lesser Banishing Ritual of the Pentagram | Golden Dawn | ~15 |
| `lbrh` | Lesser Banishing Ritual of the Hexagram | Golden Dawn | ~12 |
| `middle_pillar` | Middle Pillar Exercise | Golden Dawn | ~10 |
| `qabalistic_cross` | Qabalistic Cross | Golden Dawn | 4 |
| `star_ruby` | Star Ruby | Thelema | ~15 |
| `supreme_pentagram` | Supreme Invoking Ritual of the Pentagram | Golden Dawn | ~25 |

### 3.2 Symbols for Rituals
- Eagle (Scorpio/Water) 🦅
- Lion (Leo/Fire) 🦁
- Bull (Taurus/Earth) 🐂
- Man/Angel (Aquarius/Air) 👼
- Pentagrams by element
- Hexagrams by planet

---

## Phase 4: Telegram Commands

### 4.1 Update /journal Command
```
/journal                    - Show help
/journal <text>             - Quick add (no subcommand needed!)
/journal add -p NETPET -t bug,fix <text>
/journal list [project]     - List entries
/journal view <id>          - View entry with lunar context
/journal search <query>     - Search (uses RAG later)
```

### 4.2 New /ritual Command
```
/ritual                     - List all rituals
/ritual lbrp                - Show LBRP steps
/ritual lbrp -full          - Show with symbols & visualizations
/ritual lbrp -timer         - Guided ritual with timing
/ritual categories          - List ritual categories
```

---

## Phase 5: HeckSec Vault GUI

### 5.1 Journal Tab Updates
- Link to profile selector (existing)
- Show lunar context badge on entries
- Tag autocomplete from existing tags
- Synchronicity suggestions

### 5.2 Rituals Tab (New)
- Ritual browser by tradition/category
- Step-by-step viewer with symbols
- Timer mode for practice
- Personal notes per ritual

---

## Phase 6: Synchronicity Detection (RAG)

### 6.1 Auto-tagging Rules
```python
SYNC_RULES = {
    # Tag entries by lunar context
    'full_moon': ['manifestation', 'completion', 'peak'],
    'new_moon': ['beginning', 'intention', 'seed'],
    # Tag by symbols found
    'symbol:sun': ['consciousness', 'vitality', 'success'],
    'symbol:saturn': ['limitation', 'structure', 'karma'],
    # Tag by time patterns
    'planetary_hour:mercury': ['communication', 'travel', 'learning'],
}
```

### 6.2 ChromaDB Integration (Future)
- Embed journal entries for semantic search
- Find synchronicities across time
- Link related entries automatically

---

## Implementation Order

1. ✅ **DONE**: Grimoire Registry (services, engines, profiles)
2. **NEXT**: Schema migration (003_grimoire_journal.sql)
3. Update core/journal.py with profile_id + lunar_context
4. Create core/rituals.py
5. Seed ritual data
6. Update /journal command
7. Create /ritual command
8. HeckSec GUI updates (journal tab)
9. HeckSec Rituals tab
10. Synchronicity/RAG integration

---

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `db/schema/003_grimoire_journal.sql` | CREATE | Schema migration |
| `db/seeds/seed_rituals.py` | CREATE | Ritual seed data |
| `core/rituals.py` | CREATE | RitualManager class |
| `core/journal.py` | MODIFY | Add profile_id, lunar_context |
| `core/grimoire.py` | MODIFY | Add convenience methods |
| `scripts/journal_command.py` | MODIFY | Allow /journal <text> directly |
| `scripts/ritual_command.py` | CREATE | /ritual command handler |
| HeckSec `rituals.js` | CREATE | GUI for rituals tab |

---

## User Profile Linking

Current user: **phenomenaut** (profile_id to be determined)
All existing journal_entries must be linked to this profile.

```sql
-- Migration: Link existing entries to profile
UPDATE journal_entries
SET profile_id = (SELECT id FROM user_profiles LIMIT 1)
WHERE profile_id IS NULL;
```

---

## Questions Before Proceeding

1. Should ritual steps include audio pronunciation guides?
2. Include diagrams/images for ritual positions? (SVG in DB?)
3. Hebrew names: Use transliteration or actual Hebrew characters?
4. Timer mode: Telegram or HeckSec only?

---

**Ready for approval to proceed with Phase 1 (Schema Migration)?**

