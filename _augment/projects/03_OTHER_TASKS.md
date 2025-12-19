# 03 - Other Tasks & Projects

> Non-identity tasks that need tracking. These are separate from Device Identity (01/02).

---

## 🔴 CRITICAL / BLOCKING

### Task 6: Daemon USB Fix
**Status:** Not Started
**Blocking:** RF commands, friend pairing, any USB device access

**Problem:** Polling daemon holds USB devices, preventing commands from accessing them.

**Solution needed:**
- Daemon must release USB devices when not actively scanning
- Or: coordination lock mechanism (daemon pauses when command needs device)
- Or: convert to on-demand scanning instead of continuous polling

**Files involved:**
- `stance_scanner.py` (or similar daemon)
- RF tools, BLE scanner

---

### Task 1: RF Stability
**Status:** Not Started
**Blocking:** YARD Stick One, SubGHz operations

**Problem:** RF commands are unstable, poor error handling/logging.

**Solution needed:**
- Rewrite `rf_tools.py` with proper logging
- Handle device connection failures gracefully
- Default to US frequencies (315 MHz not EU 433.92 MHz)
- Integration with friend system (YARD Stick = tool, not friend)

**Hardware:**
- YARD Stick One (rfcat)
- Note: HackRF Portapack won't work with rfcat

---

## 🟡 FOUNDATION LAYER

### Task 3: Profile System Polish
**Status:** Partially Done
**Depends on:** Nothing (foundation)

**Current state:** Profile table exists, basic commands work.

**Needs:**
- Password protection per profile
- Profile-based access control for accounts
- Security levels (self/friend/foe)
- Link to devices, accounts, networks, locations

**Key insight:** Profile is CENTER of everything. Friends, accounts, game stats all link via `profile_id`.

---

### Task 4: Account Inventory
**Status:** In Progress (HeckSec Vault has 277 passwords!)

**Current state:** 
- HeckSec Vault web UI working at localhost:8080
- 277 passwords imported from Google
- `/account` command exists in NetPet but basic

**Needs:**
- Decide: USB-only vault vs NetPet-connected vault
- TOTP integration for unlock/authorize
- Migration status tracking (pending → migrated → secured)
- MFA inventory per account

**Vision:** More secure than normal password managers. USB hardware key + TOTP through NetPet.

---

## 🟢 ENHANCEMENT LAYER

### Task 2: Gamification Foundation
**Status:** Designed, not deployed

**Files:**
- `game_engine.py` exists but not deployed

**Needs:**
- Deploy game engine
- XP awards for actions (scans, classifications, fixes)
- Vulnerability tracking (points for patching!)
- Tree of Life game (generic names, not Hebrew)
- Daily challenges, mini-games

**Vision:** Watch Dogs + Pokémon Go hybrid

---

### Task 5: n8n RAG Prep
**Status:** Not Started

**Current state:**
- n8n running on Le Potato (port 5678)
- Webhooks configured but not verified
- AI commands exist but may not be working

**Needs:**
- Verify n8n webhooks are responding
- `/ai` or `/analyze` command for RAG queries
- Multi-modal input (images/voice/video) - future
- Seeed XIAO camera integration - future

**Endpoints:**
- Test: `http://100.72.32.3:5678/webhook-test/netpet_ai`
- Prod: `http://100.72.32.3:5678/webhook/netpet_ai`

---

## 🔮 FUTURE / IDEAS

### HeckSec ↔ NetPet Integration
- Shared profile system across Vault and NetPet
- NetPet discovers credentials → feeds to Vault
- Vault TOTP authorizes NetPet actions
- Unified "PROJECTS" view across both

### Camera System
- Seeed XIAO camera for visual device identification
- Auto-send video + device info for unauthorized devices
- Multi-modal AI analysis

### Coordinated Operations
- Pi Zero + Le Potato simultaneous scans
- Distributed pcap capture
- Pen-testing scenarios with multiple devices

---

## Priority Order

```
1. 🔴 USB Daemon Fix (unblocks everything)
2. 🔴 RF Stability (enables friend tools)
3. 🟡 Profile Polish (foundation)
4. 🟡 Account/Vault integration decision
5. 🟢 Gamification deploy
6. 🟢 n8n RAG verification
7. 🔮 HeckSec integration
```

---

## Quick Reference

| Task | Status | Blocks | Blocked By |
|------|--------|--------|------------|
| USB Daemon Fix | ❌ | RF, Friends | - |
| RF Stability | ❌ | SubGHz ops | USB Daemon |
| Profile Polish | 🟡 | Accounts, Friends | - |
| Account Inventory | 🟡 | - | Profile (soft) |
| Gamification | ❌ | - | Profile |
| n8n RAG | ❌ | AI analysis | - |

