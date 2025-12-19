# NetPet Ideas & Roadmap

Quick reference for future features and improvements. **Headers are your index.**

---

## 🔴 CRITICAL / IN PROGRESS

### Phase III: n8n RAG Integration
- `/analyze <investigation_id>` sends to n8n for AI analysis
- Multi-modal input: images, voice, video
- XIAO camera system for auto-capture
- Behavioral pattern analysis over time

### Pi Zero Autonomous Mode
- Turn on and just works, no code needed
- Follows stance configuration from Potato (when home)
- Independent stance when mobile
- Syncs data back to Potato when reconnected

---

## 🟡 HIGH PRIORITY

### Smart Failover System
- When Pi is down, Potato takes over monitoring
- Potato conserves RAM by reducing scan frequency
- Auto-detect which node is primary
- Pi-hole failover between devices

### PCAP / Capture Fixes
- WiFi pcaps are mostly empty (24 bytes) - fix tcpdump
- EAPOL/PMKID capture table needed
- Handshake storage for WPA cracking
- Link captures to investigations

### Device Fingerprinting Improvements
- Multi-signal device linking (randomized MACs)
- Temporal pattern storage
- Confidence decay system
- Device state machine (unknown→identified→verified→trusted)

---

## 🟢 MEDIUM PRIORITY

### Investigation Enhancements
- Device relationships in output
- Behavioral summary (hourly patterns, weekday vs weekend)
- Traffic volume analysis from pcaps
- Communication partners from packet analysis

### Profile System
- Profiles as central entity
- Link devices/accounts/networks/locations
- Security levels: PERSONAL, FRIENDS, ALLOWLIST, ENEMIES
- Password-protected profiles

### Account Migration Tool
- Inventory accounts tied to Google/Apple
- Track MFA/TOTP status
- Subscription tracking
- Migration progress dashboard

---

## 🔵 NICE TO HAVE

### Pineapple Mode (USB WiFi extender)
- Rogue AP detection
- Evil twin attacks
- Deauth monitoring
- WPA handshake capture

### Flipper/Bruce Integration
- Feature parity with devices
- Coordinated attacks
- Signal relay

### Game/XP System
- Points for classifications
- Points for fixing vulnerabilities
- Daily challenges
- Alignment tracking

---

## 📁 ARCHITECTURE NOTES

### Module Organization
Keep separate files for each concern:
- `/core/gps_module.py` - GPS handling ✅
- `/core/classification_writer.py` - DB writes ✅
- `/core/device_classifier.py` - Classification logic
- Commands should be in `/commands/` folder (future)

### The Golden Rule
**NEVER write 'unknown' to device_classifications**
- Unknown = "I don't know"
- Never overwrite knowledge with ignorance
- Only humans set `is_locked = 1`

### Database Access
- Always check `_augment/SCHEMA_REFERENCE.md` first
- Use `classification_writer.py` for all classification writes
- Potato is master, Pi syncs from it

---

## 🗓️ SESSION LOG

### 2025-11-30
- Fixed classification reset bug (unknown overwriting real data)
- Created GPS module (`/core/gps_module.py`)
- Added location context to investigations
- Updated locations table with GPS coords
- Audited all classification writers on both devices

