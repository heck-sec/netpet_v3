# NetPet Architecture - READ THIS FIRST

## Critical File Locations

### Potato (Le Potato - 100.72.32.3)
```
/opt/netpet/
├── scripts/
│   ├── telegram_bot.py          # THE ONLY TELEGRAM BOT FILE
│   ├── telegram_polling_daemon.py  # Imports from telegram_bot.py
│   ├── *_command.py             # Modular command handlers
│   └── __pycache__/             # DELETE THIS AFTER EDITS
├── core/                        # Core modules (profile_manager, etc)
├── db/
│   └── grimoire.db              # Main SQLite database
└── data/                        # OUI, signatures, etc
```

## ⚠️ CRITICAL RULES

1. **NEVER create /opt/netpet/telegram_bot.py** - IT WAS DELETED FOR A REASON
2. **ONLY edit /opt/netpet/scripts/telegram_bot.py**
3. **After ANY edit:** `rm -rf /opt/netpet/scripts/__pycache__ && systemctl restart netpet-telegram`
4. **SSH:** `sshpass -p '0pH@n1m' ssh -o StrictHostKeyChecking=no root@100.72.32.3`

## Command File Pattern

All modular commands use this signature:
```python
def handle_X_command(args: List[str], send_msg: Callable, get_db: Callable):
```

- `send_msg` = function to send telegram messages (NOT send_telegram_message)
- `get_db` = function to get DB connection (NOT get_db_connection)

## Adding New Commands

1. Create `netpet_v3/scripts/X_command.py` locally
2. Add delegation stub to `telegram_bot.py`:
```python
def handle_X_command(args: List[str]):
    """Delegate to scripts/X_command.py"""
    try:
        from scripts.X_command import handle_X_command as _handle
        _handle(args, send_telegram_message, get_db_connection)
    except Exception as e:
        logger.error(f"X command error: {e}")
        send_telegram_message(f"❌ X error: {str(e)[:100]}")
```
3. Add routing in `process_command()`:
```python
elif command == '/X':
    handle_X_command(args)
```
4. Deploy: `scp` files to Potato
5. Clear cache & restart service

## Local Source of Truth
```
netpet_v3/scripts/           # All code lives here
netpet_v3/_augment/          # AI context docs
netpet_v3/scripts/_archive/  # Old/reference files (telegram_bot_potato.py)
```

## Database Schema
See: `netpet_v3/_augment/SCHEMA_REFERENCE.md`

