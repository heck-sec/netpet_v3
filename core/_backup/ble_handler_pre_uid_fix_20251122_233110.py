#!/usr/bin/env python3
"""
BLE Protocol Handler
Handles Bluetooth Low Energy scanning, sniffing, and analysis
"""

import subprocess
import json
import re
import asyncio
from typing import List, Dict, Optional
from datetime import datetime

# Try to import bleak for advanced BLE operations
try:
    from bleak import BleakScanner, BleakClient
    BLEAK_AVAILABLE = True
except ImportError:
    BLEAK_AVAILABLE = False


class BLEHandler:
    """Handles BLE protocol operations"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.adapter = "hci0"  # default Bluetooth adapter
    
    def check_available(self) -> bool:
        """Check if BLE scanning is available"""
        try:
            result = subprocess.run(
                ["hciconfig", self.adapter],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0
        except Exception:
            return False
    
    def scan(self, duration: int = 10, target_mac: Optional[str] = None) -> List[Dict]:
        """
        Perform BLE scan using hcitool or bluetoothctl
        
        Args:
            duration: Scan duration in seconds
            target_mac: Optional MAC to filter for
        
        Returns:
            List of discovered BLE devices
        """
        if not self.check_available():
            return []
        
        try:
            # Use hcitool lescan for simple BLE scan
            cmd = ["sudo", "timeout", str(duration), "hcitool", "lescan", "--duplicates"]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=duration + 5
            )
            
            devices = []
            seen_macs = set()
            
            for line in result.stdout.split('\n'):
                # Parse: "AA:BB:CC:DD:EE:FF Device Name"
                match = re.match(r'([0-9A-Fa-f:]{17})\s+(.*)', line)
                if match:
                    mac, name = match.groups()
                    mac = mac.upper()
                    
                    # Filter by target if specified
                    if target_mac and mac != target_mac.upper():
                        continue
                    
                    # Avoid duplicates
                    if mac in seen_macs:
                        continue
                    seen_macs.add(mac)
                    
                    devices.append({
                        "mac": mac,
                        "name": name.strip() if name.strip() else "Unknown",
                        "protocol": "ble",
                        "timestamp": datetime.now().isoformat(),
                        "adapter": self.adapter
                    })
            
            return devices
        
        except subprocess.TimeoutExpired:
            print("BLE scan timed out")
            return []
        except Exception as e:
            print(f"BLE scan error: {e}")
            return []
    
    def scan_detailed(self, duration: int = 10) -> List[Dict]:
        """
        Detailed BLE scan with RSSI, services, manufacturer data
        Uses bluetoothctl or hcitool + hcidump
        """
        if not self.check_available():
            return []
        
        try:
            # Start scan with bluetoothctl
            scan_proc = subprocess.Popen(
                ["bluetoothctl", "scan", "on"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            
            # Let it run for duration
            import time
            time.sleep(duration)
            
            # Stop scan
            subprocess.run(["bluetoothctl", "scan", "off"], timeout=5)
            scan_proc.terminate()
            
            # Get devices
            result = subprocess.run(
                ["bluetoothctl", "devices"],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            devices = []
            for line in result.stdout.split('\n'):
                # Parse: "Device AA:BB:CC:DD:EE:FF Device Name"
                match = re.match(r'Device\s+([0-9A-Fa-f:]{17})\s+(.*)', line)
                if match:
                    mac, name = match.groups()
                    mac = mac.upper()
                    
                    # Get device info
                    info_result = subprocess.run(
                        ["bluetoothctl", "info", mac],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    
                    device_info = {
                        "mac": mac,
                        "name": name.strip(),
                        "protocol": "ble",
                        "timestamp": datetime.now().isoformat(),
                        "adapter": self.adapter
                    }
                    
                    # Parse additional info
                    for info_line in info_result.stdout.split('\n'):
                        if 'RSSI:' in info_line:
                            rssi = re.search(r'RSSI:\s+([-\d]+)', info_line)
                            if rssi:
                                device_info['rssi'] = int(rssi.group(1))
                        
                        elif 'TxPower:' in info_line:
                            tx = re.search(r'TxPower:\s+([-\d]+)', info_line)
                            if tx:
                                device_info['tx_power'] = int(tx.group(1))
                        
                        elif 'UUID:' in info_line:
                            if 'services' not in device_info:
                                device_info['services'] = []
                            uuid = re.search(r'UUID:\s+([0-9a-f-]+)', info_line, re.IGNORECASE)
                            if uuid:
                                device_info['services'].append(uuid.group(1))
                        
                        elif 'ManufacturerData' in info_line:
                            device_info['has_manufacturer_data'] = True
                    
                    devices.append(device_info)
            
            return devices
        
        except Exception as e:
            print(f"Detailed BLE scan error: {e}")
            return []
    
    def sniff(self, duration: int = 60, target_mac: Optional[str] = None,
              output_file: Optional[str] = None) -> Dict:
        """
        Capture BLE packets using btmon or hcidump
        
        Args:
            duration: Capture duration in seconds
            target_mac: Optional MAC to filter
            output_file: Path to save capture file
        
        Returns:
            Capture metadata
        """
        if not output_file:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"/opt/netpet/captures/ble_{timestamp}.log"
        
        try:
            # Use btmon for BLE packet capture
            cmd = ["sudo", "timeout", str(duration), "btmon", "-w", output_file]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=duration + 5
            )
            
            # Get file size
            import os
            file_size = os.path.getsize(output_file) if os.path.exists(output_file) else 0
            
            # Count packets (rough estimate from file size)
            packet_count = file_size // 50  # rough estimate
            
            return {
                "status": "complete",
                "file_path": output_file,
                "file_size_bytes": file_size,
                "packet_count": packet_count,
                "duration_seconds": duration,
                "target_mac": target_mac,
                "adapter": self.adapter
            }
        
        except subprocess.TimeoutExpired:
            return {
                "status": "timeout",
                "file_path": output_file,
                "duration_seconds": duration
            }
        except Exception as e:
            return {
                "status": "error",
                "error": str(e)
            }
    
    def analyze_advertising(self, mac: str, duration: int = 10) -> Dict:
        """
        Analyze BLE advertising packets from a specific device
        
        Args:
            mac: Target device MAC
            duration: Analysis duration in seconds
        
        Returns:
            Analysis results
        """
        try:
            # Capture advertising packets
            cmd = ["sudo", "timeout", str(duration), "hcidump", "-i", self.adapter, "-R"]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=duration + 5
            )
            
            # Parse advertising data
            advertising_data = []
            for line in result.stdout.split('\n'):
                if mac.upper() in line.upper():
                    advertising_data.append(line.strip())
            
            return {
                "mac": mac,
                "advertising_packets": len(advertising_data),
                "sample_data": advertising_data[:5],  # First 5 packets
                "duration_seconds": duration
            }
        
        except Exception as e:
            return {
                "error": str(e)
            }
    
    def get_device_type(self, services: List[str]) -> str:
        """
        Guess device type from BLE services
        
        Args:
            services: List of service UUIDs
        
        Returns:
            Device type string
        """
        service_map = {
            "0000180f": "battery",
            "0000180a": "device_info",
            "0000180d": "heart_rate",
            "00001812": "hid",  # keyboard/mouse
            "0000181c": "fitness",
            "00001805": "current_time",
            "00001810": "blood_pressure",
            "00001808": "glucose",
        }
        
        detected_types = []
        for service in services:
            service_lower = service.lower()[:8]
            if service_lower in service_map:
                detected_types.append(service_map[service_lower])
        
        if "heart_rate" in detected_types or "fitness" in detected_types:
            return "fitness_tracker"
        elif "hid" in detected_types:
            return "input_device"
        elif "battery" in detected_types:
            return "wearable"
        else:
            return "unknown"

    # ========== BLEAK-BASED ADVANCED BLE OPERATIONS ==========

    def get_device_info(self, mac: str, timeout: int = 10) -> Dict:
        """
        Get detailed device information using bleak

        Args:
            mac: Target device MAC address
            timeout: Connection timeout in seconds

        Returns:
            Dict with services, characteristics, and device info
        """
        if not BLEAK_AVAILABLE:
            return {
                'success': False,
                'error': 'bleak not installed. Install with: pip3 install bleak'
            }

        try:
            # Run async function in sync context
            return asyncio.run(self._async_get_device_info(mac, timeout))
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }

    async def _async_get_device_info(self, mac: str, timeout: int) -> Dict:
        """Async implementation of get_device_info"""
        try:
            async with BleakClient(mac, timeout=timeout) as client:
                if not client.is_connected:
                    return {
                        'success': False,
                        'error': 'Failed to connect to device'
                    }

                services_data = []

                # Get all services
                for service in client.services:
                    service_info = {
                        'uuid': str(service.uuid),
                        'description': service.description,
                        'characteristics': []
                    }

                    # Get characteristics for each service
                    for char in service.characteristics:
                        char_info = {
                            'uuid': str(char.uuid),
                            'description': char.description,
                            'properties': char.properties,
                            'readable': 'read' in char.properties,
                            'writable': 'write' in char.properties or 'write-without-response' in char.properties,
                            'notifiable': 'notify' in char.properties
                        }
                        service_info['characteristics'].append(char_info)

                    services_data.append(service_info)

                return {
                    'success': True,
                    'mac': mac,
                    'connected': True,
                    'services': services_data,
                    'service_count': len(services_data)
                }

        except Exception as e:
            return {
                'success': False,
                'error': f'Connection failed: {str(e)}'
            }

    def read_characteristic(self, mac: str, uuid: str, timeout: int = 10) -> Dict:
        """
        Read a GATT characteristic value

        Args:
            mac: Target device MAC address
            uuid: Characteristic UUID
            timeout: Connection timeout

        Returns:
            Dict with read value or error
        """
        if not BLEAK_AVAILABLE:
            return {
                'success': False,
                'error': 'bleak not installed'
            }

        try:
            return asyncio.run(self._async_read_characteristic(mac, uuid, timeout))
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }

    async def _async_read_characteristic(self, mac: str, uuid: str, timeout: int) -> Dict:
        """Async implementation of read_characteristic"""
        try:
            async with BleakClient(mac, timeout=timeout) as client:
                if not client.is_connected:
                    return {
                        'success': False,
                        'error': 'Failed to connect'
                    }

                # Read the characteristic
                value = await client.read_gatt_char(uuid)

                return {
                    'success': True,
                    'mac': mac,
                    'uuid': uuid,
                    'value': value,
                    'value_hex': value.hex(),
                    'value_str': value.decode('utf-8', errors='ignore')
                }

        except Exception as e:
            return {
                'success': False,
                'error': f'Read failed: {str(e)}'
            }

    def write_characteristic(self, mac: str, uuid: str, data: bytes, timeout: int = 10) -> Dict:
        """
        Write to a GATT characteristic

        Args:
            mac: Target device MAC address
            uuid: Characteristic UUID
            data: Data to write (bytes)
            timeout: Connection timeout

        Returns:
            Dict with success status
        """
        if not BLEAK_AVAILABLE:
            return {
                'success': False,
                'error': 'bleak not installed'
            }

        try:
            return asyncio.run(self._async_write_characteristic(mac, uuid, data, timeout))
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }

    async def _async_write_characteristic(self, mac: str, uuid: str, data: bytes, timeout: int) -> Dict:
        """Async implementation of write_characteristic"""
        try:
            async with BleakClient(mac, timeout=timeout) as client:
                if not client.is_connected:
                    return {
                        'success': False,
                        'error': 'Failed to connect'
                    }

                # Write to the characteristic
                await client.write_gatt_char(uuid, data)

                return {
                    'success': True,
                    'mac': mac,
                    'uuid': uuid,
                    'bytes_written': len(data)
                }

        except Exception as e:
            return {
                'success': False,
                'error': f'Write failed: {str(e)}'
            }

