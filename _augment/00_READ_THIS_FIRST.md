# NetPet v3 - AI Development Rules 🧠

**Read this FIRST before any development session.**

---

## 🔐 Golden Rules

1. **SCHEMA FIRST** - Check `SCHEMA_REFERENCE.md` before ANY database code
2. **NO DOC SPAM** - Implement, don't plan. One roadmap, one changelog.
3. **MODULAR** - Commands in separate files, interface-agnostic
4. **TEST ON POTATO** - Pi Zero syncs FROM Potato, not the other way
5. **SINGLE DASH FLAGS** - Use `-v` not `--verbose` (Apple keyboard converts `--` to emdash)

---

## 🖥️ Device Topology

| Device | Role | Tailscale IP | Local IP | SSH |
|--------|------|--------------|----------|-----|
| **Potato** | Core/Master | 100.72.32.3 | 192.168.1.199 | `root@100.72.32.3` |
| **Pi Zero** | Scout/Mobile | 100.117.227.81 | varies | `phenomenaut@100.117.227.81` |

**SSH Password:** `0pH@n1m`

---

## 📁 Deployment Commands

**ALWAYS use SSHPASS for automated deployments. NEVER edit files directly on device with sed.**

### Deploy to Potato
```bash
# Edit file LOCALLY in netpet_v3/ first, then SCP
sshpass -p '0pH@n1m' scp /Users/gravydesignco/Projects/_SYNC/netpet_v3/<path>/<file> root@100.72.32.3:/opt/netpet/<path>/
sshpass -p '0pH@n1m' ssh root@100.72.32.3 "systemctl restart netpet-<service>"
```

### Deploy to Pi Zero
```bash
sshpass -p '0pH@n1m' scp /Users/gravydesignco/Projects/_SYNC/netpet_v3/<path>/<file> phenomenaut@100.117.227.81:/opt/netpet/<path>/
sshpass -p '0pH@n1m' ssh phenomenaut@100.117.227.81 "sudo systemctl restart netpet-sync"
```

### Running Remote Commands
```bash
sshpass -p '0pH@n1m' ssh -o StrictHostKeyChecking=no root@100.72.32.3 "<command>"
sshpass -p '0pH@n1m' ssh -o StrictHostKeyChecking=no phenomenaut@100.117.227.81 "<command>"
```

### CRITICAL RULES
- **NEVER use sed on device** - always edit locally and SCP
- **Device is source of truth** - but changes made locally first
- **telegram_bot.py** is ALWAYS in `/scripts/`
- **Potato** = root user, **Pi Zero** = phenomenaut user

---

## 🎭 Terminology (Gurdjieff/Alchemical)

| Term | Meaning | Code |
|------|---------|------|
| **Spell** | Command (immediate action) | Function call |
| **Ritual** | Service/daemon (continuous) | systemd service |
| **Ceremony** | Multi-device sync operation | Coordinated event |
| **Grimoire** | Database (book of knowledge) | grimoire.db |
| **Foundation** | Central log all devices write | foundation.jsonl |
| **Kingdom** | Front-end execution layer | Telegram/Web UI |

---

## ⚠️ Common Mistakes to Avoid

- ❌ Creating multiple doc files instead of implementing
- ❌ Using `--flags` (use `-f` single dash)
- ❌ Hardcoding adapter names (auto-detect!)
- ❌ Editing package.json directly (use package manager)
- ❌ Silent failures (ALWAYS return messages)
- ❌ Forgetting to check SCHEMA_REFERENCE.md

---

## 🔄 Session Start Checklist

1. [ ] Read this file
2. [ ] Check SCHEMA_REFERENCE.md for current tables
3. [ ] Check CHANGELOG.md for recent changes
4. [ ] Check ROADMAP.md for current priorities
5. [ ] Verify device connectivity if needed

