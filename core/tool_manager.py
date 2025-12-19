#!/usr/bin/env python3
"""
NetPet Tool Manager
Modular system for managing security tools across different categories
"""

import subprocess
import shutil
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class ToolCategory(Enum):
    """Tool categories for organization"""
    NETWORK_SCAN = "network_scan"
    WEB_SCAN = "web_scan"
    PASSWORD = "password"
    WIRELESS = "wireless"
    VULN_SCAN = "vuln_scan"
    OSINT = "osint"
    PACKET = "packet"
    RF_ZIGBEE = "rf_zigbee"


@dataclass
class Tool:
    """Security tool definition"""
    name: str
    category: ToolCategory
    command: str
    description: str
    install_cmd: Optional[str] = None
    requires_root: bool = False
    
    def is_available(self) -> bool:
        """Check if tool is installed"""
        return shutil.which(self.command) is not None
    
    def get_version(self) -> Optional[str]:
        """Get tool version"""
        try:
            result = subprocess.run(
                [self.command, '--version'],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.stdout.split('\n')[0] if result.stdout else None
        except:
            return None


class ToolManager:
    """Manages security tools and their availability"""
    
    def __init__(self):
        self.tools = self._register_tools()
    
    def _register_tools(self) -> Dict[str, Tool]:
        """Register all available tools"""
        tools = {}
        
        # Network Scanners
        tools['nmap'] = Tool('nmap', ToolCategory.NETWORK_SCAN, 'nmap', 
                            'Network mapper and port scanner')
        tools['masscan'] = Tool('masscan', ToolCategory.NETWORK_SCAN, 'masscan',
                               'Fast port scanner', 'apt install masscan', True)
        tools['rustscan'] = Tool('rustscan', ToolCategory.NETWORK_SCAN, 'rustscan',
                                'Modern fast port scanner', 'cargo install rustscan')
        tools['arp-scan'] = Tool('arp-scan', ToolCategory.NETWORK_SCAN, 'arp-scan',
                                'ARP-based network scanner', requires_root=True)
        
        # Web Scanners
        tools['feroxbuster'] = Tool('feroxbuster', ToolCategory.WEB_SCAN, 'feroxbuster',
                                   'Fast directory/content discovery', 'cargo install feroxbuster')
        tools['nikto'] = Tool('nikto', ToolCategory.WEB_SCAN, 'nikto',
                             'Web vulnerability scanner', 'apt install nikto')
        tools['whatweb'] = Tool('whatweb', ToolCategory.WEB_SCAN, 'whatweb',
                               'Web technology fingerprinting', 'apt install whatweb')
        tools['gobuster'] = Tool('gobuster', ToolCategory.WEB_SCAN, 'gobuster',
                                'Directory/DNS brute forcer', 'apt install gobuster')
        
        # Password Tools
        tools['hydra'] = Tool('hydra', ToolCategory.PASSWORD, 'hydra',
                             'Network login brute forcer', 'apt install hydra')
        tools['hashcat'] = Tool('hashcat', ToolCategory.PASSWORD, 'hashcat',
                               'GPU password cracker', 'apt install hashcat')
        tools['john'] = Tool('john', ToolCategory.PASSWORD, 'john',
                            'John the Ripper password cracker', 'apt install john')
        
        # Wireless
        tools['aircrack-ng'] = Tool('aircrack-ng', ToolCategory.WIRELESS, 'aircrack-ng',
                                   'WiFi security auditing', requires_root=True)
        tools['bettercap'] = Tool('bettercap', ToolCategory.WIRELESS, 'bettercap',
                                 'Network attack framework', 'apt install bettercap', True)
        
        # Vulnerability Scanners
        tools['nuclei'] = Tool('nuclei', ToolCategory.VULN_SCAN, 'nuclei',
                              'Modern vulnerability scanner', 'go install github.com/projectdiscovery/nuclei/v2/cmd/nuclei@latest')
        
        # OSINT
        tools['theHarvester'] = Tool('theHarvester', ToolCategory.OSINT, 'theHarvester',
                                    'Email/domain enumeration', 'apt install theharvester')
        tools['shodan'] = Tool('shodan', ToolCategory.OSINT, 'shodan',
                              'Shodan CLI', 'pip3 install shodan')
        
        # Packet Tools
        tools['tcpdump'] = Tool('tcpdump', ToolCategory.PACKET, 'tcpdump',
                               'Packet capture', requires_root=True)
        tools['tshark'] = Tool('tshark', ToolCategory.PACKET, 'tshark',
                              'Terminal Wireshark', requires_root=True)
        
        # RF/Zigbee
        tools['hackrf_info'] = Tool('hackrf_info', ToolCategory.RF_ZIGBEE, 'hackrf_info',
                                   'HackRF One tools', 'apt install hackrf')
        
        return tools
    
    def get_available_tools(self, category: Optional[ToolCategory] = None) -> List[Tool]:
        """Get list of available tools, optionally filtered by category"""
        tools = self.tools.values()
        if category:
            tools = [t for t in tools if t.category == category]
        return [t for t in tools if t.is_available()]
    
    def get_tool(self, name: str) -> Optional[Tool]:
        """Get tool by name"""
        return self.tools.get(name)
    
    def check_tool(self, name: str) -> Tuple[bool, Optional[str]]:
        """Check if tool is available and return install command if not"""
        tool = self.get_tool(name)
        if not tool:
            return False, None
        if tool.is_available():
            return True, None
        return False, tool.install_cmd
    
    def get_install_commands(self) -> Dict[str, List[str]]:
        """Get install commands for missing tools by category"""
        missing = {}
        for tool in self.tools.values():
            if not tool.is_available() and tool.install_cmd:
                category = tool.category.value
                if category not in missing:
                    missing[category] = []
                missing[category].append(f"{tool.name}: {tool.install_cmd}")
        return missing

