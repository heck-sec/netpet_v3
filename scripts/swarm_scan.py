#!/usr/bin/env python3
"""
NetPet Swarm Scanner - Coordinate scans across multiple devices
Pi Zero does WiFi/BLE scans, Potato does network scans, Scout does RF

Usage: /scan swarm [wifi|ble|all]
"""
import subprocess
import json
from typing import Callable, List, Dict

# Swarm devices and their capabilities
SWARM = {
    "potato": {
        "name": "Potato",
        "ip": "localhost",  # When running on Potato
        "user": "root",
        "capabilities": ["network", "wifi", "ble", "dhcp"],
        "ssh_cmd": None  # Local
    },
    "pizero": {
        "name": "Pi Zero",
        "ip": "192.168.1.83",
        "user": "phenomenaut",
        "password": "0pH@n1m",
        "capabilities": ["wifi", "ble"],
        "ssh_cmd": "sshpass -p '0pH@n1m' ssh -o StrictHostKeyChecking=no phenomenaut@192.168.1.83"
    },
    "scout": {
        "name": "Scout",
        "ip": "192.168.1.201",
        "user": "root",
        "password": "0pH@n1m",
        "capabilities": ["network", "rf", "zigbee"],
        "ssh_cmd": "sshpass -p '0pH@n1m' ssh -o StrictHostKeyChecking=no root@192.168.1.201"
    }
}

def ssh_run(device: dict, cmd: str, timeout: int = 30) -> str:
    """Run command on remote device"""
    if device.get("ssh_cmd"):
        full_cmd = f"{device['ssh_cmd']} '{cmd}'"
    else:
        full_cmd = cmd
    
    try:
        result = subprocess.run(
            full_cmd, shell=True, capture_output=True, 
            text=True, timeout=timeout
        )
        return result.stdout.strip()
    except Exception as e:
        return f"Error: {e}"

def swarm_wifi_scan(send_msg: Callable) -> Dict:
    """Trigger WiFi scan on all capable devices"""
    results = {}
    
    for dev_id, device in SWARM.items():
        if "wifi" in device.get("capabilities", []):
            send_msg(f"📡 {device['name']}: Scanning WiFi...")
            
            # Run a quick iwlist scan
            if dev_id == "potato":
                output = ssh_run(device, "iwlist wlan0 scan 2>/dev/null | grep -E 'ESSID|Quality' | head -20")
            else:
                output = ssh_run(device, "sudo iwlist wlan0 scan 2>/dev/null | grep -E 'ESSID|Quality' | head -20")
            
            results[dev_id] = output or "No results"
    
    return results

def swarm_ble_scan(send_msg: Callable) -> Dict:
    """Trigger BLE scan on all capable devices"""
    results = {}
    
    for dev_id, device in SWARM.items():
        if "ble" in device.get("capabilities", []):
            send_msg(f"📶 {device['name']}: Scanning BLE...")
            
            # Quick BLE scan with timeout
            if dev_id == "potato":
                output = ssh_run(device, "timeout 5 hcitool lescan --passive 2>/dev/null | head -10")
            else:
                output = ssh_run(device, "sudo timeout 5 hcitool lescan --passive 2>/dev/null | head -10")
            
            results[dev_id] = output or "No BLE devices found"
    
    return results

def handle_swarm_scan(args: List[str], send_msg: Callable):
    """Handle /scan swarm command"""
    scan_type = args[0].lower() if args else "all"
    
    send_msg("🐝 SWARM SCAN INITIATED\n")
    
    if scan_type in ("wifi", "all"):
        results = swarm_wifi_scan(send_msg)
        send_msg("\n📡 WiFi Results:")
        for dev, output in results.items():
            send_msg(f"{SWARM[dev]['name']}:\n{output[:500]}")
    
    if scan_type in ("ble", "all"):
        results = swarm_ble_scan(send_msg)
        send_msg("\n📶 BLE Results:")
        for dev, output in results.items():
            send_msg(f"{SWARM[dev]['name']}:\n{output[:500]}")
    
    send_msg("\n✅ Swarm scan complete")

def show_swarm_status(send_msg: Callable):
    """Show status of all swarm devices"""
    lines = ["🐝 SWARM STATUS\n"]
    
    for dev_id, device in SWARM.items():
        # Ping check
        if device.get("ssh_cmd"):
            result = subprocess.run(
                f"ping -c 1 -W 1 {device['ip']} >/dev/null 2>&1",
                shell=True
            )
            status = "🟢 Online" if result.returncode == 0 else "🔴 Offline"
        else:
            status = "🟢 Local"
        
        caps = ", ".join(device.get("capabilities", []))
        lines.append(f"{status} {device['name']}: {caps}")
    
    send_msg("\n".join(lines))

if __name__ == "__main__":
    def test_send(msg):
        print(msg)
    
    show_swarm_status(test_send)

