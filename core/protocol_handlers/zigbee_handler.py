#!/usr/bin/env python3
"""
Zigbee Protocol Handler
Handles Zigbee scanning, sniffing, and analysis using CC2531 dongle

Hardware: HiLetgo CC2531 USB Dongle
Tools: zbdump, zbstumbler (KillerBee), or Wireshark with zigbee dissector
"""

import subprocess
import re
import sqlite3
from typing import List, Dict, Optional
from datetime import datetime
from pathlib import Path


class ZigbeeHandler:
    """Handles Zigbee protocol operations using CC2531"""
    
    # CC2531 USB identifiers
    VENDOR_ID = "0451"
    PRODUCT_ID = "16ae"
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.captures_dir = Path("/opt/netpet/captures")
        self.captures_dir.mkdir(parents=True, exist_ok=True)
        self.device_path = self._detect_device()
    
    def _detect_device(self) -> Optional[str]:
        """Detect CC2531 dongle"""
        try:
            # Check lsusb for CC2531
            result = subprocess.run(
                ["lsusb", "-d", f"{self.VENDOR_ID}:{self.PRODUCT_ID}"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                return f"{self.VENDOR_ID}:{self.PRODUCT_ID}"
            return None
        except Exception:
            return None
    
    def check_available(self) -> Dict:
        """Check if Zigbee hardware is available"""
        available = self.device_path is not None
        
        # Check for KillerBee tools
        tools = {}
        for tool in ['zbdump', 'zbstumbler', 'zbwireshark', 'zbid']:
            try:
                result = subprocess.run(
                    ["which", tool], capture_output=True, timeout=5
                )
                tools[tool] = result.returncode == 0
            except:
                tools[tool] = False
        
        return {
            "available": available,
            "device": self.device_path,
            "device_name": "CC2531 USB Dongle" if available else None,
            "tools": tools,
            "tools_installed": any(tools.values())
        }
    
    def scan(self, duration: int = 10, channel: int = None) -> List[Dict]:
        """
        Scan for Zigbee devices using zbstumbler

        Args:
            duration: Scan duration in seconds (zbstumbler runs until killed)
            channel: Specific channel (11-26) or None for channel 15

        Returns:
            List of discovered devices
        """
        if not self.device_path:
            return [{"error": "CC2531 not detected"}]

        import signal
        import time

        devices = []
        output_lines = []

        # Default to channel 15 (common Zigbee channel)
        ch = str(channel) if channel else "15"

        try:
            # zbstumbler doesn't have a duration flag - it runs until killed
            # We need to use Popen and kill after duration
            cmd = ["zbstumbler", "-v", "-c", ch]

            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True
            )

            start_time = time.time()

            # Read output until duration expires
            while time.time() - start_time < duration:
                # Non-blocking read with small timeout
                try:
                    import select
                    ready, _, _ = select.select([proc.stdout], [], [], 0.5)
                    if ready:
                        line = proc.stdout.readline()
                        if line:
                            output_lines.append(line.strip())
                except:
                    time.sleep(0.5)

                # Check if process died
                if proc.poll() is not None:
                    break

            # Kill the process after duration
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except:
                proc.kill()

            # Parse all collected output
            full_output = '\n'.join(output_lines)
            devices = self._parse_zbstumbler(full_output)

            # If no devices but scan ran, return scan info
            if not devices:
                return [{
                    "status": "scan_complete",
                    "channel": ch,
                    "duration": duration,
                    "devices_found": 0,
                    "note": "No Zigbee devices detected on channel " + ch,
                    "raw_output": full_output[:500] if full_output else "No output"
                }]

        except FileNotFoundError:
            return [{
                "error": "KillerBee tools not installed",
                "install": "pip install killerbee (from GitHub source)",
                "note": "CC2531 detected but needs KillerBee for scanning"
            }]
        except Exception as e:
            return [{"error": str(e), "traceback": True}]

        # Register discovered devices
        for device in devices:
            self._register_device(device)

        return devices

    def _parse_zbstumbler(self, output: str) -> List[Dict]:
        """Parse zbstumbler output for Zigbee networks"""
        devices = []

        # zbstumbler output format varies, look for network info
        # Example: "Found PAN 0x1234 on channel 15"
        # Or coordinator info

        for line in output.split('\n'):
            line = line.strip()
            if not line:
                continue

            # Look for PAN ID mentions
            if 'PAN' in line.upper() or 'found' in line.lower():
                device = {
                    "raw": line,
                    "protocol": "zigbee",
                    "source": "zbstumbler"
                }

                # Try to extract PAN ID
                import re
                pan_match = re.search(r'PAN\s*[:\s]?\s*(0x[0-9a-fA-F]+|\d+)', line, re.I)
                if pan_match:
                    device['pan_id'] = pan_match.group(1)

                # Try to extract channel
                ch_match = re.search(r'channel\s*[:\s]?\s*(\d+)', line, re.I)
                if ch_match:
                    device['channel'] = int(ch_match.group(1))

                devices.append(device)

            # Look for coordinator/device addresses
            elif 'Extended' in line or 'address' in line.lower():
                addr_match = re.search(r'([0-9a-fA-F]{16})', line)
                if addr_match:
                    devices.append({
                        "address": addr_match.group(1),
                        "raw": line,
                        "protocol": "zigbee",
                        "source": "zbstumbler"
                    })

        return devices
    
    def sniff(self, duration: int = 60, channel: int = 15,
              output_file: Optional[str] = None) -> Dict:
        """
        Capture Zigbee packets
        
        Args:
            duration: Capture duration in seconds
            channel: Zigbee channel (11-26, default 15)
            output_file: Path to save pcap
        
        Returns:
            Capture metadata
        """
        if not self.device_path:
            return {"status": "error", "error": "CC2531 not detected"}
        
        if not output_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = str(self.captures_dir / f"zigbee_{timestamp}_ch{channel}.pcap")
        
        try:
            # Use zbdump for packet capture
            cmd = ["zbdump", "-c", str(channel), "-w", output_file]
            subprocess.run(
                cmd, capture_output=True, text=True, timeout=duration + 5
            )
            
            import os
            file_size = os.path.getsize(output_file) if os.path.exists(output_file) else 0
            
            return {
                "status": "complete",
                "file_path": output_file,
                "file_size_bytes": file_size,
                "channel": channel,
                "duration_seconds": duration
            }
        except FileNotFoundError:
            return {"status": "error", "error": "zbdump not installed (pip install killerbee)"}
        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _register_device(self, device: Dict) -> Optional[int]:
        """Register discovered Zigbee device in database"""
        try:
            conn = sqlite3.connect(self.db_path)

            # Generate a pseudo-MAC from PAN ID or address for tracking
            identifier = device.get('pan_id') or device.get('address') or device.get('raw', '')[:16]

            cursor = conn.execute("""
                INSERT OR IGNORE INTO devices (mac, first_seen, last_seen, vendor, hostname)
                VALUES (?, datetime('now'), datetime('now'), 'Zigbee Device', ?)
            """, (f"ZB:{identifier}", device.get('name', 'Unknown Zigbee')))

            conn.commit()
            device_id = cursor.lastrowid
            conn.close()
            return device_id
        except Exception as e:
            print(f"Error registering Zigbee device: {e}")
            return None

    def get_channels(self) -> List[int]:
        """Return valid Zigbee channels (11-26)"""
        return list(range(11, 27))


# CLI testing
if __name__ == "__main__":
    handler = ZigbeeHandler()
    status = handler.check_available()
    print(f"Zigbee Status: {status}")

