#!/usr/bin/env python3
"""
Swarm Buddy Monitor - Circular health check system
Each device monitors ONE peer in a ring: A→B→C→A

Ring topology:
- 2 devices: Potato ↔ Pi Zero (bidirectional)
- 3 devices: Potato → Scout → Pi Zero → Potato
"""
import os
import sys
import sqlite3
import subprocess
import socket
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Tuple

logger = logging.getLogger('netpet.swarm.buddy')

DB_PATH = os.environ.get('NETPET_DB', '/opt/netpet/db/grimoire.db')
CHECK_INTERVAL_MINUTES = 30
MAX_FAILURES_BEFORE_ALERT = 3


def get_db():
    """Get database connection"""
    return sqlite3.connect(DB_PATH)


def get_hostname() -> str:
    """Get this device's hostname"""
    return socket.gethostname().lower()


def init_buddy_table():
    """Create swarm_peers table if not exists"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS swarm_peers (
            device_id TEXT PRIMARY KEY,
            buddy_device TEXT,
            buddy_ip_local TEXT,
            buddy_ip_tailscale TEXT,
            buddy_ssh_user TEXT DEFAULT 'root',
            buddy_ssh_port INTEGER DEFAULT 22,
            last_buddy_check TIMESTAMP,
            buddy_status TEXT DEFAULT 'unknown',
            consecutive_failures INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()
    logger.info("swarm_peers table initialized")


def register_buddy(my_id: str, buddy_id: str, buddy_ip_local: str,
                   buddy_ip_tailscale: str = None, ssh_user: str = 'root'):
    """Register who this device monitors"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO swarm_peers (device_id, buddy_device, buddy_ip_local,
                                  buddy_ip_tailscale, buddy_ssh_user)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(device_id) DO UPDATE SET
            buddy_device = excluded.buddy_device,
            buddy_ip_local = excluded.buddy_ip_local,
            buddy_ip_tailscale = excluded.buddy_ip_tailscale,
            buddy_ssh_user = excluded.buddy_ssh_user,
            updated_at = CURRENT_TIMESTAMP
    """, (my_id, buddy_id, buddy_ip_local, buddy_ip_tailscale, ssh_user))
    conn.commit()
    conn.close()
    logger.info(f"Registered: {my_id} → monitors → {buddy_id}")


def get_my_buddy() -> Optional[Dict]:
    """Get the buddy this device should monitor"""
    hostname = get_hostname()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT buddy_device, buddy_ip_local, buddy_ip_tailscale,
               buddy_ssh_user, buddy_ssh_port, consecutive_failures
        FROM swarm_peers WHERE device_id = ?
    """, (hostname,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    return {
        'buddy_device': row[0],
        'buddy_ip_local': row[1],
        'buddy_ip_tailscale': row[2],
        'buddy_ssh_user': row[3],
        'buddy_ssh_port': row[4],
        'consecutive_failures': row[5]
    }


def ping_host(ip: str, count: int = 3) -> bool:
    """Ping a host, return True if reachable"""
    try:
        result = subprocess.run(
            ['ping', '-c', str(count), '-W', '2', ip],
            capture_output=True, timeout=15
        )
        return result.returncode == 0
    except Exception as e:
        logger.error(f"Ping failed: {e}")
        return False


def check_service_ssh(ip: str, user: str = 'root', port: int = 22) -> Tuple[bool, str]:
    """SSH to buddy and check if NetPet service is running"""
    try:
        cmd = [
            'ssh', '-o', 'ConnectTimeout=10', '-o', 'StrictHostKeyChecking=no',
            '-p', str(port), f'{user}@{ip}',
            'systemctl is-active netpet-telegram 2>/dev/null || echo "inactive"'
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        status = result.stdout.strip()
        return status == 'active', status
    except Exception as e:
        logger.error(f"SSH check failed: {e}")
        return False, str(e)


def restart_buddy_service(ip: str, user: str = 'root', port: int = 22) -> bool:
    """Attempt to restart buddy's NetPet service via SSH"""
    try:
        cmd = [
            'ssh', '-o', 'ConnectTimeout=10', '-o', 'StrictHostKeyChecking=no',
            '-p', str(port), f'{user}@{ip}',
            'systemctl restart netpet-telegram'
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        return result.returncode == 0
    except Exception as e:
        logger.error(f"Service restart failed: {e}")
        return False


def update_buddy_status(my_id: str, status: str, reset_failures: bool = False):
    """Update buddy check status in database"""
    conn = get_db()
    cursor = conn.cursor()

    if reset_failures:
        cursor.execute("""
            UPDATE swarm_peers
            SET buddy_status = ?, last_buddy_check = CURRENT_TIMESTAMP,
                consecutive_failures = 0, updated_at = CURRENT_TIMESTAMP
            WHERE device_id = ?
        """, (status, my_id))
    else:
        cursor.execute("""
            UPDATE swarm_peers
            SET buddy_status = ?, last_buddy_check = CURRENT_TIMESTAMP,
                consecutive_failures = consecutive_failures + 1,
                updated_at = CURRENT_TIMESTAMP
            WHERE device_id = ?
        """, (status, my_id))

    conn.commit()
    conn.close()


def send_alert(message: str):
    """Send alert via Telegram"""
    try:
        sys.path.insert(0, '/opt/netpet/scripts')
        from telegram_bot import send_telegram_message
        send_telegram_message(f"🚨 <b>Swarm Alert</b>\n\n{message}")
    except Exception as e:
        logger.error(f"Failed to send alert: {e}")


def check_buddy() -> Dict:
    """
    Main buddy check function - called by cron/timer

    Returns:
        Dict with check results
    """
    hostname = get_hostname()
    buddy = get_my_buddy()

    if not buddy:
        logger.warning(f"No buddy configured for {hostname}")
        return {'status': 'no_buddy', 'message': 'No buddy configured'}

    buddy_name = buddy['buddy_device']
    logger.info(f"Checking buddy: {buddy_name}")

    # Try local IP first, then Tailscale
    ip_to_use = buddy['buddy_ip_local']
    ip_type = 'local'

    if not ping_host(ip_to_use):
        if buddy['buddy_ip_tailscale']:
            ip_to_use = buddy['buddy_ip_tailscale']
            ip_type = 'tailscale'
            if not ping_host(ip_to_use):
                # Both IPs unreachable
                update_buddy_status(hostname, 'unreachable')
                failures = buddy['consecutive_failures'] + 1

                if failures >= MAX_FAILURES_BEFORE_ALERT:
                    send_alert(
                        f"🔴 <b>{buddy_name}</b> is UNREACHABLE\n"
                        f"Failed {failures} consecutive checks\n"
                        f"Local: {buddy['buddy_ip_local']}\n"
                        f"Tailscale: {buddy['buddy_ip_tailscale']}"
                    )

                return {
                    'status': 'unreachable',
                    'buddy': buddy_name,
                    'failures': failures
                }
        else:
            update_buddy_status(hostname, 'unreachable')
            return {'status': 'unreachable', 'buddy': buddy_name}

    # Host is reachable - check service
    service_ok, service_status = check_service_ssh(
        ip_to_use, buddy['buddy_ssh_user'], buddy['buddy_ssh_port']
    )

    if service_ok:
        update_buddy_status(hostname, 'healthy', reset_failures=True)
        logger.info(f"✅ {buddy_name} is healthy (via {ip_type})")
        return {
            'status': 'healthy',
            'buddy': buddy_name,
            'ip_type': ip_type,
            'service': service_status
        }
    else:
        # Service down - try to restart
        logger.warning(f"⚠️ {buddy_name} service is {service_status}, attempting restart...")

        if restart_buddy_service(ip_to_use, buddy['buddy_ssh_user'], buddy['buddy_ssh_port']):
            update_buddy_status(hostname, 'recovered', reset_failures=True)
            send_alert(
                f"🟡 <b>{buddy_name}</b> service was down\n"
                f"Status: {service_status}\n"
                f"✅ Successfully restarted!"
            )
            return {
                'status': 'recovered',
                'buddy': buddy_name,
                'previous_status': service_status
            }
        else:
            update_buddy_status(hostname, 'service_down')
            failures = buddy['consecutive_failures'] + 1

            if failures >= MAX_FAILURES_BEFORE_ALERT:
                send_alert(
                    f"🔴 <b>{buddy_name}</b> service is DOWN\n"
                    f"Status: {service_status}\n"
                    f"❌ Restart failed!\n"
                    f"Failed {failures} consecutive checks"
                )

            return {
                'status': 'service_down',
                'buddy': buddy_name,
                'service': service_status,
                'failures': failures
            }


def setup_ring_topology():
    """
    Configure the buddy ring based on available devices

    Default ring (3 devices):
        Potato → Scout → Pi Zero → Potato

    2 devices:
        Potato ↔ Pi Zero (bidirectional)
    """
    # Known devices - update IPs as needed
    DEVICES = {
        'le-potato': {
            'local': '192.168.1.100',  # Update with actual
            'tailscale': '100.72.32.3',
            'user': 'root'
        },
        'pi-zero': {
            'local': '192.168.1.101',  # Update with actual
            'tailscale': '100.117.227.81',
            'user': 'phenomenaut'
        },
        'scout': {
            'local': '192.168.1.102',  # Update with actual
            'tailscale': '100.124.57.29',
            'user': 'root'
        }
    }

    # Ring: Potato → Scout → Pi Zero → Potato
    RING = [
        ('le-potato', 'scout'),
        ('scout', 'pi-zero'),
        ('pi-zero', 'le-potato')
    ]

    init_buddy_table()

    for watcher, buddy in RING:
        if buddy in DEVICES:
            d = DEVICES[buddy]
            register_buddy(watcher, buddy, d['local'], d['tailscale'], d['user'])

    logger.info("Ring topology configured")


if __name__ == '__main__':
    import argparse
    logging.basicConfig(level=logging.INFO)

    parser = argparse.ArgumentParser(description='Swarm Buddy Monitor')
    parser.add_argument('--setup', action='store_true', help='Setup ring topology')
    parser.add_argument('--check', action='store_true', help='Run buddy check')
    parser.add_argument('--status', action='store_true', help='Show buddy status')
    args = parser.parse_args()

    if args.setup:
        setup_ring_topology()
        print("✅ Ring topology configured")
    elif args.check:
        result = check_buddy()
        print(f"Check result: {result}")
    elif args.status:
        buddy = get_my_buddy()
        if buddy:
            print(f"My buddy: {buddy['buddy_device']}")
            print(f"  Local IP: {buddy['buddy_ip_local']}")
            print(f"  Tailscale: {buddy['buddy_ip_tailscale']}")
            print(f"  Failures: {buddy['consecutive_failures']}")
        else:
            print("No buddy configured")
    else:
        parser.print_help()
