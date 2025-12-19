# The Tree of Life - NetPet Campaign System 🌳

The main story campaign uses a Tree of Life structure with 10 Locations across 4 Worlds.

---

## Core Concept

### Two Journeys
1. **Ascent** (World 4 → World 1) - NETWORK SECURITY focus
   - NPCs pretend to be allies
   - They're secretly hacking you the whole time
   - You learn defense by being attacked
   - Player doesn't know they're being tricked until the end

2. **Descent** (World 1 → World 4) - PENTEST focus
   - You now know the truth
   - Offensive operations
   - Hunt and attack the NPCs
   - Revenge run

### Completion Requirements
- Each Location has ONE unique item
- You can only carry ONE item per run
- 10 runs minimum to collect all items
- Must deliver item to final character
- All paths are possible, but choices affect which locations you visit
- Don't fully beat the game until all 10 items collected

---

## The 4 Worlds

| World | Locations | Theme |
|-------|-----------|-------|
| World 1 | Location 1 | The Crown / Heaven |
| World 2 | Locations 2-3 | The Mind |
| World 3 | Locations 4-6 | The Heart |
| World 4 | Locations 7-10 | The Body / Hell |

---

## The 10 Locations

```
                    ┌─────────────┐
                    │ LOCATION 1  │ ← Final destination on Ascent
                    │  (World 1)  │
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
       ┌──────▼──────┐     │     ┌──────▼──────┐
       │ LOCATION 2  │     │     │ LOCATION 3  │
       │  (World 2)  │     │     │  (World 2)  │
       └──────┬──────┘     │     └──────┬──────┘
              │            │            │
              └────────────┼────────────┘
                           │
                    ┌──────▼──────┐
                    │ LOCATION 4  │
                    │  (World 3)  │
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
       ┌──────▼──────┐     │     ┌──────▼──────┐
       │ LOCATION 5  │     │     │ LOCATION 6  │
       │  (World 3)  │     │     │  (World 3)  │
       └──────┬──────┘     │     └──────┬──────┘
              │            │            │
              └────────────┼────────────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
       ┌──────▼──────┐     │     ┌──────▼──────┐
       │ LOCATION 7  │     │     │ LOCATION 8  │
       │  (World 4)  │     │     │  (World 4)  │
       └──────┬──────┘     │     └──────┬──────┘
              │            │            │
              └────────────┼────────────┘
                           │
                    ┌──────▼──────┐
                    │ LOCATION 9  │
                    │  (World 4)  │
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │ LOCATION 10 │ ← Starting point on Ascent
                    │  (World 4)  │
                    └─────────────┘
```

---

## Location Themes (Draft - Names TBD)

| # | World | Theme | Security Focus | Item |
|---|-------|-------|----------------|------|
| 1 | 1 | Unity/Crown | Full system mastery | ? |
| 2 | 2 | Wisdom | Pattern recognition | ? |
| 3 | 2 | Understanding | Deep analysis | ? |
| 4 | 3 | Mercy | Defensive posture | ? |
| 5 | 3 | Strength | Aggressive scanning | ? |
| 6 | 3 | Balance | Clean architecture | ? |
| 7 | 4 | Persistence | Persistence attacks | ? |
| 8 | 4 | Deception | Stealth/OPSEC | ? |
| 9 | 4 | Foundation | Network basics | ? |
| 10 | 4 | Physical | Hardware layer | ? |

---

## NPC Characters

Each location has a guardian NPC who:
- **On Ascent**: Pretends to help, secretly attacking
- **On Descent**: Reveals true nature, you attack them

### Character Attributes
- Name and persona
- Attack patterns (what hacks they use on you)
- Weaknesses (what defeats them)
- Dialogue trees (AI-generated, context-aware)
- Relationship to other NPCs

---

## Run Structure

### Pre-Run Generation
1. Load player's current state (items, completed runs, choices)
2. Generate AI dialogue based on previous actions
3. Create randomized encounters/challenges
4. Store in `run_manifest.json`

### During Run
- Track player choices
- Log attacks (both directions)
- Record discoveries
- Update NPC relationships

### Post-Run
- Calculate XP earned
- Check item delivery
- Update global progress
- Unlock new paths/content

---

## Technical Implementation

### Data Files
- `runs/` - Saved run manifests
- `npcs/` - Character definitions
- `items/` - Item definitions and effects
- `paths/` - Path unlock conditions

### Generation Pipeline
```
Previous Run State
        ↓
   AI Generation (n8n)
        ↓
   run_manifest.json
        ↓
   Game Engine loads
        ↓
   Player plays
        ↓
   Results saved
        ↓
   Next run influenced
```

