#!/usr/bin/env python3
"""
Z-Wave Protocol Handler
Handles Z-Wave device discovery and monitoring

Hardware: HomeSeer Z-Wave Plus (QinHeng CH340)
Firmware: Z-Wave 7.23
USB ID: 1a86:55d4
"""

import subprocess
import serial
import sqlite3
from typing import List, Dict, Optional
from datetime import datetime
from pathlib import Path


class ZWaveHandler:
    """Handles Z-Wave protocol operations"""

    # HomeSeer Z-Wave Plus uses QinHeng CH340 chip
    VENDOR_ID = "1a86"
    PRODUCT_ID = "55d4"
    SERIAL_ID_PATTERN = "1a86_USB_Single_Serial"

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.captures_dir = Path("/opt/netpet/captures")
        self.captures_dir.mkdir(parents=True, exist_ok=True)
        self.device_path = self._detect_device()

    def _detect_device(self) -> Optional[str]:
        """Detect Z-Wave USB dongle by serial ID (more reliable)"""
        try:
            # First try by serial ID (most reliable)
            serial_by_id = Path("/dev/serial/by-id")
            if serial_by_id.exists():
                for link in serial_by_id.iterdir():
                    if self.SERIAL_ID_PATTERN in link.name:
                        return str(link.resolve())

            # Fallback: check by USB ID
            result = subprocess.run(
                ["lsusb", "-d", f"{self.VENDOR_ID}:{self.PRODUCT_ID}"],
                capture_output=True, text=True, timeout=5
            )

            if result.returncode == 0 and result.stdout.strip():
                # QinHeng typically shows up as ttyACM*
                for port in ['/dev/ttyACM0', '/dev/ttyACM1', '/dev/ttyUSB0', '/dev/ttyUSB1']:
                    if Path(port).exists():
                        # Verify it's the Z-Wave stick by testing
                        if self._test_port(port):
                            return port
            return None
        except Exception:
            return None

    def _test_port(self, port: str) -> bool:
        """Test if port responds to Z-Wave commands"""
        try:
            ser = serial.Serial(port, 115200, timeout=1)
            ser.write(bytes([0x01, 0x03, 0x00, 0x15, 0xE9]))  # GET_VERSION
            response = ser.read(20)
            ser.close()
            # Z-Wave responds with ACK (0x06) and version string containing "Z-Wave"
            return b'Z-Wave' in response or (len(response) > 5 and response[0] == 0x06)
        except:
            return False
    
    def check_available(self) -> Dict:
        """Check if Z-Wave hardware is available"""
        available = self.device_path is not None
        firmware = None

        # Get firmware version if available
        if available:
            firmware = self._get_firmware_version()

        # Check for Z-Wave tools/libraries
        tools = {}
        for tool in ['zwave-js-server', 'zwavejs2mqtt']:
            try:
                result = subprocess.run(
                    ["which", tool], capture_output=True, timeout=5
                )
                tools[tool] = result.returncode == 0
            except:
                tools[tool] = False

        # Check Python libraries
        try:
            import serial
            tools['pyserial'] = True
        except ImportError:
            tools['pyserial'] = False

        return {
            "available": available,
            "device": self.device_path,
            "device_name": "HomeSeer Z-Wave Plus" if available else None,
            "firmware": firmware,
            "tools": tools,
            "frequency": self.get_frequency("US")
        }

    def _get_firmware_version(self) -> Optional[str]:
        """Get Z-Wave controller firmware version"""
        if not self.device_path:
            return None
        try:
            ser = serial.Serial(self.device_path, 115200, timeout=2)
            ser.write(bytes([0x01, 0x03, 0x00, 0x15, 0xE9]))  # GET_VERSION
            response = ser.read(30)
            ser.close()

            if response and len(response) > 10:
                # Extract version string (starts after header bytes)
                for i in range(len(response) - 7):
                    if response[i:i+6] == b'Z-Wave':
                        # Find the version (e.g., "Z-Wave 7.23")
                        end = response.find(b'\x00', i)
                        if end > i:
                            return response[i:end].decode('ascii', errors='ignore')
            return None
        except:
            return None
    
    def scan(self, timeout: int = 30) -> List[Dict]:
        """
        Query Z-Wave controller for network information

        Gets: firmware, home ID, node list, controller capabilities

        Args:
            timeout: Query timeout in seconds

        Returns:
            List with controller info and any known nodes
        """
        if not self.device_path:
            return [{"error": "Z-Wave stick not detected"}]

        results = []

        try:
            ser = serial.Serial(self.device_path, 115200, timeout=2)

            controller_info = {
                "type": "controller",
                "device": "HomeSeer Z-Wave Plus",
                "port": self.device_path,
                "protocol": "zwave",
                "frequency": self.get_frequency("US")
            }

            # GET_VERSION (0x15)
            ser.write(bytes([0x01, 0x03, 0x00, 0x15, 0xE9]))
            response = ser.read(30)
            if response and len(response) > 10:
                # Extract version string
                for i in range(len(response) - 6):
                    if response[i:i+6] == b'Z-Wave':
                        end = response.find(b'\x00', i)
                        if end > i:
                            controller_info['firmware'] = response[i:end].decode('ascii', errors='ignore')
                            break

            # MEMORY_GET_ID (0x20) - Get Home ID and Node ID
            ser.write(bytes([0x01, 0x03, 0x00, 0x20, 0xDC]))
            response = ser.read(12)
            if response and len(response) >= 9:
                # Response: SOF LEN RES CMD HomeID(4) NodeID
                if response[0] == 0x06:  # ACK
                    response = response[1:]  # Skip ACK
                if len(response) >= 8 and response[0] == 0x01:
                    home_id = response[4:8].hex().upper()
                    node_id = response[8] if len(response) > 8 else 1
                    controller_info['home_id'] = f"0x{home_id}"
                    controller_info['node_id'] = node_id

            # SERIAL_API_GET_INIT_DATA (0x02) - Get node list
            ser.write(bytes([0x01, 0x03, 0x00, 0x02, 0xFE]))
            response = ser.read(50)
            if response and len(response) > 10:
                # Parse node bitmask to find active nodes
                nodes = []
                # Node bitmask starts after header bytes
                if response[0] == 0x06:
                    response = response[1:]
                if len(response) > 7:
                    # Bitmask is 29 bytes representing nodes 1-232
                    bitmask_start = 6
                    for byte_idx in range(min(29, len(response) - bitmask_start)):
                        byte_val = response[bitmask_start + byte_idx] if bitmask_start + byte_idx < len(response) else 0
                        for bit in range(8):
                            if byte_val & (1 << bit):
                                node_num = byte_idx * 8 + bit + 1
                                if node_num <= 232:
                                    nodes.append(node_num)

                if nodes:
                    controller_info['nodes_in_network'] = nodes
                    controller_info['node_count'] = len(nodes)

            ser.close()

            controller_info['status'] = 'active'
            results.append(controller_info)

            # Add info about each node (basic)
            for node_id in controller_info.get('nodes_in_network', [])[:10]:  # Limit to first 10
                if node_id != controller_info.get('node_id', 1):  # Skip controller itself
                    results.append({
                        "type": "node",
                        "node_id": node_id,
                        "protocol": "zwave",
                        "status": "in_network",
                        "note": "Use zwave-js for detailed node info"
                    })

        except serial.SerialException as e:
            return [{"error": f"Serial error: {e}", "port": self.device_path}]
        except Exception as e:
            return [{"error": str(e)}]

        return results
    
    def sniff(self, duration: int = 60, output_file: Optional[str] = None) -> Dict:
        """
        Capture Z-Wave traffic (requires SDR or specialized hardware)
        
        Note: Z-Wave sniffing typically requires:
        - SDR with appropriate frequency support (908.42 MHz US, 868.42 MHz EU)
        - Or a Z-Wave sniffer dongle
        
        The CP210x stick is primarily a controller, not a sniffer.
        """
        return {
            "status": "not_supported",
            "message": "Z-Wave sniffing requires SDR or dedicated sniffer hardware",
            "controller_port": self.device_path,
            "suggestion": "Use zwave-js for device discovery instead"
        }
    
    def _register_device(self, device: Dict) -> Optional[int]:
        """Register discovered Z-Wave device in database"""
        try:
            conn = sqlite3.connect(self.db_path)
            
            node_id = device.get('node_id', 'unknown')
            identifier = f"ZW:{node_id}"
            
            cursor = conn.execute("""
                INSERT OR IGNORE INTO devices (mac, first_seen, last_seen, vendor, hostname)
                VALUES (?, datetime('now'), datetime('now'), 'Z-Wave Device', ?)
            """, (identifier, device.get('name', f'Z-Wave Node {node_id}')))
            
            conn.commit()
            device_id = cursor.lastrowid
            conn.close()
            return device_id
        except Exception as e:
            print(f"Error registering Z-Wave device: {e}")
            return None

    def get_frequency(self, region: str = "US") -> str:
        """Return Z-Wave frequency for region"""
        frequencies = {
            "US": "908.42 MHz",
            "EU": "868.42 MHz",
            "AU": "921.42 MHz",
            "JP": "922.5 MHz"
        }
        return frequencies.get(region.upper(), frequencies["US"])


# CLI testing
if __name__ == "__main__":
    handler = ZWaveHandler()
    status = handler.check_available()
    print(f"Z-Wave Status: {status}")

    if status['available']:
        print(f"\nScanning for Z-Wave devices...")
        devices = handler.scan()
        for d in devices:
            print(f"  {d}")

