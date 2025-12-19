# Classification Writer Migration Plan 🔐

**Goal:** Route ALL classification writes through `classification_writer.py`  
**Risk Level:** HIGH  
**Estimated Effort:** 4-6 hours across multiple sessions  

---

## Current State

`classification_writer.py` EXISTS at `/opt/netpet/core/` but NO files import it.

### Rules Enforced by Writer:
1. NEVER write 'unknown' as device_type
2. ONLY human sources can set is_locked=1
3. Locked classifications cannot be overwritten by automation
4. All writes logged to classification_audit_log

### Human Sources (can lock):
- `user` - /classify command
- `user_classify` - interactive classification

### Automated Sources (cannot lock):
- `arp_scanner`, `passive_monitor`, `intelligence_engine`
- `investigation_suite`, `device_linker`, `netpet_notifier`

---

## Files Requiring Migration

### Phase 1: Scripts (Background Services)
| File | Lines | Source | Service |
|------|-------|--------|---------|
| `scripts/arp_scanner.py` | 123, 143, 149 | arp_scanner | cron |
| `scripts/passive_monitor.py` | 83, 106, 112 | passive_monitor | netpet-passive-monitor |
| `scripts/netpet_notifier.py` | 309 | netpet_notifier | - |
| `scripts/netpet_api.py` | 663 | api | netpet-api |

### Phase 2: Core Modules
| File | Lines | Source |
|------|-------|--------|
| `core/device_linker.py` | 412, 418 | device_linker |
| `core/investigation_suite.py` | 626, 1349 | investigation_suite |
| `core/intelligence_engine.py` | 601, 623, 629 | intelligence_engine |
| `core/device_classifier.py` | 1098, 1112 | user/auto |

### Phase 3: Telegram Bot (Most Complex)
| File | Lines | Source |
|------|-------|--------|
| `core/telegram_bot.py` | 654, 1940, 2340, 5855 | user, user_classify |
| `scripts/telegram_bot.py` | 670, 2006, 2409, 7107 | user, various |

---

## Migration Steps

### Step 0: Safe Import (Do First)
Add to ALL files without changing behavior:
```python
# At top of file
try:
    from classification_writer import write_classification, is_classification_locked
    CLASSIFICATION_WRITER_AVAILABLE = True
except ImportError:
    CLASSIFICATION_WRITER_AVAILABLE = False
```

### Step 1: Migrate arp_scanner.py
- Simplest file, automated only
- Replace 3 INSERT statements
- Test: Run scan, verify classifications written

### Step 2: Migrate passive_monitor.py  
- Background service
- Replace 3 INSERT statements
- Test: Restart service, monitor logs

### Step 3: Migrate device_linker.py
- Replace 2 INSERT statements
- Test: /link command

### Step 4: Migrate investigation_suite.py
- Replace 2 INSERT statements
- Test: /investigate command

### Step 5: Migrate intelligence_engine.py
- Replace 3 INSERT statements
- Test: Device discovery

### Step 6: Migrate device_classifier.py
- Replace set_classification() internals
- Test: /devices refresh

### Step 7: Migrate telegram_bot.py
- Most complex - user commands
- Replace 4 INSERT/UPDATE statements per file
- Test: /classify, /trust, interactive flows

---

## Rollback Plan

Each file keeps original SQL commented:
```python
# LEGACY: Direct SQL (remove after migration verified)
# cursor.execute("INSERT INTO device_classifications...")

# NEW: Via classification_writer
write_classification(device_id, device_type, confidence, source)
```

---

## Testing Checklist

- [ ] arp_scanner writes through writer
- [ ] passive_monitor writes through writer
- [ ] /classify locks classification
- [ ] Automated scans don't overwrite locked
- [ ] 'unknown' never written to database
- [ ] Audit log captures all changes

