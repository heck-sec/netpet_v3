#!/usr/bin/env python3
"""
NetPet Capture Command - Packet capture and traffic analysis for AI
/capture - Quick tcpdump/tshark analysis sent to Oracle
"""
import subprocess
import logging
import re
import json
from datetime import datetime
from typing import Callable, Optional
from pathlib import Path

logger = logging.getLogger('netpet.capture')

CAPTURE_DIR = Path("/opt/netpet/data/captures")
CAPTURE_DIR.mkdir(parents=True, exist_ok=True)

def get_default_interface() -> str:
    """Get default network interface"""
    try:
        result = subprocess.run(['ip', 'route', 'show', 'default'], capture_output=True, text=True)
        match = re.search(r'dev (\S+)', result.stdout)
        return match.group(1) if match else 'end0'
    except:
        return 'end0'

def quick_capture(interface: str = None, duration: int = 10, filter_expr: str = None) -> str:
    """Run a quick tcpdump capture and return summary"""
    iface = interface or get_default_interface()
    
    cmd = ['timeout', str(duration), 'tcpdump', '-i', iface, '-c', '100', '-nn', '-q']
    if filter_expr:
        cmd.extend(filter_expr.split())
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 5)
        return result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        return "Capture timed out"
    except Exception as e:
        return f"Capture error: {e}"

def analyze_capture(capture_output: str) -> dict:
    """Parse capture output into structured summary"""
    lines = capture_output.strip().split('\n')
    
    summary = {
        'packet_count': 0,
        'protocols': {},
        'src_ips': {},
        'dst_ips': {},
        'ports': {},
        'raw_sample': []
    }
    
    for line in lines:
        if not line.strip() or 'packets captured' in line or 'packets received' in line:
            continue
        
        summary['packet_count'] += 1
        
        # Parse IP addresses and ports
        ip_match = re.search(r'(\d+\.\d+\.\d+\.\d+)\.?(\d+)? > (\d+\.\d+\.\d+\.\d+)\.?(\d+)?', line)
        if ip_match:
            src_ip = ip_match.group(1)
            dst_ip = ip_match.group(3)
            src_port = ip_match.group(2)
            dst_port = ip_match.group(4)
            
            summary['src_ips'][src_ip] = summary['src_ips'].get(src_ip, 0) + 1
            summary['dst_ips'][dst_ip] = summary['dst_ips'].get(dst_ip, 0) + 1
            
            if dst_port:
                summary['ports'][dst_port] = summary['ports'].get(dst_port, 0) + 1
        
        # Protocol detection
        for proto in ['TCP', 'UDP', 'ICMP', 'ARP', 'DNS']:
            if proto.lower() in line.lower():
                summary['protocols'][proto] = summary['protocols'].get(proto, 0) + 1
        
        # Keep sample of raw packets
        if len(summary['raw_sample']) < 10:
            summary['raw_sample'].append(line[:200])
    
    return summary

def format_capture_for_ai(summary: dict) -> str:
    """Format capture summary for AI analysis"""
    output = f"PACKET CAPTURE ANALYSIS ({summary['packet_count']} packets)\n\n"
    
    if summary['protocols']:
        output += "PROTOCOLS:\n"
        for proto, count in sorted(summary['protocols'].items(), key=lambda x: -x[1]):
            output += f"- {proto}: {count}\n"
    
    if summary['src_ips']:
        output += "\nTOP SOURCE IPs:\n"
        for ip, count in sorted(summary['src_ips'].items(), key=lambda x: -x[1])[:5]:
            output += f"- {ip}: {count} packets\n"
    
    if summary['dst_ips']:
        output += "\nTOP DESTINATION IPs:\n"
        for ip, count in sorted(summary['dst_ips'].items(), key=lambda x: -x[1])[:5]:
            output += f"- {ip}: {count} packets\n"
    
    if summary['ports']:
        output += "\nTOP PORTS:\n"
        for port, count in sorted(summary['ports'].items(), key=lambda x: -x[1])[:5]:
            output += f"- :{port}: {count} packets\n"
    
    if summary['raw_sample']:
        output += "\nSAMPLE PACKETS:\n"
        for line in summary['raw_sample'][:5]:
            output += f"- {line}\n"
    
    return output

def handle_capture(send_msg: Callable, args: str):
    """Handle /capture command
    Usage:
        /capture              - Quick 10s capture on default interface
        /capture 30           - 30 second capture
        /capture host 1.2.3.4 - Filter by host
        /capture port 443     - Filter by port
        /capture <uid>        - Capture traffic for specific device
    """
    parts = args.strip().split() if args.strip() else []
    
    duration = 10
    filter_expr = None
    interface = None
    
    # Parse arguments
    if parts:
        if parts[0].isdigit():
            duration = min(int(parts[0]), 60)  # Max 60 seconds
            parts = parts[1:]
        
        if parts:
            # Build tcpdump filter
            if parts[0] == 'host' and len(parts) > 1:
                filter_expr = f"host {parts[1]}"
            elif parts[0] == 'port' and len(parts) > 1:
                filter_expr = f"port {parts[1]}"
            elif re.match(r'^[0-9a-fA-F]{4}$', parts[0]):
                # Device UID - lookup IP
                send_msg(f"🔍 Looking up device {parts[0]}...")
                # TODO: lookup device IP from UID
    
    send_msg(f"📡 Capturing traffic for {duration}s...")
    
    raw_output = quick_capture(interface, duration, filter_expr)
    summary = analyze_capture(raw_output)
    
    if summary['packet_count'] == 0:
        send_msg("📡 No packets captured (network may be quiet)")
        return
    
    # Format for display
    formatted = format_capture_for_ai(summary)
    send_msg(f"📡 Capture Complete\n\n{formatted}")
    
    # Store for /analyze to use
    capture_file = CAPTURE_DIR / f"last_capture.json"
    with open(capture_file, 'w') as f:
        json.dump({'summary': summary, 'formatted': formatted, 'timestamp': datetime.now().isoformat()}, f)
    
    send_msg("💡 Use /analyze capture to send this to Oracle for AI analysis")


def handle_capture_command(args: list, send_msg: Callable, get_db: Callable):
    """Wrapper for handle_capture with standard signature"""
    args_str = ' '.join(args) if args else ''
    handle_capture(send_msg, args_str)
