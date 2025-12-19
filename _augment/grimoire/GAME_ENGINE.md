# NetPet Game Engine 🎮

## Current Implementation (netpet_v2)

The game engine exists at `netpet_v2/core/game_engine.py` (501 lines).

### What's Built
- ✅ XP system with exponential curve (11 levels)
- ✅ 4 point types: OPSEC, Discovery, Liberation, Pentest
- ✅ 2 rank systems: OPSEC + Hacker
- ✅ Daily streak tracking (7-day, 30-day bonuses)
- ✅ Spell recording (commands → element XP)
- ✅ Ritual status tracking (daemon health)
- ✅ Ceremony framework (multi-device, stub only)

### What's Missing
- ❌ Daily/weekly quests
- ❌ Achievement unlock logic
- ❌ Leaderboards
- ❌ Territory system
- ❌ Mini-games
- ❌ Plugin/FAP system
- ❌ Multiplayer
- ❌ Story campaign (Tree of Life)

---

## XP & Leveling

### Level Curve
```python
LEVEL_XP = [0, 100, 250, 500, 1000, 2000, 3500, 5500, 8000, 11000, 15000]
```

### XP Sources
| Action | XP | Element |
|--------|----| --------|
| Device discovered | 5 | Air |
| Device classified | 10 | Air |
| Account created | 10 | Earth |
| Account secured (MFA) | 25 | Fire |
| Account migrated | 50 | Earth |
| Vulnerability found | 20 | Water |
| Vulnerability fixed | 35 | Fire |
| Breach prevented | 100 | Fire |
| Daily login | 5 | - |
| 7-day streak | 50 | - |
| 30-day streak | 200 | - |

---

## Daily Challenge System (To Build)

### Quest Categories
1. **Discovery** - "Scan your network and find 3 new devices"
2. **Defense** - "Check for unauthorized ports on your router"
3. **Offense** - "Complete a vulnerability scan on a target"
4. **Knowledge** - "Add 5 journal entries today"
5. **Social** - "Sync with a friend device"

### Quest Generation
- Template-based with variable slots
- Difficulty scales with player level
- AI can generate custom quests via n8n
- Some quests chain (complete X unlocks Y)

### Quest Rewards
- XP (scaled by difficulty)
- Points (type matches category)
- Rare: Achievement progress
- Very Rare: Item unlock

---

## Achievement System (To Build)

### Categories
- 🔍 **Discovery** - Finding devices, networks, signals
- ⚔️ **Pentest** - Vulnerability scanning, exploits
- 🛡️ **Defense** - Securing accounts, blocking threats
- 👥 **Social** - Friend devices, multiplayer
- 🌟 **Legendary** - Rare/secret achievements

### Rarity Tiers
| Tier | Color | XP Bonus |
|------|-------|----------|
| Common | ⚪ | 10 |
| Uncommon | 🟢 | 25 |
| Rare | 🔵 | 50 |
| Epic | 🟣 | 100 |
| Legendary | 🟡 | 250 |

### Example Achievements
- **First Blood** - Discover your first device
- **Cartographer** - Discover 100 devices
- **Paranoid** - Enable MFA on 10 accounts
- **Liberator** - Migrate 5 accounts off Google
- **Ghost** - Complete 10 scans undetected
- **Completionist** - Collect all 10 Tree of Life items

---

## Mini-Games (To Build)

### Signal Catch
- RF monitor detects spike
- Quick reaction game
- Capture the signal before it fades
- Reward: XP + signal data

### Hash Cracker
- Given a hash, crack it fastest
- Leaderboard times
- Uses real cracking techniques
- Reward: XP + pentest points

### Packet Puzzle
- Analyze a pcap
- Find hidden data/patterns
- Multiple difficulty levels
- Reward: XP + discovery points

### Stealth Mode
- Navigate network undetected
- IDS/IPS simulation
- Get caught = fail
- Reward: XP + OPSEC points

---

## Plugin/FAP System (To Build)

### Plugin Structure
```
plugins/
├── my_plugin/
│   ├── manifest.json    # Metadata, permissions
│   ├── main.py          # Entry point
│   ├── assets/          # Icons, sounds
│   └── README.md
```

### Manifest Schema
```json
{
  "name": "Signal Hunter",
  "version": "1.0.0",
  "author": "community",
  "permissions": ["rf_scan", "database_read"],
  "entry": "main.py",
  "icon": "assets/icon.png"
}
```

### Permission System
- `rf_scan` - Access RF hardware
- `wifi_scan` - Access WiFi
- `database_read` - Read grimoire
- `database_write` - Write grimoire
- `network` - Internet access
- `files` - Local file access

---

## Database Tables

### Existing
- `game_profiles` - Level, XP, points, streaks, ranks
- `game_achievements` - Achievement definitions

### To Add
- `daily_quests` - Quest templates and instances
- `quest_completions` - Player quest history
- `territories` - Location ownership
- `minigame_scores` - High scores
- `plugin_registry` - Installed plugins

