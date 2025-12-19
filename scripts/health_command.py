"""
NetPet /health command
"""
import os
import time
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

def handle_health_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /health command - Show system health (CPU, RAM, disk, uptime)"""
    import subprocess
    import os

    try:
        # Get system stats
        # CPU load
        load1, load5, load15 = os.getloadavg()

        # Memory
        mem_result = subprocess.run(['free', '-m'], capture_output=True, text=True, timeout=5)
        mem_lines = mem_result.stdout.strip().split('\n')
        if len(mem_lines) > 1:
            mem_parts = mem_lines[1].split()
            mem_total = int(mem_parts[1])
            mem_used = int(mem_parts[2])
            mem_pct = round(mem_used / mem_total * 100)
        else:
            mem_total, mem_used, mem_pct = 0, 0, 0

        # Disk
        disk_result = subprocess.run(['df', '-h', '/'], capture_output=True, text=True, timeout=5)
        disk_lines = disk_result.stdout.strip().split('\n')
        if len(disk_lines) > 1:
            disk_parts = disk_lines[1].split()
            disk_total = disk_parts[1]
            disk_used = disk_parts[2]
            disk_pct = disk_parts[4]
        else:
            disk_total, disk_used, disk_pct = "?", "?", "?"

        # Uptime
        uptime_result = subprocess.run(['uptime', '-p'], capture_output=True, text=True, timeout=5)
        uptime = uptime_result.stdout.strip().replace('up ', '')

        # Temperature (ARM specific)
        temp = "N/A"
        try:
            with open('/sys/class/thermal/thermal_zone0/temp', 'r') as f:
                temp_raw = int(f.read().strip())
                temp = f"{temp_raw / 1000:.1f}°C"
        except:
            pass

        # Docker containers
        docker_result = subprocess.run(['docker', 'ps', '--format', '{{.Names}}'],
                                       capture_output=True, text=True, timeout=5)
        containers = docker_result.stdout.strip().split('\n') if docker_result.stdout.strip() else []
        containers = [c for c in containers if c]  # Filter empty

        # NetPet services
        services = []
        for svc in ['netpet-telegram', 'netpet_monitor']:
            svc_result = subprocess.run(['systemctl', 'is-active', svc],
                                       capture_output=True, text=True, timeout=5)
            status = "✅" if svc_result.stdout.strip() == 'active' else "❌"
            services.append(f"{status} {svc}")

        # Pi Zero status (ping via Tailscale)
        pi_status = "❌ Offline"
        try:
            ping_result = subprocess.run(['ping', '-c', '1', '-W', '2', '100.117.227.81'],
                                        capture_output=True, timeout=5)
            if ping_result.returncode == 0:
                pi_status = "✅ Online"
        except:
            pass

        msg = "<b>🏥 System Health</b>\n\n"
        msg += f"<b>🖥️ Potato (Le Potato)</b>\n"
        msg += f"   CPU: {load1:.2f} / {load5:.2f} / {load15:.2f}\n"
        msg += f"   RAM: {mem_used}MB / {mem_total}MB ({mem_pct}%)\n"
        msg += f"   Disk: {disk_used} / {disk_total} ({disk_pct})\n"
        msg += f"   Temp: {temp}\n"
        msg += f"   Uptime: {uptime}\n\n"

        msg += f"<b>🐳 Docker Containers ({len(containers)})</b>\n"
        for c in containers[:5]:
            msg += f"   ✅ {c}\n"
        if len(containers) > 5:
            msg += f"   ... and {len(containers) - 5} more\n"
        msg += "\n"

        msg += f"<b>⚙️ Services</b>\n"
        for svc in services:
            msg += f"   {svc}\n"
        msg += "\n"

        msg += f"<b>🔭 Pi Zero</b>: {pi_status}\n\n"

        # DNS Health
        try:
            from core.dns_health import get_dns_health, format_dns_health
            dns_status = get_dns_health()
            msg += format_dns_health(dns_status)
        except Exception as dns_err:
            msg += f"⚠️ DNS check failed: {dns_err}\n"

        send_msg(msg)

    except Exception as e:
        send_msg(f"❌ Health check error: {e}")


