# NetPet Development Procedures & Gotchas

## SSH/Deployment

### Connect to Le Potato (Master)
```bash
sshpass -p '0pH@n1m' ssh -o StrictHostKeyChecking=no -o PubkeyAuthentication=no root@100.72.32.3
```

### Connect to Pi Zero (Scout)
```bash
sshpass -p '0pH@n1m' ssh -o StrictHostKeyChecking=no phenomenaut@100.117.227.81
```

### Deploy files to Potato
```bash
sshpass -p '0pH@n1m' scp -o StrictHostKeyChecking=no -o PubkeyAuthentication=no \
  /path/to/local/file.py root@100.72.32.3:/opt/netpet/scripts/
```

### Restart service after deployment
```bash
systemctl restart netpet-telegram
```

---

## Testing Commands

### Test a module directly on Potato
```bash
cd /opt/netpet && python3 -c "
from core.module_name import ClassName
obj = ClassName()
print(obj.method())
"
```

### Check service status
```bash
systemctl status netpet-telegram --no-pager
journalctl -u netpet-telegram -f  # Follow logs
```

---

## Database Access

### Query grimoire.db
```bash
sqlite3 /opt/netpet/db/grimoire.db "SELECT * FROM devices LIMIT 5;"
```

### Run migrations
```bash
sqlite3 /opt/netpet/db/grimoire.db < /path/to/migration.sql
```

---

## CRITICAL GOTCHAS

### 1. Python Import Scoping Issue
**Problem:** `import time` at top of file causes `time.sleep()` to fail with "time has no attribute sleep" when used inside a function that shadows `time` with a local variable.

**Solution:** Import inside function OR use different variable names:
```python
# BAD
import time
def scan(duration):
    time = ...  # shadows module!
    time.sleep(1)  # FAILS

# GOOD
import time as time_module
def scan(duration):
    time = ...  
    time_module.sleep(1)  # Works
```

### 2. Schema Column Locations
- `hostname` → `device_details` table (NOT `devices`)
- `custom_name` → `device_details` table
- `purpose` → `device_details` table (NOT `device_classifications`)
- `device_type` → `device_classifications` table

### 3. DNS Configuration
- Pi-hole on Pi Zero: 192.168.1.83
- Fallback DNS: 1.1.1.1, 8.8.8.8
- `/etc/resolv.conf` may have immutable flag: `chattr -i` to unlock

### 4. File Sync
Remote (Potato) may have newer code than local. Always sync BEFORE starting:
```bash
sshpass -p '0pH@n1m' scp root@100.72.32.3:/opt/netpet/scripts/telegram_bot.py /local/path/
```

### 5. Service Dependencies
- Stance scanner and BLE scanner conflict (both use Bluetooth)
- Stop stance_scanner before BLE operations

---

## Adding New Commands

1. Create `scripts/mycommand_command.py` with `handle_mycommand(send_msg, args)` function
2. Add to telegram_bot.py dispatch:
```python
elif command == '/mycommand':
    from scripts.mycommand_command import handle_mycommand
    handle_mycommand(send_telegram_message, ' '.join(args))
```
3. Deploy both files, restart service

---

## Database Migrations

1. Create SQL file with changes
2. Test locally first
3. Run on Potato:
```bash
sqlite3 /opt/netpet/db/grimoire.db < migration.sql
```
4. Update `_augment/SCHEMA_REFERENCE.md`

