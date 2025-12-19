#!/usr/bin/env python3
"""
NetPet Remote Health Check - Lightweight remote monitoring
Runs on Potato, checks Pi Zero and Scout remotely via SSH
Much lighter than having each device monitor itself

Usage: Called by netpet-health.service or scheduler
"""
import subprocess
import json
import os
from datetime import datetime
from typing import Dict, Optional

# Remote devices to check (from Potato)
REMOTE_DEVICES = {
    "pizero": {
        "name": "Pi Zero",
        "ip": "192.168.1.83",
        "user": "phenomenaut",
        "password": "0pH@n1m",
        "checks": ["uptime", "memory", "dns", "docker"]
    },
    "scout": {
        "name": "Scout",
        "ip": "192.168.1.201",
        "user": "root",
        "password": "0pH@n1m",
        "checks": ["uptime", "memory", "keepalived"]
    }
}

HEALTH_FILE = "/opt/netpet/data/remote_health.json"

def ssh_cmd(device: dict, cmd: str, timeout: int = 10) -> Optional[str]:
    """Run command on remote device via SSH"""
    try:
        result = subprocess.run(
            ["sshpass", "-p", device["password"], "ssh", 
             "-o", "StrictHostKeyChecking=no",
             "-o", f"ConnectTimeout={timeout}",
             f"{device['user']}@{device['ip']}", cmd],
            capture_output=True, text=True, timeout=timeout+5
        )
        return result.stdout.strip() if result.returncode == 0 else None
    except Exception as e:
        return None

def check_uptime(device: dict) -> dict:
    """Check device uptime and load"""
    output = ssh_cmd(device, "cat /proc/loadavg && uptime -p")
    if not output:
        return {"status": "offline", "load": None}
    
    lines = output.split('\n')
    load = float(lines[0].split()[0]) if lines else 0
    uptime_str = lines[1] if len(lines) > 1 else "unknown"
    
    # Single-core device (Pi Zero) should be < 2, multi-core < 4
    status = "ok" if load < 2 else "warning" if load < 5 else "critical"
    return {"status": status, "load": load, "uptime": uptime_str}

def check_memory(device: dict) -> dict:
    """Check memory usage"""
    output = ssh_cmd(device, "free -m | grep Mem")
    if not output:
        return {"status": "offline", "percent": None}
    
    parts = output.split()
    total = int(parts[1])
    used = int(parts[2])
    percent = (used / total) * 100
    
    status = "ok" if percent < 80 else "warning" if percent < 95 else "critical"
    return {"status": status, "percent": round(percent, 1), "used_mb": used, "total_mb": total}

def check_dns(device: dict) -> dict:
    """Check if DNS is working (Pi-hole)"""
    output = ssh_cmd(device, "dig @127.0.0.1 google.com +short +time=2 | head -1", timeout=5)
    if output and "." in output:  # Got an IP
        return {"status": "ok", "response": output}
    return {"status": "critical", "response": None}

def check_docker(device: dict) -> dict:
    """Check if Docker containers are healthy"""
    output = ssh_cmd(device, "docker ps --format '{{.Names}}:{{.Status}}' 2>/dev/null")
    if not output:
        return {"status": "warning", "containers": []}
    
    containers = []
    all_healthy = True
    for line in output.split('\n'):
        if ':' in line:
            name, status = line.split(':', 1)
            healthy = "healthy" in status.lower() or "up" in status.lower()
            containers.append({"name": name, "healthy": healthy})
            if not healthy:
                all_healthy = False
    
    return {"status": "ok" if all_healthy else "warning", "containers": containers}

def check_keepalived(device: dict) -> dict:
    """Check keepalived status"""
    output = ssh_cmd(device, "systemctl is-active keepalived 2>/dev/null")
    is_active = output == "active" if output else False
    return {"status": "ok" if is_active else "warning", "active": is_active}

def run_health_checks() -> Dict:
    """Run all health checks on remote devices"""
    results = {
        "timestamp": datetime.now().isoformat(),
        "devices": {}
    }
    
    check_functions = {
        "uptime": check_uptime,
        "memory": check_memory,
        "dns": check_dns,
        "docker": check_docker,
        "keepalived": check_keepalived
    }
    
    for dev_id, device in REMOTE_DEVICES.items():
        device_results = {"name": device["name"], "checks": {}}
        
        for check_name in device.get("checks", []):
            if check_name in check_functions:
                device_results["checks"][check_name] = check_functions[check_name](device)
        
        # Overall status
        statuses = [c.get("status", "unknown") for c in device_results["checks"].values()]
        if "critical" in statuses:
            device_results["overall"] = "critical"
        elif "warning" in statuses:
            device_results["overall"] = "warning"
        elif "offline" in statuses:
            device_results["overall"] = "offline"
        else:
            device_results["overall"] = "ok"
        
        results["devices"][dev_id] = device_results
    
    return results

def save_results(results: Dict):
    """Save results to file"""
    os.makedirs(os.path.dirname(HEALTH_FILE), exist_ok=True)
    with open(HEALTH_FILE, 'w') as f:
        json.dump(results, f, indent=2)

def format_for_telegram(results: Dict) -> str:
    """Format results for Telegram display"""
    lines = ["🏥 REMOTE HEALTH CHECK\n"]
    
    for dev_id, data in results.get("devices", {}).items():
        icon = {"ok": "🟢", "warning": "🟡", "critical": "🔴", "offline": "⚫"}.get(data["overall"], "❓")
        lines.append(f"{icon} {data['name']}")
        
        for check_name, check_data in data.get("checks", {}).items():
            status = check_data.get("status", "?")
            if check_name == "uptime" and check_data.get("load"):
                lines.append(f"   Load: {check_data['load']}")
            elif check_name == "memory" and check_data.get("percent"):
                lines.append(f"   Mem: {check_data['percent']}%")
    
    return "\n".join(lines)

if __name__ == "__main__":
    import sys
    results = run_health_checks()
    save_results(results)
    
    if "--telegram" in sys.argv:
        print(format_for_telegram(results))
    else:
        print(json.dumps(results, indent=2))

