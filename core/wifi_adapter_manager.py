#!/usr/bin/env python3
"""
NetPet WiFi Adapter Manager
Auto-detect, configure, and manage WiFi adapters
"""

import subprocess
import re
from typing import List, Dict, Optional
import logging

logger = logging.getLogger(__name__)


class WiFiAdapterManager:
    """Manage WiFi adapters with auto-detection and configuration"""
    
    def __init__(self):
        self.adapters = []
        self.refresh_adapters()
    
    def refresh_adapters(self) -> List[Dict]:
        """Detect all WiFi adapters on the system"""
        self.adapters = []
        
        try:
            # Get all wireless interfaces
            result = subprocess.run(
                ['iwconfig'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            current_interface = None
            for line in result.stdout.split('\n'):
                # Match interface name (starts at beginning of line)
                if line and not line.startswith(' '):
                    parts = line.split()
                    if parts and 'IEEE 802.11' in line:
                        current_interface = parts[0]
                        self.adapters.append({
                            'interface': current_interface,
                            'up': False,
                            'monitor_mode': False,
                            'supports_monitor': self._check_monitor_support(current_interface)
                        })
            
            logger.info(f"Found {len(self.adapters)} WiFi adapters")
            return self.adapters
            
        except Exception as e:
            logger.error(f"Failed to detect adapters: {e}")
            return []
    
    def _check_monitor_support(self, interface: str) -> bool:
        """Check if interface supports monitor mode"""
        try:
            result = subprocess.run(
                ['iw', 'phy', f'phy{interface[-1]}', 'info'],
                capture_output=True,
                text=True,
                timeout=5
            )
            return 'monitor' in result.stdout.lower()
        except:
            # Fallback: assume it supports monitor if it's a WiFi interface
            return True
    
    def bring_up_interface(self, interface: str) -> bool:
        """Bring up a WiFi interface"""
        try:
            # Bring interface up
            subprocess.run(
                ['ip', 'link', 'set', interface, 'up'],
                capture_output=True,
                timeout=10,
                check=True
            )
            
            logger.info(f"Brought up interface {interface}")
            return True
            
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to bring up {interface}: {e}")
            return False
    
    def bring_up_all(self) -> int:
        """Bring up all WiFi interfaces"""
        count = 0
        for adapter in self.adapters:
            if self.bring_up_interface(adapter['interface']):
                adapter['up'] = True
                count += 1
        return count
    
    def enable_monitor_mode(self, interface: str) -> Optional[str]:
        """Enable monitor mode on interface, returns monitor interface name"""
        try:
            # Check if already in monitor mode
            result = subprocess.run(['iwconfig', interface], capture_output=True, text=True, timeout=5)
            if 'Mode:Monitor' in result.stdout:
                logger.info(f"{interface} already in monitor mode")
                return interface

            # Use airmon-ng to enable monitor mode
            result = subprocess.run(
                ['airmon-ng', 'start', interface],
                capture_output=True,
                text=True,
                timeout=30
            )

            # Parse output for monitor interface name
            # Look for lines like "monitor mode vif enabled for [phy0]wlan0mon"
            for line in result.stdout.split('\n'):
                if 'monitor mode' in line.lower() and 'enabled' in line.lower():
                    # Extract interface name from brackets or "on X"
                    match = re.search(r'\[phy\d+\](\w+)', line)
                    if match:
                        monitor_interface = match.group(1)
                        logger.info(f"Enabled monitor mode: {monitor_interface}")
                        return monitor_interface

                    match = re.search(r'on (\w+)', line)
                    if match:
                        monitor_interface = match.group(1)
                        logger.info(f"Enabled monitor mode: {monitor_interface}")
                        return monitor_interface

            # Check what monitor interfaces exist now
            result = subprocess.run(['iwconfig'], capture_output=True, text=True, timeout=5)
            for line in result.stdout.split('\n'):
                if 'mon' in line.lower() and 'mode:monitor' in line.lower():
                    monitor_interface = line.split()[0]
                    logger.info(f"Found monitor interface: {monitor_interface}")
                    return monitor_interface

            logger.error(f"Could not determine monitor interface for {interface}")
            return None

        except Exception as e:
            logger.error(f"Failed to enable monitor mode on {interface}: {e}")
            return None
    
    def disable_monitor_mode(self, interface: str) -> bool:
        """Disable monitor mode"""
        try:
            # Check if interface exists first
            result = subprocess.run(['iwconfig'], capture_output=True, text=True, timeout=5)
            if interface not in result.stdout:
                logger.info(f"Interface {interface} doesn't exist, skipping")
                return True

            subprocess.run(
                ['airmon-ng', 'stop', interface],
                capture_output=True,
                timeout=30,
                check=False  # Don't raise on error
            )
            logger.info(f"Disabled monitor mode on {interface}")
            return True
        except Exception as e:
            logger.error(f"Failed to disable monitor mode: {e}")
            return False
    
    def get_best_adapter(self, prefer_monitor: bool = False) -> Optional[str]:
        """Get the best available adapter for scanning"""
        # For attacks, prefer monitor interfaces
        if prefer_monitor:
            try:
                result = subprocess.run(['iwconfig'], capture_output=True, text=True, timeout=5)
                for line in result.stdout.split('\n'):
                    if 'mon' in line.lower() and 'mode:monitor' in line.lower():
                        interface = line.split()[0]
                        logger.info(f"Found active monitor interface: {interface}")
                        return interface
            except:
                pass

        # For regular scanning, prefer managed mode interfaces
        # Refresh to get current state
        self.refresh_adapters()

        # Return first available adapter
        if self.adapters:
            return self.adapters[0]['interface']

        return None

    def ensure_managed_mode(self) -> bool:
        """Ensure all interfaces are in managed mode (disable monitor)"""
        try:
            # Stop all monitor interfaces
            result = subprocess.run(['iwconfig'], capture_output=True, text=True, timeout=5)
            for line in result.stdout.split('\n'):
                if 'mon' in line.lower() and 'mode:monitor' in line.lower():
                    interface = line.split()[0]
                    logger.info(f"Disabling monitor mode on {interface}")
                    subprocess.run(['airmon-ng', 'stop', interface], capture_output=True, timeout=30)

            # Bring up all interfaces
            self.refresh_adapters()
            self.bring_up_all()
            return True
        except Exception as e:
            logger.error(f"Failed to ensure managed mode: {e}")
            return False

