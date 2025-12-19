#!/usr/bin/env python3
"""
NetPet DNS Failover Monitor
Monitors Pi-hole DNS servers and manages failover.

Primary: Pi Zero (192.168.1.83)
Backup: Scout (192.168.1.201)

Run as service or cron every minute:
  * * * * * /usr/bin/python3 /opt/netpet/scripts/dns_failover.py

Or as daemon:
  python3 dns_failover.py --daemon
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# Configuration
PRIMARY_DNS = "192.168.1.83"    # Pi Zero
BACKUP_DNS = "192.168.1.201"    # Scout
CHECK_INTERVAL = 30             # seconds between checks in daemon mode
FAIL_THRESHOLD = 3              # failures before failover
STATE_FILE = Path("/opt/netpet/logs/dns_state.json")
LOG_FILE = Path("/opt/netpet/logs/dns_failover.log")

# Telegram alert config
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8501265915:AAEK9wHd2QP_VNIfXHIysMvGnU_8sW1xGHg")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "-5085294926")

def log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(LOG_FILE, 'a') as f:
            f.write(line + "\n")
    except:
        pass

def send_alert(msg: str):
    """Send Telegram alert"""
    try:
        import requests
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": f"🌐 DNS: {msg}"}, timeout=5)
    except:
        pass

def check_dns(server: str, timeout: int = 3) -> bool:
    """Check if DNS server responds"""
    try:
        result = subprocess.run(
            ["dig", f"@{server}", "google.com", "+short", f"+time={timeout}"],
            capture_output=True, text=True, timeout=timeout + 2
        )
        return bool(result.stdout.strip())
    except:
        return False

def load_state() -> dict:
    """Load current failover state"""
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except:
            pass
    return {
        "active": PRIMARY_DNS,
        "primary_failures": 0,
        "backup_failures": 0,
        "last_failover": None,
        "last_check": None
    }

def save_state(state: dict):
    """Save failover state"""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))

def check_and_failover():
    """Main check logic"""
    state = load_state()
    state["last_check"] = datetime.now().isoformat()
    
    primary_ok = check_dns(PRIMARY_DNS)
    backup_ok = check_dns(BACKUP_DNS)
    
    # Update failure counts
    if primary_ok:
        state["primary_failures"] = 0
    else:
        state["primary_failures"] += 1
        log(f"⚠️ Primary DNS ({PRIMARY_DNS}) failed - count: {state['primary_failures']}")
    
    if backup_ok:
        state["backup_failures"] = 0
    else:
        state["backup_failures"] += 1
        log(f"⚠️ Backup DNS ({BACKUP_DNS}) failed - count: {state['backup_failures']}")
    
    # Failover logic
    current = state["active"]
    
    if current == PRIMARY_DNS:
        # Currently on primary - check if need to failover
        if state["primary_failures"] >= FAIL_THRESHOLD and backup_ok:
            state["active"] = BACKUP_DNS
            state["last_failover"] = datetime.now().isoformat()
            log(f"🔄 FAILOVER: Primary down, switching to backup ({BACKUP_DNS})")
            send_alert(f"⚠️ Failover to Scout ({BACKUP_DNS}) - Pi Zero down")
    else:
        # Currently on backup - check if can return to primary
        if primary_ok and state["primary_failures"] == 0:
            state["active"] = PRIMARY_DNS
            state["last_failover"] = datetime.now().isoformat()
            log(f"✅ RECOVERY: Primary back up, switching to primary ({PRIMARY_DNS})")
            send_alert(f"✅ Recovered to Pi Zero ({PRIMARY_DNS})")
    
    # Status summary
    status = "✅" if primary_ok else "❌"
    backup_status = "✅" if backup_ok else "❌"
    active_marker = "◀" if state["active"] == PRIMARY_DNS else ""
    backup_marker = "◀" if state["active"] == BACKUP_DNS else ""
    
    log(f"Status: Primary {status}{active_marker} | Backup {backup_status}{backup_marker}")
    
    save_state(state)
    return state

def daemon_mode():
    """Run as continuous daemon"""
    log("🚀 DNS Failover Daemon started")
    while True:
        try:
            check_and_failover()
        except Exception as e:
            log(f"❌ Error: {e}")
        time.sleep(CHECK_INTERVAL)

def show_status():
    """Show current status"""
    state = load_state()
    primary_ok = "✅" if check_dns(PRIMARY_DNS) else "❌"
    backup_ok = "✅" if check_dns(BACKUP_DNS) else "❌"
    
    print(f"\n🌐 DNS Failover Status\n")
    print(f"Primary (Pi Zero):  {PRIMARY_DNS}  {primary_ok}")
    print(f"Backup (Scout):     {BACKUP_DNS}  {backup_ok}")
    print(f"Active:             {state['active']}")
    print(f"Last failover:      {state.get('last_failover', 'Never')}")
    print(f"Last check:         {state.get('last_check', 'Never')}")
    print()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="DNS Failover Monitor")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon")
    parser.add_argument("--status", action="store_true", help="Show status")
    parser.add_argument("--check", action="store_true", help="Run single check")
    args = parser.parse_args()
    
    if args.status:
        show_status()
    elif args.daemon:
        daemon_mode()
    else:
        check_and_failover()

