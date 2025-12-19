## Critical NetPet-Specific Rules (Learned the Hard Way)

### ALWAYS CHECK BEFORE ACTING
- View files before editing (use view tool)
- Check grimoire.db schema before any database code
- Verify which terminal user has open before giving commands
- Check if files exist before creating new ones

### NEVER DO
- Split instructions into multiple code blocks
- Create .md files unless explicitly asked
- Make case-sensitive DB queries (use UPPER/LOWER)
- Deploy with version numbers (telegram_bot_v6.py → telegram_bot.py)
- SSH commands when user already has device terminal open
- Assume file structures - hallucinations break working code
- Say "this will work" without testing

### NETPET DEPLOYMENT
- Local: netpet_v3/scripts/file.py
- Deployed: /opt/netpet/scripts/file.py (NO VERSION!)
- Service: systemctl restart netpet-telegram

### DEVICES
- Potato (100.72.32.3) - root user - Master
- Scout (100.124.57.29) - root user - Primary DNS
- Pi Zero (100.117.227.81) - phenomenaut user - Backup DNS