#!/usr/bin/env python3
"""
NetPet Device Alerter - Comprehensive Security Alerts
CRITICAL SERVICE - Immediate Telegram notification for:
1. New unknown devices
2. Known device at unusual time (if pattern exists)
3. Potential MAC spoofing (same hostname, different MAC)
4. Device behavior anomalies (via baseline comparison)

This runs INDEPENDENTLY of n8n - direct to Telegram API.
"""

import os
import sys
import time
import sqlite3
import requests
from datetime import datetime, timedelta
from pathlib import Path

# Configuration
DB_PATH = Path("/opt/netpet/db/grimoire.db")
CHECK_INTERVAL = 30  # Check every 30 seconds
ALERT_COOLDOWN = 300  # Don't re-alert same device within 5 minutes
ANOMALY_CHECK_INTERVAL = 300  # Check anomalies every 5 min

# QUIET MODE: Only alert for high-confidence detections
# Uncertain anomalies go to digest, not instant alerts
QUIET_MODE = True
DIGEST_PATH = Path("/opt/netpet/logs/anomaly_digest.json")

# Severity thresholds for instant alerts (only these bypass digest)
INSTANT_ALERT_SEVERITIES = ['critical', 'high']  # medium/low go to digest

# Telegram - load from env or direct
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "-5085294926")

# Track alerted devices to prevent spam
alerted_devices = {}  # {mac: last_alert_time}
alerted_anomalies = {}  # {anomaly_key: last_alert_time}
last_anomaly_check = datetime.now() - timedelta(seconds=ANOMALY_CHECK_INTERVAL)


def log(msg: str):
    """Timestamped log"""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}")
    sys.stdout.flush()


def add_to_digest(anomaly_type: str, severity: str, data: dict):
    """Add anomaly to daily digest instead of instant alert"""
    import json
    try:
        digest = []
        if DIGEST_PATH.exists():
            with open(DIGEST_PATH, 'r') as f:
                digest = json.load(f)

        digest.append({
            'type': anomaly_type,
            'severity': severity,
            'data': data,
            'timestamp': datetime.now().isoformat()
        })

        # Keep last 24 hours only
        cutoff = (datetime.now() - timedelta(hours=24)).isoformat()
        digest = [d for d in digest if d['timestamp'] > cutoff]

        with open(DIGEST_PATH, 'w') as f:
            json.dump(digest, f, indent=2)

        log(f"📋 Added {anomaly_type} to digest (severity: {severity})")
    except Exception as e:
        log(f"Digest error: {e}")


def should_instant_alert(severity: str) -> bool:
    """Check if this severity warrants instant alert vs digest"""
    if not QUIET_MODE:
        return True  # Quiet mode off = all instant alerts
    return severity in INSTANT_ALERT_SEVERITIES


def send_telegram(message: str) -> bool:
    """Send alert directly to Telegram - NO n8n dependency"""
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        data = {
            "chat_id": TELEGRAM_CHAT_ID, 
            "text": message, 
            "parse_mode": "HTML"
        }
        resp = requests.post(url, data=data, timeout=10)
        if resp.status_code == 200:
            log(f"✅ Telegram alert sent")
            return True
        else:
            log(f"❌ Telegram error: {resp.status_code} - {resp.text[:100]}")
            return False
    except Exception as e:
        log(f"❌ Telegram exception: {e}")
        return False


def get_new_unknown_devices() -> list:
    """Get devices first seen in last 5 minutes that aren't classified as trusted"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Check which tables exist for compatibility with Pi Zero's older schema
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row[0] for row in cursor.fetchall()}

        has_details = 'device_details' in tables
        has_classifications = 'device_classifications' in tables
        has_trust = 'device_trust' in tables

        # Build query based on available tables
        if has_details and has_classifications and has_trust:
            cursor.execute("""
                SELECT d.id, d.mac, d.uid, d.ip, d.vendor, d.first_seen,
                       dd.hostname, dd.custom_name,
                       dc.device_type, dc.confidence,
                       dt.trust_level
                FROM devices d
                LEFT JOIN device_details dd ON d.id = dd.device_id
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN device_trust dt ON d.id = dt.device_id
                WHERE d.first_seen > datetime('now', 'localtime', '-5 minutes')
                  AND (dt.trust_level IS NULL OR dt.trust_level NOT IN ('personal', 'friend'))
                  AND (dc.device_type IS NULL OR dc.device_type NOT IN ('netpet', 'container'))
                ORDER BY d.first_seen DESC
            """)
        else:
            # Fallback: just check devices table
            cursor.execute("""
                SELECT id, mac, uid, ip, vendor, first_seen,
                       NULL as hostname, NULL as custom_name,
                       NULL as device_type, NULL as confidence,
                       NULL as trust_level
                FROM devices
                WHERE first_seen > datetime('now', 'localtime', '-5 minutes')
                ORDER BY first_seen DESC
            """)
        
        devices = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return devices
    except Exception as e:
        log(f"DB error: {e}")
        return []


def format_device_alert(device: dict) -> str:
    """Format a new device alert message"""
    mac = device.get('mac', 'Unknown')
    uid = device.get('uid', mac[-4:])
    ip = device.get('ip', 'N/A')
    vendor = device.get('vendor', 'Unknown vendor')
    hostname = device.get('hostname') or device.get('custom_name') or 'Unknown'
    device_type = device.get('device_type', 'unknown')
    confidence = device.get('confidence', 0)
    first_seen = device.get('first_seen', 'Unknown')
    
    # Determine urgency emoji
    if confidence and confidence > 0.5:
        emoji = "🟡"  # Partially classified
    else:
        emoji = "🔴"  # Unknown/suspicious
    
    msg = f"""
{emoji} <b>NEW DEVICE DETECTED</b>

📱 <b>{hostname}</b> [{uid}]
📍 IP: <code>{ip}</code>
🔗 MAC: <code>{mac}</code>
🏭 Vendor: {vendor}
🏷 Type: {device_type} ({int(confidence*100) if confidence else 0}%)
⏰ First seen: {first_seen}

Use <code>/classify {uid} &lt;type&gt;</code> to identify
Or <code>/investigate {uid}</code> for deep scan
"""
    return msg.strip()


def should_alert(mac: str) -> bool:
    """Check if we should alert for this device (cooldown check)"""
    if mac not in alerted_devices:
        return True

    last_alert = alerted_devices[mac]
    if (datetime.now() - last_alert).total_seconds() > ALERT_COOLDOWN:
        return True

    return False


def check_mac_spoofing() -> list:
    """Detect potential MAC spoofing - same hostname, different MAC"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Find hostnames appearing with multiple MACs recently
        cursor.execute("""
            SELECT dd.hostname, GROUP_CONCAT(DISTINCT d.mac) as macs, COUNT(DISTINCT d.mac) as mac_count
            FROM devices d
            JOIN device_details dd ON d.id = dd.device_id
            WHERE dd.hostname IS NOT NULL
              AND dd.hostname != ''
              AND d.last_seen > datetime('now', 'localtime', '-24 hours')
            GROUP BY dd.hostname
            HAVING COUNT(DISTINCT d.mac) > 1
        """)

        suspects = []
        for row in cursor.fetchall():
            hostname = row['hostname']
            macs = row['macs']
            # Skip obvious randomized names
            if hostname.lower() in ('localhost', 'unknown', 'android', 'iphone'):
                continue
            suspects.append({
                'hostname': hostname,
                'macs': macs,
                'count': row['mac_count']
            })

        conn.close()
        return suspects
    except Exception as e:
        log(f"MAC spoof check error: {e}")
        return []


def check_unusual_time_activity() -> list:
    """Detect devices active at unusual times based on learned patterns

    QUIET MODE: Only alert after:
    1. System has 7+ days of data (168+ hourly samples)
    2. Device has been seen on 3+ different days at other times
    3. Device has NEVER been seen at this day/hour in 7+ days of observations
    """
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Check if tables exist
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='device_patterns'")
        if not cursor.fetchone():
            conn.close()
            return []

        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='learning_state'")
        if not cursor.fetchone():
            conn.close()
            return []

        # CRITICAL: Check if we're still in learning mode
        cursor.execute("""
            SELECT mode, samples_collected, baseline_ready_at
            FROM learning_state WHERE location_id = 'home'
        """)
        learning = cursor.fetchone()

        # Require MINIMUM 7 days (168 hourly samples) before ANY unusual time alerts
        MIN_SAMPLES_FOR_PREDICTIONS = 168
        if not learning or learning['samples_collected'] < MIN_SAMPLES_FOR_PREDICTIONS:
            conn.close()
            return []  # Still learning, no alerts

        # Also require baseline to have been ready for at least 3 days
        if learning['baseline_ready_at']:
            baseline_age = datetime.now() - datetime.fromisoformat(learning['baseline_ready_at'])
            if baseline_age.days < 3:
                conn.close()
                return []  # Baseline too fresh, give it time

        now = datetime.now()
        dow = now.weekday()
        hour = now.hour

        # Find devices that:
        # 1. Are seen now (last 10 min)
        # 2. Are NOT personal/trusted
        # 3. Have been observed on 3+ different days total (well-known device)
        # 4. Have NEVER been seen at this day/hour combo in all observations
        # 5. Have at least 50 total appearances (we REALLY know this device)
        cursor.execute("""
            SELECT d.uid, d.mac, dd.custom_name, dd.hostname
            FROM devices d
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            WHERE d.last_seen > datetime('now', 'localtime', '-10 minutes')
              AND (dt.trust_level IS NULL OR dt.trust_level NOT IN ('personal', 'friend', 'netpet'))
              -- Never seen at this specific day/hour
              AND d.id NOT IN (
                  SELECT device_id FROM device_patterns
                  WHERE day_of_week = ? AND hour_of_day = ?
              )
              -- Has been seen at 3+ different day/hour combinations (known pattern)
              AND d.id IN (
                  SELECT device_id FROM device_patterns
                  GROUP BY device_id
                  HAVING COUNT(DISTINCT day_of_week) >= 3
                     AND SUM(appearance_count) >= 50
              )
        """, (dow, hour))

        unusual = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return unusual
    except Exception as e:
        log(f"Unusual time check error: {e}")
        return []


def check_baseline_anomalies() -> list:
    """Compare current state to baseline for anomalies"""
    try:
        # Import baseline functions
        sys.path.insert(0, '/opt/netpet')
        from core.baseline_learning import take_baseline_snapshot, get_baseline_average, detect_anomalies

        current = take_baseline_snapshot()
        baseline = get_baseline_average()
        anomalies = detect_anomalies(current, baseline)

        return anomalies
    except Exception as e:
        log(f"Baseline check error: {e}")
        return []


def format_anomaly_alert(anomaly_type: str, data: dict) -> str:
    """Format anomaly alert message"""
    if anomaly_type == 'mac_spoof':
        return f"""
⚠️ <b>POTENTIAL MAC SPOOFING</b>

Hostname: <b>{data['hostname']}</b>
MACs: <code>{data['macs']}</code>
Count: {data['count']} different MACs

Same device name appearing with multiple MAC addresses.
Could indicate MAC spoofing or MAC randomization.
"""
    elif anomaly_type == 'unusual_time':
        name = data.get('custom_name') or data.get('hostname') or data['uid']
        return f"""
🌙 <b>UNUSUAL ACTIVITY TIME</b>

Device: <b>{name}</b> [{data['uid']}]
MAC: <code>{data['mac']}</code>

This device is active at an unusual time.
It has patterns but has never been seen at this hour/day.
"""
    elif anomaly_type == 'baseline':
        return f"""
📊 <b>BASELINE ANOMALY</b>

Type: {data.get('type', 'unknown')}
Severity: {data.get('severity', 'medium')}
Details: {data.get('desc', 'No details')}
"""
    return f"⚠️ Unknown anomaly: {anomaly_type}"


def main():
    global last_anomaly_check

    log("🚨 NetPet Device Alerter starting...")
    log(f"   Check interval: {CHECK_INTERVAL}s")
    log(f"   Alert cooldown: {ALERT_COOLDOWN}s")
    log(f"   Anomaly check interval: {ANOMALY_CHECK_INTERVAL}s")

    # Send startup message
    send_telegram("🟢 <b>NetPet Alert System Online</b>\nNew device + anomaly detection active")

    while True:
        try:
            # === 1. New Unknown Devices (every 30s) ===
            devices = get_new_unknown_devices()

            for device in devices:
                mac = device.get('mac', '')
                if mac and should_alert(mac):
                    log(f"🔔 Alerting for new device: {mac}")
                    msg = format_device_alert(device)
                    if send_telegram(msg):
                        alerted_devices[mac] = datetime.now()

            # === 2. Anomaly Checks (every 5 min) ===
            if (datetime.now() - last_anomaly_check).total_seconds() >= ANOMALY_CHECK_INTERVAL:
                last_anomaly_check = datetime.now()
                log("🔍 Running anomaly checks...")

                # MAC Spoofing
                spoof_suspects = check_mac_spoofing()
                for suspect in spoof_suspects:
                    key = f"spoof_{suspect['hostname']}"
                    if key not in alerted_anomalies or \
                       (datetime.now() - alerted_anomalies[key]).total_seconds() > 3600:  # 1hr cooldown
                        msg = format_anomaly_alert('mac_spoof', suspect)
                        if send_telegram(msg):
                            alerted_anomalies[key] = datetime.now()

                # Unusual Time Activity - goes to DIGEST (medium severity)
                unusual = check_unusual_time_activity()
                for device in unusual[:3]:  # Max 3 per check
                    key = f"unusual_{device['uid']}"
                    if key not in alerted_anomalies or \
                       (datetime.now() - alerted_anomalies[key]).total_seconds() > 7200:
                        # Medium severity = digest only unless quiet mode off
                        if should_instant_alert('medium'):
                            msg = format_anomaly_alert('unusual_time', device)
                            if send_telegram(msg):
                                alerted_anomalies[key] = datetime.now()
                        else:
                            add_to_digest('unusual_time', 'medium', device)
                            alerted_anomalies[key] = datetime.now()

                # Baseline Anomalies - severity determines alert vs digest
                baseline_anomalies = check_baseline_anomalies()
                for anomaly in baseline_anomalies:
                    key = f"baseline_{anomaly['type']}"
                    if key not in alerted_anomalies or \
                       (datetime.now() - alerted_anomalies[key]).total_seconds() > 1800:
                        severity = anomaly.get('severity', 'medium')
                        if should_instant_alert(severity):
                            msg = format_anomaly_alert('baseline', anomaly)
                            if send_telegram(msg):
                                alerted_anomalies[key] = datetime.now()
                        else:
                            add_to_digest('baseline', severity, anomaly)
                            alerted_anomalies[key] = datetime.now()

            # Clean up old entries
            cutoff = datetime.now() - timedelta(seconds=ALERT_COOLDOWN * 2)
            for mac in list(alerted_devices.keys()):
                if alerted_devices[mac] < cutoff:
                    del alerted_devices[mac]

            anomaly_cutoff = datetime.now() - timedelta(hours=24)
            for key in list(alerted_anomalies.keys()):
                if alerted_anomalies[key] < anomaly_cutoff:
                    del alerted_anomalies[key]

        except Exception as e:
            log(f"Error in main loop: {e}")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()

