# NetPet Grimoire Conventions 🔮

The language and terminology of NetPet blends occult/alchemical traditions with hacker culture.

---

## Core Terminology

### Actions & Commands

| Term | Meaning | Example |
|------|---------|---------|
| **Spell** | Single command (instant action) | `/scan`, `/investigate`, `/classify` |
| **Ritual** | Background daemon/service | `stance_scanner`, `dhcp_monitor` |
| **Ceremony** | Multi-device coordinated operation | Fleet scan, synchronized pcap |
| **Incantation** | Command string with arguments | `/investigate A920 -v -p` |

### Data & Storage

| Term | Meaning | Example |
|------|---------|---------|
| **Grimoire** | The database (grimoire.db) | Book of all knowledge |
| **Vault** | Encrypted secrets (vault.db) | Passwords, API keys |
| **Sigil** | Device UID (4-char identifier) | `A920`, `80F4` |
| **Glyph** | Saved pattern/signature | Device fingerprint rule |

### Devices & Entities

| Term | Meaning | Example |
|------|---------|---------|
| **Familiar** | Your personal devices | Phone, laptop |
| **Friend** | Allied hardware (can pentest) | Flipper, Bruce, HackRF |
| **Spirit** | Background process | Daemon, service |
| **Oracle** | AI/n8n integration | Investigation analysis |

---

## The Four Elements

Each element governs a domain of operations:

| Element | Domain | XP Type | Commands |
|---------|--------|---------|----------|
| **🌬️ Air** | Reconnaissance | Discovery | `/scan`, `/devices`, `/investigate` |
| **🔥 Fire** | Protection | OPSEC | `/alert`, `/classify`, `/trust` |
| **💧 Water** | Divination | Pentest | `/analyze`, `/ai`, `/horoscope` |
| **🌍 Earth** | Transmutation | Liberation | `/account`, `/migrate`, `/secure` |

---

## Alchemical Stages (Progression)

| Stage | Latin | Level Range | Meaning |
|-------|-------|-------------|---------|
| **Nigredo** | Blackening | 1-10 | Breaking down, learning basics |
| **Albedo** | Whitening | 11-25 | Purification, understanding |
| **Citrinitas** | Yellowing | 26-50 | Illumination, mastery emerging |
| **Rubedo** | Reddening | 51+ | Completion, true mastery |

---

## Rank Systems

### OPSEC Rank (Defensive)
🌱 Novice → 📚 Apprentice → 🔧 Adept → ⚡ Expert → 👑 Master

### Hacker Rank (Offensive)  
👶 Script Kiddie → 💻 Hacker → 🔓 Cracker → 🧙 Wizard → 🌟 Legend

---

## Message Formatting

### Signal Strength
- 🟢 Excellent: -30 to -50 dBm
- 🟡 Good: -51 to -70 dBm  
- 🟠 Fair: -71 to -80 dBm
- 🔴 Weak: -81 to -90 dBm
- ⚫ Very Weak: < -90 dBm

### Device Status
- 🟢 Online/Active
- 🟡 Away/Idle
- 🔴 Offline
- ⚪ Unknown

### Trust Levels
- 💚 Personal (your devices)
- 💙 Friend (allied hardware)
- 💛 Allowed (trusted third-party)
- ❤️ Enemy (target)
- ⚪ Unknown (default)

---

## Command Design Principles

1. **Mobile-first** - Easy to type on phone
2. **Case-insensitive** - `/SCAN` = `/scan`
3. **Flexible flags** - Order doesn't matter
4. **4-char UIDs** - `A920` not `AA:BB:CC:DD:EE:FF`
5. **Single-dash flags** - `-v` not `--verbose` (Apple converts `--` to emdash)
6. **No bullet points** - Use emoji + name + [UID] format

---

## File/Folder Naming

| Type | Convention | Example |
|------|------------|---------|
| Python modules | `snake_case` | `game_engine.py` |
| Classes | `PascalCase` | `GameEngine` |
| Constants | `SCREAMING_SNAKE` | `MAX_LEVEL` |
| JSON data | `snake_case` | `device_signatures.json` |
| Docs | `SCREAMING_SNAKE.md` | `CONVENTIONS.md` |

