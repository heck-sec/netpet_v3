#!/usr/bin/env python3
"""
NetPet Spoof Command - MAC address randomization and management
/spoof - MAC randomization for OPSEC
"""
import subprocess
import sqlite3
import random
import re
import logging
from typing import Callable, List, Optional
from datetime import datetime
from pathlib import Path

logger = logging.getLogger('netpet.spoof')
DB_PATH = Path("/opt/netpet/db/grimoire.db")

# OUI prefixes for realistic MAC generation
REALISTIC_OUIS = [
    '00:0C:29',  # VMware
    '00:50:56',  # VMware
    '08:00:27',  # VirtualBox
    '52:54:00',  # QEMU
    'DE:AD:BE',  # Generic
    '02:00:00',  # Locally administered
]

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def generate_random_mac(oui: str = None) -> str:
    """Generate a random MAC address"""
    if not oui:
        oui = random.choice(REALISTIC_OUIS)
    
    # Generate last 3 octets
    suffix = ':'.join([f'{random.randint(0, 255):02x}' for _ in range(3)])
    return f"{oui}:{suffix}".lower()

def get_interfaces() -> List[dict]:
    """Get list of network interfaces"""
    try:
        result = subprocess.run(['ip', 'link', 'show'], capture_output=True, text=True)
        interfaces = []
        for line in result.stdout.split('\n'):
            match = re.match(r'^\d+:\s+(\w+):', line)
            if match:
                iface = match.group(1)
                if iface not in ['lo', 'docker0'] and not iface.startswith('veth'):
                    # Get current MAC
                    mac_result = subprocess.run(['cat', f'/sys/class/net/{iface}/address'], 
                                               capture_output=True, text=True)
                    mac = mac_result.stdout.strip() if mac_result.returncode == 0 else 'unknown'
                    interfaces.append({'name': iface, 'mac': mac})
        return interfaces
    except Exception as e:
        logger.error(f"Failed to get interfaces: {e}")
        return []

def save_original_mac(interface: str, mac: str):
    """Save original MAC for restoration"""
    conn = get_db()
    conn.execute("""
        INSERT OR REPLACE INTO mac_originals (interface, original_mac, saved_at)
        VALUES (?, ?, ?)
    """, (interface, mac, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_original_mac(interface: str) -> Optional[str]:
    """Get saved original MAC"""
    conn = get_db()
    cursor = conn.execute("SELECT original_mac FROM mac_originals WHERE interface = ?", (interface,))
    row = cursor.fetchone()
    conn.close()
    return row['original_mac'] if row else None

def spoof_mac(interface: str, new_mac: str) -> dict:
    """Change MAC address on interface"""
    try:
        # Bring interface down
        subprocess.run(['ip', 'link', 'set', interface, 'down'], check=True)
        
        # Change MAC
        subprocess.run(['ip', 'link', 'set', interface, 'address', new_mac], check=True)
        
        # Bring interface up
        subprocess.run(['ip', 'link', 'set', interface, 'up'], check=True)
        
        return {'status': 'ok', 'interface': interface, 'new_mac': new_mac}
    except subprocess.CalledProcessError as e:
        return {'status': 'error', 'error': str(e)}

def handle_spoof(send_msg: Callable, args: str):
    """Handle /spoof command
    Usage:
        /spoof              - Show interfaces and current MACs
        /spoof <iface>      - Randomize MAC on interface
        /spoof <iface> <mac> - Set specific MAC
        /spoof restore <iface> - Restore original MAC
        /spoof auto         - Auto-randomize enabled interfaces
    """
    parts = args.strip().split() if args.strip() else []
    
    # Ensure table exists
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS mac_originals (
            interface TEXT PRIMARY KEY,
            original_mac TEXT,
            saved_at TEXT
        )
    """)
    conn.commit()
    conn.close()
    
    if not parts:
        # Show interfaces
        interfaces = get_interfaces()
        if not interfaces:
            send_msg("❌ No network interfaces found")
            return
        
        msg = "🎭 MAC Spoof Status\n\n"
        for iface in interfaces:
            original = get_original_mac(iface['name'])
            status = "🔄 spoofed" if original and original != iface['mac'] else "📍 original"
            msg += f"- {iface['name']}: {iface['mac']} {status}\n"
        
        msg += "\nCommands:\n"
        msg += "- /spoof eth0 - randomize\n"
        msg += "- /spoof eth0 aa:bb:cc:dd:ee:ff - set specific\n"
        msg += "- /spoof restore eth0 - restore original"
        send_msg(msg)
        return
    
    cmd = parts[0].lower()
    
    if cmd == 'restore':
        if len(parts) < 2:
            send_msg("❌ Usage: /spoof restore <interface>")
            return
        interface = parts[1]
        original = get_original_mac(interface)
        if not original:
            send_msg(f"❌ No saved original MAC for {interface}")
            return
        result = spoof_mac(interface, original)
        if result['status'] == 'ok':
            send_msg(f"✅ Restored {interface} to {original}")
        else:
            send_msg(f"❌ Failed: {result.get('error')}")
        return
    
    # Assume first arg is interface
    interface = cmd
    interfaces = [i['name'] for i in get_interfaces()]
    
    if interface not in interfaces:
        send_msg(f"❌ Unknown interface: {interface}\nAvailable: {', '.join(interfaces)}")
        return
    
    # Get current MAC to save as original
    current = next((i['mac'] for i in get_interfaces() if i['name'] == interface), None)
    if current and not get_original_mac(interface):
        save_original_mac(interface, current)
    
    # Determine new MAC
    if len(parts) >= 2:
        new_mac = parts[1]
        if not re.match(r'^([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$', new_mac):
            send_msg(f"❌ Invalid MAC format: {new_mac}")
            return
    else:
        new_mac = generate_random_mac()
    
    send_msg(f"🎭 Spoofing {interface}...")
    result = spoof_mac(interface, new_mac)
    
    if result['status'] == 'ok':
        send_msg(f"✅ {interface} MAC changed to {new_mac}")
    else:
        send_msg(f"❌ Failed: {result.get('error')}")

