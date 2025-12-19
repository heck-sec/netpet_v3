# NetPet Spells Reference 🔮

**Spells** are simple commands for complex things. All commands organized by the 5 Portals.

---

## 🎮 GAME Portal (Gamification)

### `/stats`
View your player stats, XP, level, and alignment scores.

### `/cores`
View collected cores (achievements/items).

### `/report [date]`
Generate daily summary report with XP, actions, and achievements.

---

## 🔍 PEN TESTING Portal (Active Recon)

### `/investigate <uid|mac> [flags]`
Deep investigation of a device with optional flags:
- `-v` - Vulnerability scan
- `-p` - Port scan
- `-d` - Deauth attack
- `-w` - WiFi packet capture
- `-b` - BLE packet capture
- `-a` - Save all data

**Example:** `/investigate e10d -v -p`

### `/wifi scan`
Scan for WiFi networks and devices.

### `/wifi pcap <mac> [duration]`
Capture WiFi packets from a specific device.

### `/ble scan`
Scan for Bluetooth Low Energy devices.

### `/ble pcap <mac> [duration]`
Capture BLE packets from a specific device.

### `/tag <mac> <tags>`
Add tags to a device for organization.

### `/note <mac> <text>`
Add notes to a device.

### `/risk <mac> <level>`
Set risk level for a device (low/medium/high/critical).

---

## 🛡️ NETWORK SECURITY Portal (Defense)

### `/devices [filter]`
List all devices on your network.
- `/devices` - Show all personal/infrastructure devices
- `/devices unknown` - Show only unclassified devices
- `/devices all` - Show everything

### `/info <uid|mac>`
Quick device information lookup.

### `/classify <uid> <type> [location]`
Classify a device quickly.

**Types:** personal, mesh, gaming, pentest, netpet, infrastructure, router, unknown, blocked

**Example:** `/classify e10d personal home`

### `/scan [type]`
Network scan (all/wifi/ble).

### `/presence`
Check if you're home based on device presence.

### `/location gps [name]`
Save current GPS coordinates to a location. Defaults to 'home'.
```
/location gps         → Save GPS to 'home'
/location gps work    → Save GPS to 'work'
```

### `/location add <name>`
Create a location baseline (snapshot of current devices).

### `/location compare <name>`
Compare current network to a saved location baseline.

### `/location list`
List all saved locations.

### `/mode [setting]`
View or set alert mode:
- `always` - Alert on all new devices
- `home` - Alert only when home
- `away` - Alert only when away
- `off` - No alerts

---

## 🔐 OPSEC Portal (Privacy & Security)

### `/profile create <username> <password>`
Create a new user profile with password protection.

### `/profile login <username> <password>`
Login to a profile.

### `/profile list`
List all profiles.

### `/profile current`
Show current active profile.

### `/account add -u <user> -p <pass> -w <website> -t <tag>`
Add account to encrypted vault.

### `/account list [tag]`
List accounts (optionally filtered by tag).

### `/account get <id>`
Get account details (password copied to clipboard).

---

## 📚 GRIMOIRE Portal (Knowledge/Tools)

### `/journal <text>`
Add a journal entry (no subcommand needed).

### `/journal add <text>`
Add a journal entry.

### `/journal list [date]`
List journal entries (optionally for specific date).

### `/journal summary`
Get AI summary of recent journal entries.

### `/todo add <task>`
Add a todo item.

### `/todo list`
List all todos.

### `/todo mark <id>`
Mark todo as complete.

### `/todo rm <id>`
Remove a todo.

### `/nodes`
List all NetPet hardware nodes and their status.

### `/capabilities`
Show hardware capabilities of current device.

### `/status`
Show system status and loaded modules.

### `/reload`
Rescan hardware and reload modules.

### `/help [portal]`
Show help (optionally for specific portal).

### `/ai <question>`
Ask the AI assistant a question.

---

## 🔧 System Commands

### `/start`
Start the bot and show welcome message.

### `/ping`
Check if bot is responsive.

---

## 📊 Command Status

### ✅ Working Commands (27 total)
All commands listed above are implemented in `telegram_bot_v6.py`.

### ⚠️ Partially Working
- `/investigate` - Exists but needs flag parsing enhancement
- `/devices unknown` - Filter logic needs implementation
- `/classify` - Exists but needs location parameter support

### 🔮 Phase 2 (Not Yet Implemented)
- `/pcap` commands - Packet capture integration
- `/monitor` - Continuous monitoring mode
- `/achievements` - Achievement system
- `/vault` - Quick vault access
- `/stealth` - Stealth mode toggle

