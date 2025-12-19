# Grimoire Index 📚

This folder contains the lore, game design, and world-building for NetPet.

---

## Documents

| File | Purpose |
|------|---------|
| [CONVENTIONS.md](CONVENTIONS.md) | Terminology, symbols, formatting rules |
| [GAME_ENGINE.md](GAME_ENGINE.md) | XP, levels, quests, achievements, mini-games |
| [TREE_OF_LIFE.md](TREE_OF_LIFE.md) | Main campaign, 10 locations, NPCs, items |

---

## Quick Reference

### The Four Elements
- 🌬️ **Air** = Reconnaissance (discovery)
- 🔥 **Fire** = Protection (OPSEC)
- 💧 **Water** = Divination (pentest)
- 🌍 **Earth** = Transmutation (liberation)

### Progression
- **Nigredo** (1-10) → **Albedo** (11-25) → **Citrinitas** (26-50) → **Rubedo** (51+)

### Command Types
- **Spell** = Single command
- **Ritual** = Background daemon
- **Ceremony** = Multi-device operation

---

## Current Status

### Built (in netpet_v2)
- ✅ game_engine.py (XP, levels, ranks, streaks)
- ✅ game_engine.json (spell/ritual/ceremony definitions)
- ✅ Database schema (game_profiles, game_achievements)

### To Build
- ❌ Daily quest system
- ❌ Achievement unlock logic
- ❌ Tree of Life campaign
- ❌ Mini-games
- ❌ Plugin/FAP system
- ❌ Multiplayer/leaderboards

---

## Related Files

### In netpet_v2
- `core/game_engine.py` - Main engine
- `data/game_engine.json` - Definitions
- `db/migrations/012_profile_system.sql` - Schema

### In _augment/core
- `ALCHEMY.md` - Original alchemical concepts
- `COMMAND_DESIGN_RULES.md` - UX rules

### In netpet_v3/_augment/phase_3
- `SPELLS.md` - Command reference
- `VERSION_0_STRUCTURE.md` - Future folder structure

