#!/usr/bin/env python3
"""
Scout Capture Suite - Unified capture for all protocols
Runs on Scout (recon device) and forwards interesting data to Commander

Capabilities:
- WiFi: Scan APs and clients
- BLE: Scan nearby devices
- RF: Listen on 315/433/915 MHz
- Zigbee: Monitor via CC2531

Usage:
  python3 scout_capture.py --wifi          # WiFi scan only
  python3 scout_capture.py --ble           # BLE scan only
  python3 scout_capture.py --rf 315        # RF listen at 315 MHz
  python3 scout_capture.py --all           # All protocols
  python3 scout_capture.py --status        # Show capabilities
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# Output paths
OUTPUT_DIR = Path("/opt/netpet/captures")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")

def wifi_scan(interface: str = "wlx000ca110610a", duration: int = 10) -> list:
    """Scan WiFi networks and clients"""
    log(f"📡 WiFi scan on {interface}...")
    try:
        result = subprocess.run(
            ["iw", "dev", interface, "scan"],
            capture_output=True, text=True, timeout=duration + 5
        )
        networks = []
        current = {}
        for line in result.stdout.split('\n'):
            if 'BSS ' in line and '(' in line:
                if current:
                    networks.append(current)
                bssid = line.split('BSS ')[1].split('(')[0].strip()
                current = {'bssid': bssid, 'ssid': '', 'signal': 0, 'channel': 0}
            elif 'SSID:' in line:
                current['ssid'] = line.split('SSID:')[1].strip()
            elif 'signal:' in line:
                try:
                    current['signal'] = float(line.split('signal:')[1].split()[0])
                except:
                    pass
            elif 'DS Parameter set: channel' in line:
                try:
                    current['channel'] = int(line.split('channel')[1].strip())
                except:
                    pass
        if current:
            networks.append(current)
        log(f"✅ Found {len(networks)} networks")
        return networks
    except Exception as e:
        log(f"❌ WiFi scan error: {e}")
        return []

def ble_scan(duration: int = 5) -> list:
    """Scan BLE devices"""
    log(f"📶 BLE scan for {duration}s...")
    try:
        # Use bluetoothctl for more reliable scanning
        result = subprocess.run(
            ["timeout", str(duration), "bluetoothctl", "scan", "on"],
            capture_output=True, text=True
        )
        # Parse devices from bluetoothctl output
        devices = []
        for line in result.stdout.split('\n'):
            if 'Device' in line and ':' in line:
                parts = line.split()
                for i, p in enumerate(parts):
                    if ':' in p and len(p) == 17:  # MAC address
                        mac = p
                        name = ' '.join(parts[i+1:]) if i+1 < len(parts) else 'Unknown'
                        devices.append({'mac': mac, 'name': name})
                        break
        log(f"✅ Found {len(devices)} BLE devices")
        return devices
    except Exception as e:
        log(f"❌ BLE scan error: {e}")
        return []

def rf_listen(freq_mhz: int = 315, duration: int = 10) -> list:
    """Listen for RF signals using YARD Stick One"""
    log(f"📻 RF listen at {freq_mhz} MHz for {duration}s...")
    try:
        from rflib import RfCat
        d = RfCat()
        d.setFreq(freq_mhz * 1000000)
        d.setMdmModulation(0)  # ASK/OOK
        d.setMdmDRate(4800)
        
        signals = []
        start = time.time()
        while time.time() - start < duration:
            try:
                data, ts = d.RFrecv(timeout=1000)
                if data:
                    signals.append({
                        'freq': freq_mhz,
                        'data': data.hex()[:100],
                        'timestamp': datetime.now().isoformat()
                    })
            except:
                pass
        d.cleanup()
        log(f"✅ Captured {len(signals)} RF signals")
        return signals
    except Exception as e:
        log(f"❌ RF error: {e}")
        return []

def show_status():
    """Show capture capabilities"""
    print("\n🔍 SCOUT CAPTURE CAPABILITIES\n")
    
    # WiFi
    result = subprocess.run(["iw", "dev"], capture_output=True, text=True)
    wifi_count = result.stdout.count("Interface")
    print(f"📡 WiFi: {wifi_count} adapters")
    
    # BLE
    result = subprocess.run(["hciconfig"], capture_output=True, text=True)
    ble_up = "UP RUNNING" in result.stdout
    print(f"📶 BLE: {'✅ Ready' if ble_up else '❌ Down'}")
    
    # RF
    result = subprocess.run(["lsusb"], capture_output=True, text=True)
    rf_ready = "1d50:605b" in result.stdout
    print(f"📻 RF (YS1): {'✅ Connected' if rf_ready else '❌ Not found'}")
    
    # Zigbee
    zigbee_ready = "0451:16ae" in result.stdout
    print(f"🔗 Zigbee: {'✅ Connected' if zigbee_ready else '❌ Not found'}")
    print()

def main():
    parser = argparse.ArgumentParser(description="Scout Capture Suite")
    parser.add_argument("--wifi", action="store_true", help="WiFi scan")
    parser.add_argument("--ble", action="store_true", help="BLE scan")
    parser.add_argument("--rf", type=int, metavar="MHZ", help="RF listen (315/433/915)")
    parser.add_argument("--all", action="store_true", help="All protocols")
    parser.add_argument("--status", action="store_true", help="Show capabilities")
    parser.add_argument("--duration", type=int, default=10, help="Scan duration")
    args = parser.parse_args()
    
    if args.status:
        show_status()
        return
    
    results = {'timestamp': datetime.now().isoformat(), 'captures': {}}
    
    if args.wifi or args.all:
        results['captures']['wifi'] = wifi_scan(duration=args.duration)
    if args.ble or args.all:
        results['captures']['ble'] = ble_scan(duration=args.duration)
    if args.rf:
        results['captures']['rf'] = rf_listen(args.rf, args.duration)
    elif args.all:
        results['captures']['rf'] = rf_listen(315, args.duration)
    
    # Save results
    outfile = OUTPUT_DIR / f"capture_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(outfile, 'w') as f:
        json.dump(results, f, indent=2)
    log(f"💾 Saved to {outfile}")
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    main()

