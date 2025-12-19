#!/usr/bin/env python3
"""
NetPet Health Monitor - Crash reporting & cross-device health checks
- Monitors service health
- Sends Telegram alerts on crashes
- Cross-device health checks (Potato <-> Pi)
- Tracks uptime and restart reasons
"""
import os
import sys
import json
import time
import subprocess
import requests
from datetime import datetime
from pathlib import Path

# Config
HEALTH_FILE = '/opt/netpet/data/health_status.json'
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '')

# Device IPs
DEVICES = {
    'potato': {'local': '192.168.1.203', 'tailscale': '100.72.32.3'},
    'pizero': {'local': '192.168.1.83', 'tailscale': '100.117.227.81'}
}

def send_alert(message: str):
    """Send Telegram alert"""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print(f"[ALERT] {message}")
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, data={
            'chat_id': TELEGRAM_CHAT_ID,
            'text': message,
            'parse_mode': 'HTML'
        }, timeout=10)
    except Exception as e:
        print(f"Alert send failed: {e}")


def get_uptime() -> dict:
    """Get system uptime info"""
    try:
        with open('/proc/uptime', 'r') as f:
            uptime_seconds = float(f.read().split()[0])

        # Get boot time
        result = subprocess.run(['who', '-b'], capture_output=True, text=True)
        boot_time = result.stdout.strip().replace('system boot', '').strip()

        return {
            'uptime_seconds': uptime_seconds,
            'uptime_human': format_duration(uptime_seconds),
            'boot_time': boot_time
        }
    except:
        return {'uptime_seconds': 0, 'uptime_human': 'unknown', 'boot_time': 'unknown'}


def format_duration(seconds: float) -> str:
    """Format seconds as human readable"""
    days = int(seconds // 86400)
    hours = int((seconds % 86400) // 3600)
    mins = int((seconds % 3600) // 60)
    if days > 0:
        return f"{days}d {hours}h {mins}m"
    elif hours > 0:
        return f"{hours}h {mins}m"
    else:
        return f"{mins}m"


def check_service(service_name: str) -> dict:
    """Check systemd service status"""
    try:
        result = subprocess.run(
            ['systemctl', 'is-active', service_name],
            capture_output=True, text=True
        )
        is_active = result.stdout.strip() == 'active'

        # Get recent failures
        result = subprocess.run(
            ['journalctl', '-u', service_name, '-n', '5', '--no-pager', '-p', 'err'],
            capture_output=True, text=True
        )
        recent_errors = result.stdout.strip()

        return {
            'name': service_name,
            'active': is_active,
            'recent_errors': recent_errors[:500] if recent_errors else None
        }
    except Exception as e:
        return {'name': service_name, 'active': False, 'error': str(e)}


def ping_device(ip: str, timeout: int = 3) -> bool:
    """Ping a device"""
    try:
        result = subprocess.run(
            ['ping', '-c', '1', '-W', str(timeout), ip],
            capture_output=True, timeout=timeout + 2
        )
        return result.returncode == 0
    except:
        return False


def check_peer_health() -> dict:
    """Check health of peer device (Pi checks Potato, Potato checks Pi)"""
    hostname = subprocess.run(['hostname'], capture_output=True, text=True).stdout.strip()

    if 'potato' in hostname.lower() or 'lepotato' in hostname.lower():
        peer = 'pizero'
        peer_ips = DEVICES['pizero']
    else:
        peer = 'potato'
        peer_ips = DEVICES['potato']

    # Try local first, then Tailscale
    local_ok = ping_device(peer_ips['local'])
    tailscale_ok = ping_device(peer_ips['tailscale']) if not local_ok else True

    return {
        'peer': peer,
        'local_reachable': local_ok,
        'tailscale_reachable': tailscale_ok,
        'healthy': local_ok or tailscale_ok
    }


def detect_crash() -> dict:
    """Detect if system recently crashed/rebooted unexpectedly"""
    uptime = get_uptime()
    prev_state = load_health_state()

    crash_detected = False
    crash_reason = None

    # If uptime < 10 minutes and we had a previous state with higher uptime
    if uptime['uptime_seconds'] < 600:
        prev_uptime = prev_state.get('uptime_seconds', 0)
        if prev_uptime > uptime['uptime_seconds'] + 60:
            crash_detected = True
            crash_reason = "Unexpected reboot detected"

    # Check dmesg for crash indicators
    try:
        result = subprocess.run(
            ['dmesg', '--level=emerg,alert,crit'],
            capture_output=True, text=True
        )
        if result.stdout.strip():
            crash_reason = result.stdout.strip()[-200:]
    except:
        pass

    return {
        'crashed': crash_detected,
        'reason': crash_reason,
        'uptime': uptime
    }


def run_health_check():
    """Run full health check and alert on issues"""
    hostname = subprocess.run(['hostname'], capture_output=True, text=True).stdout.strip()

    # Check for crash
    crash_info = detect_crash()
    if crash_info['crashed']:
        send_alert(
            f"🔴 <b>CRASH DETECTED</b> on {hostname}\n\n"
            f"Reason: {crash_info['reason'] or 'Unknown'}\n"
            f"Uptime: {crash_info['uptime']['uptime_human']}\n"
            f"Boot: {crash_info['uptime']['boot_time']}"
        )

    # Check services
    services = ['netpet-telegram']
    for svc in services:
        status = check_service(svc)
        if not status['active']:
            send_alert(
                f"⚠️ <b>Service Down</b> on {hostname}\n\n"
                f"Service: {svc}\n"
                f"Errors: {status.get('recent_errors', 'None')[:300]}"
            )

    # Check peer device
    peer = check_peer_health()
    if not peer['healthy']:
        send_alert(
            f"🟠 <b>Peer Unreachable</b>\n\n"
            f"From: {hostname}\n"
            f"Peer: {peer['peer']}\n"
            f"Local: {'✅' if peer['local_reachable'] else '❌'}\n"
            f"Tailscale: {'✅' if peer['tailscale_reachable'] else '❌'}"
        )

    # Save current state
    save_health_state({
        'hostname': hostname,
        'uptime_seconds': crash_info['uptime']['uptime_seconds'],
        'last_check': datetime.now().isoformat(),
        'services': {s: check_service(s)['active'] for s in services},
        'peer_healthy': peer['healthy']
    })

    return {
        'hostname': hostname,
        'crash': crash_info,
        'peer': peer,
        'uptime': crash_info['uptime']
    }


def get_health_status() -> dict:
    """Get current health status for /status command"""
    hostname = subprocess.run(['hostname'], capture_output=True, text=True).stdout.strip()
    uptime = get_uptime()
    peer = check_peer_health()

    services = {}
    for svc in ['netpet-telegram', 'netpet-monitor']:
        status = check_service(svc)
        services[svc] = status['active']

    return {
        'hostname': hostname,
        'uptime': uptime,
        'peer': peer,
        'services': services,
        'last_check': datetime.now().isoformat()
    }


def get_memory_status() -> dict:
    """Get RAM and swap usage - CRITICAL for avoiding OOM kills"""
    try:
        with open('/proc/meminfo', 'r') as f:
            meminfo = {}
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    key = parts[0].rstrip(':')
                    value = int(parts[1])  # in kB
                    meminfo[key] = value

        total = meminfo.get('MemTotal', 0)
        available = meminfo.get('MemAvailable', 0)
        used = total - available
        swap_total = meminfo.get('SwapTotal', 0)
        swap_free = meminfo.get('SwapFree', 0)
        swap_used = swap_total - swap_free

        # Calculate percentages
        ram_percent = (used / total * 100) if total > 0 else 0
        swap_percent = (swap_used / swap_total * 100) if swap_total > 0 else 0

        # Danger levels
        if ram_percent > 90:
            ram_status = '🔴 CRITICAL'
        elif ram_percent > 75:
            ram_status = '🟠 HIGH'
        elif ram_percent > 50:
            ram_status = '🟡 MODERATE'
        else:
            ram_status = '🟢 OK'

        return {
            'total_mb': total // 1024,
            'used_mb': used // 1024,
            'available_mb': available // 1024,
            'percent': round(ram_percent, 1),
            'status': ram_status,
            'swap_total_mb': swap_total // 1024,
            'swap_used_mb': swap_used // 1024,
            'swap_percent': round(swap_percent, 1)
        }
    except Exception as e:
        return {'error': str(e), 'status': '❓ UNKNOWN', 'total_mb': 0, 'used_mb': 0, 'available_mb': 0, 'percent': 0, 'swap_total_mb': 0, 'swap_used_mb': 0, 'swap_percent': 0}


def load_health_state() -> dict:
    """Load previous health state from file"""
    try:
        with open(HEALTH_FILE, 'r') as f:
            return json.load(f)
    except:
        return {}


def save_health_state(state: dict):
    """Save health state to file"""
    try:
        Path(HEALTH_FILE).parent.mkdir(parents=True, exist_ok=True)
        with open(HEALTH_FILE, 'w') as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        print(f"Failed to save state: {e}")


def try_restart_service(service: str) -> bool:
    """Attempt to restart a local service"""
    try:
        result = subprocess.run(['systemctl', 'restart', service], capture_output=True, timeout=30)
        return result.returncode == 0
    except:
        return False


def continuous_monitor(interval: int = 300):
    """Run health checks continuously every N seconds - only alerts on STATE CHANGES"""
    hostname = subprocess.run(['hostname'], capture_output=True, text=True).stdout.strip()
    is_potato = 'potato' in hostname.lower() or hostname == 'lepotato'

    print(f"🏥 NetPet Health Monitor starting on {hostname}")
    print(f"   Check interval: {interval}s")
    print(f"   Device type: {'Potato (master)' if is_potato else 'Pi Zero (secondary)'}")

    # Device-specific services (Pi doesn't run telegram, passive-monitor, etc)
    if is_potato:
        services = ['netpet-telegram', 'netpet-alerter', 'netpet-stance-scanner', 'netpet-passive-monitor']
        peer_name = 'pizero'
        peer_ips = DEVICES.get('pizero', {})
    else:
        services = ['netpet-alerter', 'netpet-stance-scanner']  # Pi only runs these
        peer_name = 'potato'
        peer_ips = DEVICES.get('potato', {})

    # State tracking - only alert on CHANGES
    prev_state = load_health_state()
    service_states = prev_state.get('services', {})
    peer_reachable = prev_state.get('peer_reachable', True)
    check_count = 0

    print(f"   Monitoring: {', '.join(services)}")
    # Don't spam startup alert - just log it
    print(f"🟢 Health Monitor Online")

    while True:
        try:
            check_count += 1
            changes = []

            # Check local services
            for svc in services:
                status = check_service(svc)
                was_active = service_states.get(svc, True)

                if status['active'] != was_active:
                    # STATE CHANGED - alert!
                    if status['active']:
                        changes.append(f"✅ {svc} recovered")
                        print(f"✅ {svc} is now ACTIVE")
                    else:
                        print(f"⚠️ {svc} is DOWN - attempting restart...")
                        if try_restart_service(svc):
                            changes.append(f"🔧 Auto-healed {svc}")
                            status['active'] = True  # Update after restart
                        else:
                            changes.append(f"🚨 {svc} won't start!")

                    service_states[svc] = status['active']

            # Check peer connectivity every 6th check (~30 min at 300s interval)
            if check_count % 6 == 1:
                peer_now_reachable = False
                for ip_type, ip in peer_ips.items():
                    if ip and ping_host(ip):
                        peer_now_reachable = True
                        break

                if peer_now_reachable != peer_reachable:
                    # Peer state changed - alert!
                    if peer_now_reachable:
                        changes.append(f"🟢 {peer_name} back online")
                    else:
                        changes.append(f"🟠 {peer_name} unreachable")
                    peer_reachable = peer_now_reachable

            # Only send alert if something changed
            if changes:
                msg = f"<b>{hostname}</b>\n" + "\n".join(changes)
                send_alert(msg)

            # Save state
            save_health_state({
                'services': service_states,
                'peer_reachable': peer_reachable,
                'last_check': datetime.now().isoformat(),
                'check_count': check_count
            })

            print(f"[{check_count}] Health OK, sleeping {interval}s...")

        except Exception as e:
            print(f"Health check error: {e}")

        time.sleep(interval)


def ping_host(ip: str, timeout: int = 3) -> bool:
    """Quick ping check"""
    try:
        result = subprocess.run(
            ['ping', '-c', '1', '-W', str(timeout), ip],
            capture_output=True, timeout=timeout+2
        )
        return result.returncode == 0
    except:
        return False


if __name__ == '__main__':
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == '--daemon':
        # Run as continuous daemon
        interval = int(sys.argv[2]) if len(sys.argv) > 2 else 300
        continuous_monitor(interval)
    else:
        # Run single health check
        result = run_health_check()
        print(json.dumps(result, indent=2))

