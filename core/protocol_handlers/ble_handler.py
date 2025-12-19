#!/usr/bin/env python3
"""
BLE Protocol Handler
Handles Bluetooth Low Energy scanning, sniffing, and analysis
"""

import subprocess
import json
import re
import asyncio
import threading
import time
import os
import sqlite3
from typing import List, Dict, Optional
from datetime import datetime
from pathlib import Path

# Try to import bleak for advanced BLE operations
try:
    from bleak import BleakScanner, BleakClient
    BLEAK_AVAILABLE = True
except ImportError:
    BLEAK_AVAILABLE = False

# Global lock to prevent concurrent BLE operations
_ble_lock = threading.Lock()

# Lock file for coordinating with stance scanner
BLE_LOCK_FILE = Path("/tmp/netpet_ble.lock")


class BLEHandler:
    """Handles BLE protocol operations"""

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.adapter = "hci0"  # default Bluetooth adapter
        self._last_operation = 0  # Track last BLE operation timestamp
        self._min_interval = 3.0  # Minimum 3 seconds between operations

    def _acquire_lock(self):
        """Create lock file to signal stance scanner to pause"""
        try:
            BLE_LOCK_FILE.touch()
            # Give stance scanner time to notice and pause
            time.sleep(1)
        except Exception as e:
            print(f"⚠️  Failed to create BLE lock: {e}")

    def _release_lock(self):
        """Remove lock file to allow stance scanner to resume"""
        try:
            if BLE_LOCK_FILE.exists():
                BLE_LOCK_FILE.unlink()
        except Exception as e:
            print(f"⚠️  Failed to remove BLE lock: {e}")

    def _register_device(self, mac: str, name: str = "Unknown", rssi: int = None) -> Optional[str]:
        """
        Track BLE device sighting WITHOUT polluting the main devices table.

        BLE advertisements are ephemeral - random MACs change constantly.
        We only update devices that ALREADY exist in the database.
        New BLE sightings go to ble_sightings table for analysis.

        Args:
            mac: Device MAC address
            name: Device name (often "Unknown" for random BLE)
            rssi: Signal strength (optional)

        Returns:
            UID of device (4-char hex) - does NOT guarantee device is in DB
        """
        # Generate UID (last 4 of MAC) - always return this for display
        uid = mac.replace(':', '')[-4:].lower()

        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row

            # Check if device already exists in our database
            cursor = conn.execute("""
                SELECT uid, id FROM devices
                WHERE UPPER(REPLACE(mac, ':', '')) = UPPER(REPLACE(?, ':', ''))
            """, (mac,))
            existing = cursor.fetchone()

            if existing:
                # Device is ALREADY tracked - update it
                conn.execute("""
                    UPDATE devices
                    SET last_seen = CURRENT_TIMESTAMP,
                        scan_count = COALESCE(scan_count, 0) + 1,
                        signal_strength = COALESCE(?, signal_strength),
                        protocol = COALESCE(protocol, 'ble')
                    WHERE id = ?
                """, (rssi, existing['id']))
                conn.commit()
                conn.close()
                return existing['uid']

            # Device NOT in database - log sighting but DON'T create device entry
            # Random BLE advertisements should NOT pollute the main device registry

            # Create ble_sightings table if needed
            conn.execute("""
                CREATE TABLE IF NOT EXISTS ble_sightings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mac TEXT NOT NULL,
                    name TEXT,
                    rssi INTEGER,
                    seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    adapter TEXT
                )
            """)

            # Log the sighting for analysis (can identify patterns later)
            conn.execute("""
                INSERT INTO ble_sightings (mac, name, rssi, adapter)
                VALUES (?, ?, ?, ?)
            """, (mac, name, rssi, self.adapter))

            conn.commit()
            conn.close()
            return uid  # Return UID for display, but device is NOT in main table

        except Exception as e:
            print(f"⚠️  Failed to log BLE sighting {mac}: {e}")
            return uid  # Return UID even on error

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

    def _reset_adapter(self, full_reset: bool = False) -> bool:
        """Reset BLE adapter when stuck in bad state."""
        try:
            if full_reset:
                subprocess.run(["systemctl", "restart", "bluetooth"], capture_output=True, timeout=10)
                time.sleep(2)
            else:
                subprocess.run(["hciconfig", self.adapter, "down"], capture_output=True, timeout=5)
                time.sleep(0.5)
                subprocess.run(["hciconfig", self.adapter, "up"], capture_output=True, timeout=5)
                time.sleep(0.5)
            result = subprocess.run(["hciconfig", self.adapter], capture_output=True, text=True, timeout=5)
            return "UP RUNNING" in result.stdout
        except Exception as e:
            print(f"⚠️  BLE adapter reset failed: {e}")
            return False
    
    def scan(self, duration: int = 10, target_mac: Optional[str] = None, retries: int = 2) -> List[Dict]:
        """
        Perform BLE scan with auto-recovery on adapter errors.
        
        Args:
            duration: Scan duration in seconds
            target_mac: Optional MAC to filter for
            retries: Number of retries after reset (default 2)
        
        Returns:
            List of discovered BLE devices
        """
        if not self.check_available():
            # Try to recover
            print("⚠️  BLE adapter unavailable, attempting reset...")
            if not self._reset_adapter(full_reset=True):
                return []
        
        self._acquire_lock()
        
        try:
            for attempt in range(retries + 1):
                try:
                    # Try bleak first (more reliable)
                    if BLEAK_AVAILABLE:
                        result = self._scan_bleak(duration, target_mac)
                    else:
                        result = self._scan_hcitool(duration, target_mac)
                    
                    if result:
                        return result
                    
                    # Empty result - might be adapter stuck
                    if attempt < retries:
                        print(f"⚠️  No devices found, resetting adapter (attempt {attempt + 1}/{retries})...")
                        self._reset_adapter(full_reset=(attempt > 0))
                        time.sleep(1)
                        
                except Exception as e:
                    error_str = str(e).lower()
                    recoverable = any(x in error_str for x in ["input/output", "resource busy", "inprogress"])
                    
                    if recoverable and attempt < retries:
                        print(f"⚠️  BLE error: {e}, resetting...")
                        self._reset_adapter(full_reset=(attempt > 0))
                        time.sleep(1)
                    else:
                        print(f"❌ BLE scan failed: {e}")
                        break
            
            return []
        finally:
            self._release_lock()

    def _scan_bleak(self, duration: int, target_mac: Optional[str] = None) -> List[Dict]:
        """BLE scan using bleak library (async)"""
        devices = []

        async def do_scan():
            discovered = await BleakScanner.discover(timeout=float(duration))
            return discovered

        try:
            # Run async scan in sync context
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            discovered = loop.run_until_complete(do_scan())
            loop.close()

            for dev in discovered:
                mac = dev.address.upper()

                # Filter by target if specified
                if target_mac and mac != target_mac.upper():
                    continue

                name = dev.name or "Unknown"
                rssi = dev.rssi if hasattr(dev, 'rssi') else None

                # Register device in database and get UID
                uid = self._register_device(mac, name, rssi)

                devices.append({
                    "mac": mac,
                    "uid": uid,
                    "name": name,
                    "rssi": rssi,
                    "protocol": "ble",
                    "timestamp": datetime.now().isoformat(),
                    "adapter": self.adapter
                })

            return devices

        except Exception as e:
            print(f"Bleak scan error: {e}, falling back to hcitool")
            return self._scan_hcitool(duration, target_mac)

    def _scan_hcitool(self, duration: int, target_mac: Optional[str] = None) -> List[Dict]:
        """Fallback BLE scan using hcitool lescan"""
        try:
            cmd = ["sudo", "timeout", str(duration), "hcitool", "lescan", "--duplicates"]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=duration + 5)

            devices = []
            seen_macs = set()

            for line in result.stdout.split('\n'):
                match = re.match(r'([0-9A-Fa-f:]{17})\s+(.*)', line)
                if match:
                    mac, name = match.groups()
                    mac = mac.upper()

                    if target_mac and mac != target_mac.upper():
                        continue
                    if mac in seen_macs:
                        continue
                    seen_macs.add(mac)

                    device_name = name.strip() if name.strip() else "Unknown"
                    uid = self._register_device(mac, device_name)

                    devices.append({
                        "mac": mac,
                        "uid": uid,
                        "name": device_name,
                        "protocol": "ble",
                        "timestamp": datetime.now().isoformat(),
                        "adapter": self.adapter
                    })

            return devices

        except subprocess.TimeoutExpired:
            print("BLE scan timed out")
            return []
        except Exception as e:
            print(f"BLE hcitool scan error: {e}")
            return []
    
    def scan_detailed(self, duration: int = 10) -> List[Dict]:
        """
        Detailed BLE scan with RSSI, services, manufacturer data
        Uses bluetoothctl or hcitool + hcidump
        """
        if not self.check_available():
            return []

        # Acquire lock to pause stance scanner
        self._acquire_lock()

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

                    device_name = name.strip()
                    rssi_value = None

                    device_info = {
                        "mac": mac,
                        "name": device_name,
                        "protocol": "ble",
                        "timestamp": datetime.now().isoformat(),
                        "adapter": self.adapter
                    }

                    # Parse additional info
                    for info_line in info_result.stdout.split('\n'):
                        if 'RSSI:' in info_line:
                            rssi = re.search(r'RSSI:\s+([-\d]+)', info_line)
                            if rssi:
                                rssi_value = int(rssi.group(1))
                                device_info['rssi'] = rssi_value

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

                    # Register device in database and get UID
                    uid = self._register_device(mac, device_name, rssi_value)
                    device_info['uid'] = uid

                    devices.append(device_info)

            return devices

        except Exception as e:
            print(f"Detailed BLE scan error: {e}")
            return []
        finally:
            # Always release lock
            self._release_lock()
    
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

        # Acquire lock to pause stance scanner
        self._acquire_lock()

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
        finally:
            # Always release lock
            self._release_lock()
    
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

    def _wait_if_needed(self):
        """Enforce minimum interval between BLE operations"""
        now = time.time()
        elapsed = now - self._last_operation
        if elapsed < self._min_interval:
            wait_time = self._min_interval - elapsed
            time.sleep(wait_time)
        self._last_operation = time.time()

    def get_device_info(self, mac: str, timeout: int = 10) -> Dict:
        """
        Get detailed device information using bleak WITH RETRY LOGIC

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

        # Acquire lock to pause stance scanner
        self._acquire_lock()

        try:
            # Use global lock to prevent concurrent BLE operations
            with _ble_lock:
                self._wait_if_needed()  # Enforce cooldown

                max_retries = 3
                retry_delay = 3  # seconds

                for attempt in range(max_retries):
                    try:
                        # Run async function in sync context
                        result = asyncio.run(self._async_get_device_info(mac, timeout))

                        # Check if we got "device busy" error
                        if not result.get('success'):
                            error_msg = result.get('error', '').lower()
                            if ('busy' in error_msg or 'in progress' in error_msg) and attempt < max_retries - 1:
                                print(f"BLE device busy, retrying in {retry_delay}s... (attempt {attempt + 1}/{max_retries})")
                                time.sleep(retry_delay)
                                continue

                        return result

                    except Exception as e:
                        error_msg = str(e).lower()
                        if ('busy' in error_msg or 'in progress' in error_msg) and attempt < max_retries - 1:
                            print(f"BLE error, retrying in {retry_delay}s... (attempt {attempt + 1}/{max_retries})")
                            time.sleep(retry_delay)
                            continue
                        return {
                            'success': False,
                            'error': str(e)
                        }

                # All retries exhausted
                return {
                    'success': False,
                    'error': 'Device busy (all retries exhausted). Wait 10s and try again.'
                }
        finally:
            # Always release lock
            self._release_lock()

    async def _async_get_device_info(self, mac: str, timeout: int) -> Dict:
        """Async implementation of get_device_info - WORKING VERSION"""
        try:
            # Step 1: Find device with a scan (this gets the device object)
            device = await BleakScanner.find_device_by_address(mac, timeout=10.0)

            if not device:
                return {
                    'success': False,
                    'error': 'Device not found or out of range'
                }

            # Step 2: Wait for scan to fully stop
            await asyncio.sleep(3)

            # Step 3: Connect using device object (not MAC string)
            # This skips the internal scan that causes "Operation in progress" errors
            async with BleakClient(device, timeout=timeout) as client:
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
            error_msg = str(e)
            # Provide helpful error messages
            if 'InProgress' in error_msg or 'already in progress' in error_msg.lower():
                error_msg = 'BLE adapter busy. Wait 10s and try again.'
            elif 'not found' in error_msg.lower():
                error_msg = 'Device not found or out of range'
            elif 'timeout' in error_msg.lower():
                error_msg = 'Connection timeout - device may be out of range'

            return {
                'success': False,
                'error': error_msg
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

        # Acquire lock to pause stance scanner
        self._acquire_lock()

        try:
            # Use global lock to prevent concurrent BLE operations
            with _ble_lock:
                try:
                    return asyncio.run(self._async_read_characteristic(mac, uuid, timeout))
                except Exception as e:
                    return {
                        'success': False,
                        'error': str(e)
                    }
        finally:
            # Always release lock
            self._release_lock()

    async def _async_read_characteristic(self, mac: str, uuid: str, timeout: int) -> Dict:
        """Async implementation of read_characteristic - WORKING VERSION"""
        try:
            # Step 1: Find device with a scan
            device = await BleakScanner.find_device_by_address(mac, timeout=10.0)

            if not device:
                return {
                    'success': False,
                    'error': 'Device not found or out of range'
                }

            # Step 2: Wait for scan to fully stop
            await asyncio.sleep(3)

            # Step 3: Connect using device object
            async with BleakClient(device, timeout=timeout) as client:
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
            error_msg = str(e)
            if 'InProgress' in error_msg or 'already in progress' in error_msg.lower():
                error_msg = 'BLE adapter busy. Wait 10s and try again.'
            elif 'not found' in error_msg.lower():
                error_msg = 'Device not found or out of range'

            return {
                'success': False,
                'error': error_msg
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

        # Acquire lock to pause stance scanner
        self._acquire_lock()

        try:
            # Use global lock to prevent concurrent BLE operations
            with _ble_lock:
                try:
                    return asyncio.run(self._async_write_characteristic(mac, uuid, data, timeout))
                except Exception as e:
                    return {
                        'success': False,
                        'error': str(e)
                    }
        finally:
            # Always release lock
            self._release_lock()

    async def _async_write_characteristic(self, mac: str, uuid: str, data: bytes, timeout: int) -> Dict:
        """Async implementation of write_characteristic - WORKING VERSION"""
        try:
            # Step 1: Find device with a scan
            device = await BleakScanner.find_device_by_address(mac, timeout=10.0)

            if not device:
                return {
                    'success': False,
                    'error': 'Device not found or out of range'
                }

            # Step 2: Wait for scan to fully stop
            await asyncio.sleep(3)

            # Step 3: Connect using device object
            async with BleakClient(device, timeout=timeout) as client:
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
            error_msg = str(e)
            if 'InProgress' in error_msg or 'already in progress' in error_msg.lower():
                error_msg = 'BLE adapter busy. Wait 10s and try again.'
            elif 'not found' in error_msg.lower():
                error_msg = 'Device not found or out of range'

            return {
                'success': False,
                'error': error_msg
            }

