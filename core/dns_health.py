#!/usr/bin/env python3
"""
NetPet DNS Health Monitor
Auto-fallback DNS when Pi-hole is down
"""

import subprocess
import socket
import os
import logging
from typing import Dict, List, Tuple, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# DNS servers in priority order
PRIMARY_DNS = "192.168.1.83"  # Pi-hole
FALLBACK_DNS = ["1.1.1.1", "8.8.8.8", "9.9.9.9"]
LOCAL_ROUTER = "192.168.1.1"

RESOLV_CONF = "/etc/resolv.conf"


def check_dns_server(server: str, timeout: float = 2.0) -> Tuple[bool, float]:
    """
    Check if a DNS server is responding.
    Returns (is_alive, response_time_ms)
    """
    try:
        start = datetime.now()
        # Try to resolve a known domain
        result = subprocess.run(
            ['nslookup', 'google.com', server],
            capture_output=True, text=True, timeout=timeout
        )
        elapsed = (datetime.now() - start).total_seconds() * 1000
        
        if result.returncode == 0 and 'Address' in result.stdout:
            return True, round(elapsed, 1)
        return False, 0
    except subprocess.TimeoutExpired:
        return False, 0
    except Exception as e:
        logger.error(f"DNS check error for {server}: {e}")
        return False, 0


def get_current_dns() -> List[str]:
    """Get current DNS servers from resolv.conf"""
    try:
        with open(RESOLV_CONF, 'r') as f:
            lines = f.readlines()
        return [line.split()[1] for line in lines if line.startswith('nameserver')]
    except Exception as e:
        logger.error(f"Failed to read resolv.conf: {e}")
        return []


def set_dns_servers(servers: List[str]) -> bool:
    """Set DNS servers in resolv.conf"""
    try:
        # Remove immutable flag if set
        subprocess.run(['chattr', '-i', RESOLV_CONF], capture_output=True)
        
        with open(RESOLV_CONF, 'w') as f:
            for server in servers:
                f.write(f"nameserver {server}\n")
        
        logger.info(f"Set DNS servers: {servers}")
        return True
    except Exception as e:
        logger.error(f"Failed to set DNS: {e}")
        return False


def get_dns_health() -> Dict:
    """
    Check DNS health and auto-fix if needed.
    Returns health status dict.
    """
    current_dns = get_current_dns()
    status = {
        'current_dns': current_dns,
        'pihole_status': 'unknown',
        'pihole_latency': 0,
        'active_dns': None,
        'fallback_active': False,
        'checked_at': datetime.now().isoformat()
    }
    
    # Check Pi-hole
    pihole_ok, pihole_latency = check_dns_server(PRIMARY_DNS)
    status['pihole_status'] = 'online' if pihole_ok else 'offline'
    status['pihole_latency'] = pihole_latency
    
    if pihole_ok:
        status['active_dns'] = PRIMARY_DNS
        # If not using Pi-hole, switch back
        if PRIMARY_DNS not in current_dns:
            logger.info("Pi-hole back online, switching DNS")
            set_dns_servers([PRIMARY_DNS, FALLBACK_DNS[0]])
    else:
        # Pi-hole down, find working fallback
        status['fallback_active'] = True
        for fallback in FALLBACK_DNS:
            ok, latency = check_dns_server(fallback)
            if ok:
                status['active_dns'] = fallback
                status['fallback_latency'] = latency
                # Switch to fallback if needed
                if fallback not in current_dns:
                    logger.warning(f"Pi-hole down, switching to {fallback}")
                    set_dns_servers([fallback, FALLBACK_DNS[1] if len(FALLBACK_DNS) > 1 else LOCAL_ROUTER])
                break
        
        if not status['active_dns']:
            status['active_dns'] = 'NONE'
            logger.error("All DNS servers are down!")
    
    return status


def format_dns_health(status: Dict) -> str:
    """Format DNS health for display"""
    pihole_icon = "🟢" if status['pihole_status'] == 'online' else "🔴"
    
    msg = f"🌐 <b>DNS Health</b>\n"
    msg += f"{pihole_icon} Pi-hole: {status['pihole_status']}"
    if status['pihole_latency']:
        msg += f" ({status['pihole_latency']}ms)"
    msg += "\n"
    
    if status['fallback_active']:
        msg += f"⚠️ Using fallback: {status['active_dns']}\n"
    else:
        msg += f"✅ Active: {status['active_dns']}\n"
    
    return msg


if __name__ == '__main__':
    # CLI test
    status = get_dns_health()
    print(format_dns_health(status))

