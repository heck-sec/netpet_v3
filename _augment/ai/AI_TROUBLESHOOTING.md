# AI Troubleshooting Guide

## 🔍 BLE Scanner Issues

### BLE Devices Not Classified Properly

**Symptom:** `/ble list` shows devices as unclassified (yellow/orange dots) even though we have company_id data.

**Root Cause:** Pipeline gap - three separate steps that aren't connected:
1. BLE scan → saves company_id to ble_sightings ✅
2. DeviceCorrelator → creates device with NULL device_type ⚠️
3. Classification using company_id → NOT AUTOMATIC ❌

**Fix:** Run classification after scans:
```bash
cd /opt/netpet && python3 scripts/ble_scanner.py -t 10 -v --classify
```

Or manually classify from company_id:
```python
# Find devices with company_id but no classification
cur.execute("""
    SELECT d.id, d.uid, bs.company_id
    FROM devices d
    JOIN ble_sightings bs ON UPPER(bs.mac) = UPPER(d.mac)
    LEFT JOIN device_classifications dc ON d.id = dc.device_id
    WHERE bs.company_id IS NOT NULL AND dc.device_type IS NULL
""")
```

### Old BLE Data Missing company_id

**Symptom:** Only recent scans have company_id, older data shows NULL.

**Root Cause:** Old scanner (lepotato_scanner.sh) used hcitool/bluetoothctl which don't capture advertisement data.

**Fix:** Use the new ble_scanner.py which uses bleak library:
```bash
python3 /opt/netpet/scripts/ble_scanner.py -t 30 --classify
```

### Key BLE Company IDs (Reference)
| CID | Brand | Emoji | Device Types |
|-----|-------|-------|--------------|
| 76 | Apple | 🍎 | phone, laptop, tablet, watch, audio |
| 117 | Samsung | 📱 | phone, tablet, tv, watch |
| 87 | Harman/JBL | 🎧 | audio, speaker |
| 89 | LG | 📺 | tv, media |
| 224 | Google | 📺 | tv, speaker, phone |
| 397 | Bose | 🎧 | audio |

### BLE Scan Returns Empty

**Check adapter:**
```bash
bluetoothctl power on
hciconfig  # Should show hci0 UP RUNNING
```

**Kill conflicting processes:**
```bash
pkill -f bleak
systemctl stop netpet-ble-monitor 2>/dev/null
```

**Try manual scan:**
```bash
python3 -c "import asyncio; from bleak import BleakScanner; print(asyncio.run(BleakScanner.discover(timeout=5)))"
```

---

## 🚨 CRITICAL: RAM SAFETY RULES

### Le Potato Has Only 2GB RAM!

**NEVER do these on Potato:**
- ❌ Process PDFs with images (Claude Vision API per page = blocked bot)
- ❌ Load large files into memory (>50MB)
- ❌ Run multiple concurrent AI API calls
- ❌ Use blocking operations in Telegram bot (it's SYNCHRONOUS!)
- ❌ Run image processing, OCR, or ML inference locally

**Safe limits:**
- Max 50MB per file for any processing
- Max 3 concurrent background services doing heavy work
- Text-only PDF processing: ~30 pages max per batch
- Always check RAM before heavy operations: `free -m`

### What Killed Potato #1 (Dec 10, 2024)

1. `/library process 3` ran overnight
2. Bot is SYNCHRONOUS - PDF processing blocked ALL commands
3. Image-based PDFs triggered Claude Vision API (1 call per page!)
4. 90-page PDF × 10 seconds = 15 MINUTES blocking the bot
5. CPU maxed out → thermal shutdown → board damage

### Offload Heavy Work To:
- **Mac Mini/MacBook** - PDF processing, image analysis
- **n8n** - AI API calls, workflow orchestration
- **Beelink** - Local Ollama inference (if available)

### Before Any Heavy Processing:
```python
# ALWAYS check RAM first
import psutil
mem = psutil.virtual_memory()
if mem.percent > 80:
    return "❌ RAM too high, try later"
```

### Safe Architecture for Heavy Tasks:
1. User sends command to Telegram bot
2. Bot writes job to queue (database/file)
3. Bot returns immediately: "Job queued!"
4. Separate service picks up job
5. Service processes in background
6. Service notifies user when done

---

## Common Issues

### Bot Not Responding
1. Check if blocked: `journalctl -u netpet-telegram -f`
2. If processing something: wait or restart
3. Restart: `systemctl restart netpet-telegram`

### Service Won't Start
1. Check syntax: `python3 /opt/netpet/scripts/service.py`
2. Check logs: `journalctl -u netpet-<service> -n 50`
3. Check imports: missing modules?

### Database Locked
1. Find who's locking: `fuser /opt/netpet/db/grimoire.db`
2. Usually a stuck process - restart services

### Out of Memory
1. Check: `free -m`
2. Kill heavy process: `pkill -f pdf_processor`
3. Restart bot: `systemctl restart netpet-telegram`

---

## Service Health Commands

```bash
# All NetPet services status
systemctl list-units --type=service | grep netpet

# RAM usage
free -m

# CPU temp (Le Potato)
cat /sys/class/thermal/thermal_zone0/temp  # Divide by 1000 for °C

# Top memory consumers
ps aux --sort=-%mem | head -10

# Bot logs
journalctl -u netpet-telegram -f
```
