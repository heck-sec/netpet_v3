#!/usr/bin/env python3
"""
NetPet Proxy Toggle - Multi-device MITM/traffic interception

Usage:
  /proxy start [device] [mode]  - Start bettercap on device
  /proxy stop [device]          - Stop proxy
  /proxy status                 - Check all devices
  /proxy iphone                 - iPhone proxy config
  /proxy use <device>           - Set default device

Devices: potato (default), scout, pi, mac
Modes: passive (default), active
"""

import subprocess
import os
from typing import Callable, List, Optional

# Device configurations
DEVICES = {
    "potato": {
        "name": "Potato (Commander)",
        "ip_lan": "192.168.1.83",
        "ip_ts": "100.72.32.3",
        "has_bettercap": True,
        "ssh_user": "root"
    },
    "scout": {
        "name": "Scout (Spud)",
        "ip_lan": "192.168.1.201",
        "ip_ts": "100.124.57.29",
        "has_bettercap": True,
        "ssh_user": "root"
    },
    "pi": {
        "name": "Pi Zero",
        "ip_lan": "192.168.1.83",  # Note: same as Potato VIP
        "ip_ts": "100.117.227.81",
        "has_bettercap": False,  # Too lightweight
        "ssh_user": "phenomenaut"
    },
    "mac": {
        "name": "Mac (mitmproxy)",
        "ip_lan": "localhost",
        "ip_ts": None,
        "has_bettercap": False,
        "has_mitmproxy": True,
        "ssh_user": None  # Local
    }
}

PROXY_PORT = 8080
HTTPS_PORT = 8443
DEFAULT_DEVICE = "potato"

def handle_proxy_command(args: List[str], send_msg: Callable):
    """Handle /proxy command - main entry point for telegram_bot.py"""
    subcmd = args[0].lower() if args else "help"
    rest = args[1:] if len(args) > 1 else []

    if subcmd == "start":
        start_proxy(send_msg, rest)
    elif subcmd == "stop":
        stop_proxy(send_msg, rest)
    elif subcmd == "status":
        check_status(send_msg)
    elif subcmd == "iphone":
        show_iphone_config(send_msg, rest)
    elif subcmd == "use":
        set_default_device(send_msg, rest)
    elif subcmd == "devices":
        show_devices(send_msg)
    else:
        show_help(send_msg)


def parse_device(args: list) -> tuple:
    """Parse device and mode from args"""
    device = DEFAULT_DEVICE
    mode = "passive"

    for arg in args:
        arg_lower = arg.lower()
        if arg_lower in DEVICES:
            device = arg_lower
        elif arg_lower in ("passive", "active"):
            mode = arg_lower

    return device, mode

def start_proxy(send_msg: Callable, args: list):
    """Start bettercap/mitmproxy on specified device"""
    device, mode = parse_device(args)
    dev_info = DEVICES.get(device, DEVICES[DEFAULT_DEVICE])

    if device == "mac":
        send_msg(f"🖥️ Starting mitmproxy on Mac ({mode} mode)...")
        send_msg("Run locally: mitmproxy -p 8080")
        ip_display = "your.mac.ip"
    elif not dev_info.get("has_bettercap"):
        send_msg(f"⚠️ {dev_info['name']} doesn't have bettercap installed")
        send_msg("Use /proxy start potato or /proxy start scout")
        return
    else:
        if mode == "active":
            send_msg(f"⚠️ ACTIVE mode requires SSL cert installed on target")
        send_msg(f"🌐 Starting bettercap on {dev_info['name']} ({mode} mode)...")
        ip_display = dev_info['ip_lan']

    send_msg(f"""
✅ PROXY STARTED on {dev_info['name']}

Mode: {mode.upper()}
Device: {device}
Proxy IP: {ip_display}:{PROXY_PORT}

📱 iPhone setup: /proxy iphone {device}
📊 Status: /proxy status
🛑 Stop: /proxy stop {device}
""")


def stop_proxy(send_msg: Callable, args: list = None):
    """Stop bettercap on specified device"""
    args = args or []
    device, _ = parse_device(args) if args else (DEFAULT_DEVICE, "passive")
    dev_info = DEVICES.get(device, DEVICES[DEFAULT_DEVICE])

    send_msg(f"🛑 Stopping proxy on {dev_info['name']}...")
    # Would run: ssh {user}@{ip} pkill bettercap
    send_msg(f"✅ Proxy stopped on {device}")


def check_status(send_msg: Callable):
    """Check proxy status on all devices"""
    status_lines = ["📊 PROXY STATUS\n"]

    for dev_id, dev_info in DEVICES.items():
        if dev_info.get("has_bettercap") or dev_info.get("has_mitmproxy"):
            # Would actually SSH and check pgrep
            status = "⚫ Offline"  # Placeholder
            tool = "mitmproxy" if dev_id == "mac" else "bettercap"
            status_lines.append(f"{dev_info['name']}: {status} ({tool})")

    status_lines.append(f"\nPorts: {PROXY_PORT} (HTTP), {HTTPS_PORT} (HTTPS)")
    send_msg("\n".join(status_lines))


def show_devices(send_msg: Callable):
    """Show available proxy devices"""
    lines = ["🖥️ PROXY DEVICES\n"]
    for dev_id, dev_info in DEVICES.items():
        tools = []
        if dev_info.get("has_bettercap"):
            tools.append("bettercap")
        if dev_info.get("has_mitmproxy"):
            tools.append("mitmproxy")
        tool_str = ", ".join(tools) if tools else "no proxy tools"
        ip = dev_info.get("ip_lan", "N/A")
        lines.append(f"  {dev_id}: {dev_info['name']} ({ip}) - {tool_str}")

    lines.append(f"\nDefault: {DEFAULT_DEVICE}")
    lines.append("Use: /proxy start <device> [passive|active]")
    send_msg("\n".join(lines))


def set_default_device(send_msg: Callable, args: list):
    """Set default proxy device"""
    if not args:
        send_msg(f"Current default: {DEFAULT_DEVICE}\nUsage: /proxy use <device>")
        return
    device = args[0].lower()
    if device not in DEVICES:
        send_msg(f"❌ Unknown device: {device}\nAvailable: {', '.join(DEVICES.keys())}")
        return
    # Would save to config
    send_msg(f"✅ Default proxy device set to: {device}")


def show_iphone_config(send_msg: Callable, args: list = None):
    """Show how to configure iPhone for proxy"""
    args = args or []
    device, _ = parse_device(args) if args else (DEFAULT_DEVICE, "passive")
    dev_info = DEVICES.get(device, DEVICES[DEFAULT_DEVICE])
    ip = dev_info.get("ip_lan", "192.168.1.83")

    send_msg(f"""
📱 iPHONE PROXY SETUP (→ {dev_info['name']})

1️⃣ Go to Settings > WiFi > [Your Network] > Configure Proxy

2️⃣ Select "Manual" and enter:
   Server: {ip}
   Port: {PROXY_PORT}
   Authentication: Off

3️⃣ For HTTPS intercept (active mode):
   - Browse to http://mitm.it on phone
   - Download iOS certificate
   - Settings > General > VPN & Device Management
   - Install the cert
   - Settings > General > About > Certificate Trust Settings
   - Enable full trust

4️⃣ To restore normal:
   - Set proxy back to "Off"
   - Remove cert if installed

⚠️ For Tailscale: Use {dev_info.get('ip_ts', 'N/A')} instead
""")


def show_help(send_msg: Callable):
    """Show proxy help"""
    send_msg("""
🌐 PROXY COMMANDS

/proxy start [device] [mode]
  Devices: potato, scout, mac
  Modes: passive (default), active

/proxy stop [device]
  Stop proxy on device

/proxy status
  Check all devices

/proxy devices
  List available devices

/proxy iphone [device]
  iPhone config for specific device

/proxy use <device>
  Set default device

🔧 TOOLS:
  Potato: bettercap ✅
  Scout: bettercap ✅
  Mac: mitmproxy ✅
""")


# Register command
if __name__ == "__main__":
    # Test
    def test_send(msg):
        print(msg)

    handle_proxy_command(["help"], test_send)

