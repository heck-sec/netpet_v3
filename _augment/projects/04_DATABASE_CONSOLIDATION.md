# NetPet Database Consolidation Project

**Created:** 2025-12-05
**Problem:** Classification data lives in multiple places, code doesn't respect database
**Goal:** Single source of truth for all device data

---

## The Problem

### 1. Fragmented Classification Storage
```
WHERE IS DEVICE CLASSIFICATION?

OLD (devices table - LEGACY):
  device_type, confidence, classification, ownership, purpose
  ↑ These columns were migrated but code may still read/write them

NEW (device_classifications table - CORRECT):
  device_type, confidence, ownership, is_locked, classified_by
  ↑ This is the source of truth, has is_locked flag

RUNTIME (classifier output):
  Returns candidates on every call, ignores database state
```

### 2. Code Doesn't Respect is_locked
- User classifies device → `is_locked=1` → **should be final**
- But code kept showing "Classification Candidates" anyway
- Fixed 2025-12-05: `/investigate` now checks `is_locked`

### 3. Multiple Write Paths
- `investigation_suite.py` writes classifications
- `device_classifier.py` can write
- `/classify` command writes
- Stance scanner may write
- No single gatekeeper = inconsistency

---

## Database Schema Analysis

### Core Tables (GOOD - keep as-is)

| Table | Purpose | Notes |
|-------|---------|-------|
| `devices` | Core identity | MAC, IP, UID, timestamps only |
| `device_classifications` | Type/ownership | **SOURCE OF TRUTH for classification** |
| `device_details` | Extended info | hostname, model, notes, location |
| `device_trust` | Security layer | trust_level, pentest_allowed |
| `device_game_stats` | Gamification | hp, points, achievements |
| `device_anchors` | Cross-MAC identity | For MAC randomization |
| `device_fingerprints` | Passive signals | DHCP, TCP, TLS, BLE |

### Views (GOOD)

| View | Purpose |
|------|---------|
| `v_devices_full` | Joins all device tables - USE THIS |
| `v_current_devices` | Online devices |
| `v_unknown_devices` | Unclassified devices |

### Cruft to Clean

| Table | Action |
|-------|--------|
| `devices_backup_20251128` | Archive or drop |
| `devices_backup` | Archive or drop |
| Any `*_old` tables | Archive or drop |

---

## The Solution: Centralized Classification Writer

### New File: `/opt/netpet/core/classification_writer.py`

Single function ALL code must use to write classifications:

```python
def write_classification(
    mac: str,
    device_type: str,
    confidence: float,
    classified_by: str = 'auto',  # 'auto', 'user_classify', 'investigation_suite'
    ownership: str = None,
    force: bool = False  # Only True for user actions
) -> bool:
    """
    Single source of truth for writing classifications.
    
    Rules:
    1. If is_locked=1 and force=False → SKIP (user classified, don't overwrite)
    2. If confidence < existing confidence → SKIP
    3. If classified_by='user_classify' → set is_locked=1
    4. Always log the write attempt
    
    Returns True if written, False if skipped.
    """
```

### Migration Plan

**Phase 1: Create Writer (Do First)**
- Create `classification_writer.py`
- Add logging for all writes
- Enforce is_locked respect

**Phase 2: Update All Callers**
- `investigation_suite.py` → use writer
- `device_classifier.py` → use writer  
- `/classify` command → use writer with `force=True`
- stance scanner → use writer
- Any other write paths

**Phase 3: Audit & Clean**
- Find all `device_classifications` writes in codebase
- Verify all go through writer
- Remove backup tables (archive first)

---

## Nesting Doll Architecture

```
USER (profile)
├── PERSONAL_DEVICES (is_locked, relationship='personal')
│   ├── Laptop
│   ├── Phone
│   └── CONTAINERS (virtual devices grouped inside host)
│       ├── Docker containers
│       └── VMs
├── NETPET_FLEET (relationship='netpet')
│   ├── potato (master)
│   ├── zero (mobile)
│   └── (future devices)
├── FRIENDS (relationship='friend')
│   ├── flipper 🐬
│   ├── bruce 🦈
│   └── hackrf
├── ACCOUNTS (accounts table)
├── NETWORKS (profile_networks)
└── LOCATIONS (profile_locations)
```

### Implementation Notes

- `profile_devices` junction table exists
- Need to enforce grouping in display logic
- Docker containers → detect via MAC prefix 02:42:*
- VMs → detect via known hypervisor OUIs

---

## Container Grouping (Priority Feature)

**Goal:** NetPet devices know ALL signals they emit. Containers display nested under their host.

### Display Vision

```
🤖 [46FF] Potato 🟢
├── 🐳 .0 [9E0C] n8n          172.18.0.3
├── 🐳 .1 [A25E] netpet-api   172.19.0.3
└── 🐳 .2 [A0D6] postgres     172.17.0.2

Investigation: /investigate 46FF.1 → drills into container .1
```

### Database Schema

```sql
-- Option A: Add parent_device_id to devices table
ALTER TABLE devices ADD COLUMN parent_device_id INTEGER REFERENCES devices(id);

-- Option B: Junction table (more flexible)
CREATE TABLE device_hierarchy (
    parent_id INTEGER NOT NULL REFERENCES devices(id),
    child_id INTEGER NOT NULL REFERENCES devices(id),
    relationship TEXT DEFAULT 'contains',  -- 'contains', 'emits', 'runs'
    child_index INTEGER,  -- .0, .1, .2 etc
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (parent_id, child_id)
);
```

### Self-Registry Mechanism

Each NetPet device runs on startup:

```python
# /opt/netpet/core/self_registry.py
def register_self():
    """NetPet device registers ALL its own emissions"""

    my_device_id = get_my_device_id()  # Potato's device_id

    # 1. Register all Docker containers
    containers = subprocess.check_output(['docker', 'ps', '-q']).decode().split()
    for idx, container_id in enumerate(containers):
        mac = get_container_mac(container_id)
        ip = get_container_ip(container_id)
        name = get_container_name(container_id)

        # Ensure container exists in devices table
        child_id = ensure_device(mac, ip, name, device_type='container')

        # Link to parent with index
        link_child(my_device_id, child_id, index=idx)

    # 2. Register virtual interfaces (veth, br-xxx)
    for iface in get_virtual_interfaces():
        child_id = ensure_device(iface.mac, iface.ip, iface.name, device_type='virtual')
        link_child(my_device_id, child_id, relationship='emits')
```

### /devices Display Logic

```python
def format_devices(devices):
    # Group children under parents
    parents = [d for d in devices if not d.get('parent_device_id')]
    children_by_parent = group_by(devices, 'parent_device_id')

    output = []
    for parent in parents:
        output.append(format_device(parent))
        for idx, child in enumerate(children_by_parent.get(parent['id'], [])):
            output.append(f"├── 🐳 .{idx} [{child['uid']}] {child['name']}")

    return output
```

### Actionable Steps

1. **Add schema** - `device_hierarchy` table (Option B, more flexible)
2. **Create self_registry.py** - runs on Potato/Zero startup
3. **Update /devices** - group display logic
4. **Update /investigate** - support `46FF.1` syntax for drilling down

---

## Recommendation for Agent Involvement

### SAFE for Agent to Do:
1. ✅ Create `classification_writer.py` - new file, no risk
2. ✅ Update callers to use writer - straightforward refactor
3. ✅ Fix display logic (like we did for investigate)
4. ✅ Add logging/auditing

### RISKY - Human Should Review:
1. ⚠️ Schema migrations - backup first, test thoroughly
2. ⚠️ Dropping tables - archive to file first
3. ⚠️ Changing primary keys or foreign keys

### HUMAN ONLY:
1. ❌ Major schema redesign without review
2. ❌ Deleting data permanently
3. ❌ Changing device_anchors schema (affects identity)

---

## Current Status

| Task | Status |
|------|--------|
| `/investigate` respects is_locked | ✅ Fixed 2025-12-05 |
| Shows 🔒 for user-locked devices | ✅ Fixed 2025-12-05 |
| `classification_writer.py` exists | ✅ Already existed (well-written!) |
| `classify_device()` uses writer | ✅ Updated 2025-12-05 |
| `/classify` command uses writer | ✅ Updated 2025-12-05 |
| Update investigation_suite to use writer | 🔜 |
| Audit all classification write paths | 🔜 (21 direct INSERTs found) |
| Archive backup tables | 🔜 |
| Nesting doll display logic | 🔜 |

## Write Path Audit (2025-12-05)

Files that still do direct `INSERT INTO device_classifications`:

**Scripts (should use writer):**
- `/scripts/lepotato_scanner.sh` - line 181
- `/scripts/netpet_notifier.py` - line 309
- `/scripts/telegram_bot.py` - line 1993 (bulk refresh, OK for now)
- `/scripts/telegram_bot_potato.py` - 3 places (backup file?)
- `/scripts/netpet_api.py` - line 665

**Core (should use writer):**
- `/core/device_classifier.py` - 2 places
- `/core/intelligence_engine.py` - 3 places
- `/core/investigation_suite.py` - 2 places
- `/core/device_linker.py` - 2 places

**Already using writer ✅:**
- `/scripts/arp_scanner.py`
- `/scripts/passive_monitor.py`

