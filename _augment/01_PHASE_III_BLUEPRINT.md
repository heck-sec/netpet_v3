# NetPet Phase II.I Roadmap
> Everything before the game. Enterprise-grade foundation.

## Current State Assessment

### ✅ DONE
- Profile-centric DB schema (profile_devices, profile_networks, profile_locations)
- 20+ modular command files extracted
- Device registry with classifications
- Trust system (5 levels)
- Stance system (security postures)
- BLE/WiFi/RF scanning basics
- Swarm mode command (`/swarm`)
- n8n AI webhook integration
- **Bug Bounty Research System**
  - `/research` command with target/recon/cve/finding tracking
  - Enhanced `/osint` with subdomain/tech/headers/ports
  - Database: research_targets, recon_assets, research_findings, cve_tracking
  - Integration with subfinder, httpx, nuclei, naabu
- **BLE Fingerprinting** (NEW)
  - `core/ble_fingerprinter.py` - persistent identity across MAC randomization
  - Auto-fingerprints on `/ble scan`
  - `/ble fingerprints` shows tracked devices
  - Tracks multiple MACs per fingerprint
  - 21 fingerprints tracked (15 Apple, 4 Samsung, 1 Microsoft)

### ❌ REMAINING GAPS

- Signal Linking (auto-correlate WiFi+BLE MACs to same device)
- Device inheritance (claim device → auto-link its signals)
- No anomaly detection alerts
- No burner email system
- No document ingestion for AI (Apple Agreement use case)
- Research system needs: watch monitoring, nuclei integration, report generation

---

## Phase II.I: Core Infrastructure

### A. Device Identity System

- [x] **BLE Fingerprinting** - Track devices across MAC rotation ✅
- [x] **Apple Continuity Decoding** - Identify iPhone/AirPods/Watch/MacBook from BLE data ✅
- [x] **Fingerprint→Device Linking** - Auto-link fingerprints when classifying ✅
- [ ] **Signal Linking** - WiFi MAC + BLE MAC + hostname = same device
- [x] **Device Groups** - Nesting dolls (device_groups, device_signals tables) ✅
- [x] **Confidence Decay** - Devices lose confidence when absent ✅

### B. Profile Enhancement

- [x] `/profile devices` - List all devices linked to your profile ✅
- [x] `/profile networks` - List all networks you own/use ✅
- [x] `/profile stats` - OPSEC score, migration progress ✅
- [ ] Device inheritance - Claim device, auto-link its signals

### C. Smart Home Management
- [ ] Pi-hole integration - DNS blocking stats
- [ ] VPN status monitoring
- [ ] Auto-switch: Pi leaves → home Potato takes DNS
- [ ] Location-aware stance changes

### D. Communication Layer
- [ ] Burner email system (ProtonMail API or self-hosted)
- [ ] Document ingestion → n8n RAG
- [ ] AI analysis of legal docs (Apple Agreement)
- [ ] Telegram → n8n → AI → Response pipeline

### E. Swarm Coordination
- [ ] Node heartbeat system
- [ ] Cross-node signal correlation
- [ ] Master/Scout sync protocol
- [ ] Distributed anomaly detection

### F. Bug Bounty Research System ✅ IMPLEMENTED

- [x] `/research target <domain>` - Add research target
- [x] `/research targets` - List all targets
- [x] `/research recon <id>` - Run subdomain/tech recon
- [x] `/research cve <CVE-ID>` - Track CVE
- [x] `/research check <CVE>` - Check targets for CVE
- [x] `/research finding <id> <title>` - Log finding
- [x] `/research findings` - List findings
- [x] `/research assets <id>` - View discovered assets
- [ ] `/research watch <url>` - Monitor URL for changes
- [ ] `/research report <id>` - Generate HackerOne report
- [ ] Nuclei template integration
- [ ] Automated CVE checking on recon

---

## Immediate Next Steps

1. **Deploy Research System**
   - Run migration 017_research_system.sql
   - Install recon tools: subfinder, httpx, nuclei, naabu
   - Test /research commands

2. **BLE Fingerprinting Module**
   - Extract persistent fingerprint from advertisements
   - Store in device_identifiers
   - Match new scans to known fingerprints

3. **Device Grouping Schema**
   - Add `device_hierarchy` or `device_groups` table
   - Parent/child relationship for nested devices

4. **Confidence Engine v2**
   - Time-weighted updates
   - Decay function
   - Anomaly triggers

---

## Architecture Principles

### Nesting Doll Model
```
Profile (You)
└── Device Group (Bruce)
    ├── WiFi Interface (MAC: AA:BB:CC)
    ├── BLE Interface (MAC: DD:EE:FF)  
    └── RF Transmitter (freq: 315MHz)
```

### Signal Flow
```
Raw Signal → Normalize → Correlate → Entity → Pattern → Anomaly
```

### Confidence Rules
- User classification = 1.0 (locked)
- Auto-learned max = 0.95
- Decay: -0.001/day without sighting
- Anomaly: -0.1 per deviation

---

## File Structure Target
```
netpet_v3/
├── core/
│   ├── aether_engine.py      # Signal correlation brain
│   ├── ble_fingerprinter.py  # BLE identity persistence
│   ├── confidence_engine.py  # Time-weighted learning
│   ├── device_linker.py      # Multi-signal correlation
│   └── anomaly_detector.py   # Pattern deviation alerts
├── scripts/
│   └── [20 command modules]
├── db/
│   └── migrations/
│       └── 017_aether_foundation.sql
└── _augment/
    ├── SCHEMA_REFERENCE.md
    ├── AETHER_ENGINE_SPEC.md
    └── PHASE_II_ROADMAP.md   # This file
```

