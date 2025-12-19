#!/usr/bin/env python3
"""
NetPet Self-Registration Script
Runs on startup to register:
1. This device's USB hardware
2. Docker containers running on this device
3. Network interfaces

This ensures NetPet knows about itself and doesn't alert on its own components.
"""

import subprocess
import sqlite3
import os
import socket
import json
from datetime import datetime

DB_PATH = '/opt/netpet/db/grimoire.db'

def get_db():
    return sqlite3.connect(DB_PATH)

def get_hostname():
    return socket.gethostname()

def get_node_id():
    """Get this device's node ID from netpet_nodes table"""
    hostname = get_hostname()
    conn = get_db()
    cursor = conn.cursor()
    try:
        # Try hostname first, then nickname
        cursor.execute("SELECT device_id FROM netpet_nodes WHERE hostname = ? OR nickname LIKE ?",
                       (hostname, f"%{hostname}%"))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else None
    except sqlite3.OperationalError:
        # Table doesn't exist on this node (scout without full DB)
        conn.close()
        return None

def register_docker_containers():
    """Register all running Docker containers as trusted NetPet components"""
    print("🐳 Registering Docker containers...")
    
    try:
        # Get all running containers with their IPs
        result = subprocess.run(
            ['docker', 'ps', '--format', '{{.Names}}|{{.Image}}|{{.Ports}}'],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            print("  ⚠️ Docker not available or no containers running")
            return
        
        containers = result.stdout.strip().split('\n')
        if not containers or containers == ['']:
            print("  ℹ️ No containers running")
            return
        
        conn = get_db()
        cursor = conn.cursor()
        
        for line in containers:
            if not line:
                continue
            parts = line.split('|')
            name = parts[0] if len(parts) > 0 else 'unknown'
            image = parts[1] if len(parts) > 1 else 'unknown'
            
            # Get container IP
            ip_result = subprocess.run(
                ['docker', 'inspect', '-f', '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}', name],
                capture_output=True, text=True, timeout=5
            )
            ips = ip_result.stdout.strip().split() if ip_result.returncode == 0 else []
            
            for ip in ips:
                if not ip or not ip.startswith('172.'):
                    continue
                
                # Find device by IP and mark as container
                cursor.execute("SELECT id FROM devices WHERE ip = ?", (ip,))
                row = cursor.fetchone()
                
                if row:
                    device_id = row[0]
                    
                    # Update device_details
                    cursor.execute("""
                        INSERT OR REPLACE INTO device_details (device_id, custom_name, hostname, model, purpose, updated_at)
                        VALUES (?, ?, ?, 'Docker Container', 'NetPet service', CURRENT_TIMESTAMP)
                    """, (device_id, name, name))
                    
                    # Update classification
                    cursor.execute("""
                        UPDATE device_classifications 
                        SET device_type = 'container', ownership = 'netpet', confidence = 1.0,
                            classified_by = 'self_register', is_locked = 1
                        WHERE device_id = ?
                    """, (device_id,))
                    
                    # Update trust
                    cursor.execute("""
                        INSERT OR IGNORE INTO device_trust (device_id, trust_level, trust_status, trusted_by)
                        VALUES (?, 10, 'personal', 'self_register')
                    """, (device_id,))
                    cursor.execute("""
                        UPDATE device_trust SET trust_status = 'personal', trust_level = 10
                        WHERE device_id = ?
                    """, (device_id,))
                    
                    print(f"  ✅ {name} ({ip}) → trusted container")
        
        conn.commit()
        conn.close()
        
    except Exception as e:
        print(f"  ❌ Error: {e}")

def register_docker_bridge_networks():
    """Mark ALL 172.x.x.x IPs as Docker/trusted"""
    print("🌉 Marking Docker bridge networks as trusted...")
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Bulk update all 172.x devices
    cursor.execute("""
        UPDATE device_classifications 
        SET device_type = 'container', ownership = 'netpet', confidence = 1.0,
            classified_by = 'self_register', is_locked = 1
        WHERE device_id IN (SELECT id FROM devices WHERE ip LIKE '172.%')
    """)
    
    cursor.execute("""
        INSERT OR IGNORE INTO device_trust (device_id, trust_level, trust_status, trusted_by)
        SELECT id, 10, 'personal', 'self_register' FROM devices WHERE ip LIKE '172.%'
    """)
    
    cursor.execute("""
        UPDATE device_trust SET trust_status = 'personal', trust_level = 10
        WHERE device_id IN (SELECT id FROM devices WHERE ip LIKE '172.%')
    """)
    
    count = cursor.execute("SELECT COUNT(*) FROM devices WHERE ip LIKE '172.%'").fetchone()[0]
    conn.commit()
    conn.close()
    
    print(f"  ✅ {count} Docker network IPs marked as trusted")

def register_usb_hardware():
    """Register USB hardware plugged into this device"""
    print("🔌 Registering USB hardware...")

    node_id = get_node_id()
    if not node_id:
        print(f"  ⚠️ Node not found for {get_hostname()}, skipping USB registration")
        return

    # Known USB device mappings
    USB_DEVICES = {
        '0e8d:7610': {'name': 'Panda PAU0D AC600', 'short': 'Panda', 'protocol': 'wifi', 'caps': ['wifi_scan', '5ghz', 'monitor_mode']},
        '148f:5370': {'name': 'Ralink RT5370 USB', 'short': 'RT5370', 'protocol': 'wifi', 'caps': ['wifi_scan', '2.4ghz', 'monitor_mode']},
        '2357:0604': {'name': 'TP-Link Bluetooth 5.x', 'short': 'BT5x', 'protocol': 'ble', 'caps': ['ble_scan', 'ble_connect']},
        '10c4:ea60': {'name': 'Adafruit Bluefruit LE Sniffer', 'short': 'Bluefruit', 'protocol': 'ble', 'caps': ['ble_pcap', 'forensics']},
        '0451:16ae': {'name': 'HiLetgo CC2531 Zigbee', 'short': 'Zigbee', 'protocol': 'zigbee', 'caps': ['zigbee_sniff', 'killerbee']},
        '1a86:55d4': {'name': 'HomeSeer SmartStick+ Z8', 'short': 'SmartStick', 'protocol': 'zwave', 'caps': ['zwave_control', 'zwave_scan']},
        '1546:01a7': {'name': 'AOICRIE GPS (u-blox 7)', 'short': 'GPS', 'protocol': 'gps', 'caps': ['gps_location', 'nmea']},
        '08bb:2902': {'name': 'USB Microphone', 'short': 'Mic', 'protocol': 'audio', 'caps': ['audio_input', 'voice']},
    }

    try:
        result = subprocess.run(['lsusb'], capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            print("  ❌ lsusb failed")
            return

        conn = get_db()
        cursor = conn.cursor()

        for line in result.stdout.strip().split('\n'):
            # Parse: Bus 001 Device 007: ID 0451:16ae Texas Instruments...
            if 'ID ' not in line:
                continue

            parts = line.split('ID ')
            if len(parts) < 2:
                continue

            usb_id = parts[1].split()[0]  # e.g., "0451:16ae"

            if usb_id in USB_DEVICES:
                dev = USB_DEVICES[usb_id]

                # Check if already registered
                cursor.execute("""
                    SELECT id FROM netpet_hardware WHERE device_id = ? AND usb_id = ?
                """, (node_id, usb_id))

                if cursor.fetchone():
                    print(f"  ℹ️ {dev['short']} already registered")
                else:
                    cursor.execute("""
                        INSERT INTO netpet_hardware (device_id, usb_id, name, short_name, protocol, capabilities, status)
                        VALUES (?, ?, ?, ?, ?, ?, 'active')
                    """, (node_id, usb_id, dev['name'], dev['short'], dev['protocol'], json.dumps(dev['caps'])))
                    print(f"  ✅ {dev['name']} registered")

        conn.commit()
        conn.close()

    except Exception as e:
        print(f"  ❌ Error: {e}")

def register_network_interfaces():
    """Register this device's network interfaces to the devices table"""
    print("🌐 Registering network interfaces...")

    try:
        # Get all interfaces with IPs
        result = subprocess.run(['ip', '-o', 'addr', 'show'], capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            return

        conn = get_db()
        cursor = conn.cursor()
        hostname = get_hostname()

        for line in result.stdout.strip().split('\n'):
            parts = line.split()
            if len(parts) < 4:
                continue

            iface = parts[1]

            # Skip loopback, docker bridges, veths
            if iface in ('lo', 'docker0') or iface.startswith(('veth', 'br-')):
                continue

            # Find inet address
            for i, p in enumerate(parts):
                if p == 'inet' and i+1 < len(parts):
                    ip = parts[i+1].split('/')[0]

                    # Skip docker IPs
                    if ip.startswith('172.') or ip.startswith('127.'):
                        continue

                    # Get MAC
                    mac_result = subprocess.run(['cat', f'/sys/class/net/{iface}/address'],
                                               capture_output=True, text=True, timeout=5)
                    mac = mac_result.stdout.strip().upper() if mac_result.returncode == 0 else None

                    if mac and ip:
                        # Register or update device
                        cursor.execute("SELECT id FROM devices WHERE UPPER(mac) = ?", (mac,))
                        row = cursor.fetchone()

                        if row:
                            cursor.execute("UPDATE devices SET ip = ?, last_seen = CURRENT_TIMESTAMP WHERE id = ?", (ip, row[0]))
                        else:
                            uid = mac.replace(':', '')[-4:]
                            cursor.execute("""
                                INSERT INTO devices (mac, ip, uid, vendor, first_seen, last_seen)
                                VALUES (?, ?, ?, 'NetPet', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                            """, (mac, ip, uid))

                        print(f"  ✅ {iface}: {ip} ({mac[-5:]})")
                    break

        conn.commit()
        conn.close()

    except Exception as e:
        print(f"  ❌ Error: {e}")

def main():
    print(f"🤖 NetPet Self-Registration - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"   Host: {get_hostname()}")
    print()

    register_usb_hardware()
    register_network_interfaces()
    register_docker_containers()
    register_docker_bridge_networks()

    print()
    print("✅ Self-registration complete")

if __name__ == '__main__':
    main()

