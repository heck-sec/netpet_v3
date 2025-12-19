#!/usr/bin/env python3
"""
NetPet Module Loader
Dynamically loads modules based on detected hardware capabilities
This makes NetPet adapt its command set to whatever hardware is available
"""

import os
import sys
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass

# Import hardware detector
sys.path.insert(0, os.path.dirname(__file__))
from hardware_detector import NetPetCapabilities, load_capabilities, determine_capabilities

# =====================================================
#  MODULE DEFINITIONS
# =====================================================

@dataclass
class NetPetModule:
    """Represents a NetPet functionality module"""
    name: str
    description: str
    requires: List[str]  # Required capabilities
    commands: List[str]  # Commands this module provides
    enabled: bool = False

# Define all possible modules
AVAILABLE_MODULES = {
    'wifi_scanner': NetPetModule(
        name='WiFi Scanner',
        description='Scan and list WiFi devices on the network',
        requires=['can_scan_wifi'],
        commands=['/wifi', '/scan wifi', '/devices wifi']
    ),
    
    'ble_scanner': NetPetModule(
        name='BLE Scanner',
        description='Scan and list Bluetooth Low Energy devices',
        requires=['can_scan_ble'],
        commands=['/ble', '/scan ble', '/devices ble', '/proximity']
    ),
    
    'ble_investigator': NetPetModule(
        name='BLE Investigator',
        description='Deep packet capture and analysis for BLE devices',
        requires=['can_capture_ble'],
        commands=['/investigate <device>', '/pcap ble <device>', '/capture ble']
    ),
    
    'wifi_monitor': NetPetModule(
        name='WiFi Monitor',
        description='Monitor mode WiFi packet capture',
        requires=['can_capture_wifi', 'can_monitor_mode'],
        commands=['/monitor on', '/monitor off', '/pcap wifi <device>', '/capture wifi']
    ),
    
    'pineapple': NetPetModule(
        name='Pineapple Mode',
        description='WiFi Pineapple functionality (requires 2+ WiFi adapters)',
        requires=['can_pineapple_mode'],
        commands=['/pineapple start', '/pineapple stop', '/pineapple status']
    ),
    
    'mesh_network': NetPetModule(
        name='Mesh Network',
        description='LoRa mesh networking between NetPet devices',
        requires=['can_mesh_network'],
        commands=['/mesh status', '/mesh send', '/mesh nodes']
    ),
    
    'device_management': NetPetModule(
        name='Device Management',
        description='Core device tracking and classification',
        requires=[],  # Always available
        commands=['/devices', '/classify', '/info', '/stats']
    ),
    
    'ai_analysis': NetPetModule(
        name='AI Analysis',
        description='AI-powered device investigation and threat analysis',
        requires=[],  # Always available
        commands=['/divine <device>', '/grimoire', '/analyze']
    )
}

# =====================================================
#  MODULE LOADING
# =====================================================

def check_requirements(module: NetPetModule, caps: NetPetCapabilities) -> bool:
    """Check if module requirements are met"""
    if not module.requires:
        return True
    
    caps_dict = vars(caps)
    
    for requirement in module.requires:
        if requirement not in caps_dict:
            return False
        if not caps_dict[requirement]:
            return False
    
    return True

def load_modules(caps: NetPetCapabilities) -> Dict[str, NetPetModule]:
    """Load all modules that have their requirements met"""
    loaded_modules = {}
    
    for module_id, module in AVAILABLE_MODULES.items():
        module.enabled = check_requirements(module, caps)
        loaded_modules[module_id] = module
    
    return loaded_modules

def get_available_commands(modules: Dict[str, NetPetModule]) -> List[str]:
    """Get list of all available commands from enabled modules"""
    commands = []
    
    for module in modules.values():
        if module.enabled:
            commands.extend(module.commands)
    
    return sorted(commands)

def get_unavailable_commands(modules: Dict[str, NetPetModule]) -> Dict[str, str]:
    """Get list of unavailable commands with reasons"""
    unavailable = {}
    
    for module in modules.values():
        if not module.enabled:
            reason = f"Requires: {', '.join(module.requires)}"
            for cmd in module.commands:
                unavailable[cmd] = reason
    
    return unavailable

# =====================================================
#  COMMAND ROUTING
# =====================================================

class CommandRouter:
    """Routes commands to appropriate modules"""
    
    def __init__(self, modules: Dict[str, NetPetModule]):
        self.modules = modules
        self.available_commands = get_available_commands(modules)
        self.unavailable_commands = get_unavailable_commands(modules)
    
    def is_command_available(self, command: str) -> bool:
        """Check if a command is available"""
        # Match command prefix (e.g., "/ble" matches "/ble" and "/ble personal")
        for available_cmd in self.available_commands:
            if command.startswith(available_cmd.split()[0]):
                return True
        return False
    
    def get_unavailable_reason(self, command: str) -> Optional[str]:
        """Get reason why a command is unavailable"""
        for unavail_cmd, reason in self.unavailable_commands.items():
            if command.startswith(unavail_cmd.split()[0]):
                return reason
        return None
    
    def suggest_hardware(self, command: str) -> Optional[str]:
        """Suggest what hardware is needed for a command"""
        reason = self.get_unavailable_reason(command)
        
        if not reason:
            return None
        
        suggestions = {
            'can_scan_ble': 'USB Bluetooth adapter (e.g., TP-Link UB500, $10-15)',
            'can_scan_wifi': 'USB WiFi adapter',
            'can_capture_ble': 'BLE packet sniffer (e.g., Adafruit nRF51822)',
            'can_monitor_mode': 'Monitor mode capable WiFi adapter',
            'can_pineapple_mode': '2 or more WiFi adapters',
            'can_mesh_network': 'LoRa module (e.g., Meshtastic device)'
        }
        
        for capability, suggestion in suggestions.items():
            if capability in reason:
                return suggestion
        
        return "Additional hardware required"

# =====================================================
#  HELP GENERATION
# =====================================================

def generate_help_text(modules: Dict[str, NetPetModule], caps: NetPetCapabilities) -> str:
    """Generate help text showing available commands"""
    
    help_text = "🔮 <b>NetPet Commands</b>\n\n"
    help_text += f"<i>Capabilities: {len([m for m in modules.values() if m.enabled])}/{len(modules)} modules active</i>\n\n"
    
    # Group commands by module
    for module_id, module in modules.items():
        if module.enabled:
            help_text += f"<b>{module.name}</b>\n"
            for cmd in module.commands:
                help_text += f"  {cmd}\n"
            help_text += "\n"
    
    # Show what's unavailable
    unavailable_modules = [m for m in modules.values() if not m.enabled]
    if unavailable_modules:
        help_text += "<b>⚠️ Unavailable (Missing Hardware)</b>\n"
        for module in unavailable_modules:
            help_text += f"  <i>{module.name}</i>\n"
            help_text += f"  Requires: {', '.join(module.requires)}\n\n"
    
    return help_text

def generate_telegram_help(modules: Dict[str, NetPetModule]) -> str:
    """Generate Telegram help message"""
    
    msg = "🔮 <b>NetPet Help</b>\n\n"
    
    enabled_modules = [m for m in modules.values() if m.enabled]
    
    for module in enabled_modules:
        msg += f"<b>{module.name}</b>\n"
        msg += f"<i>{module.description}</i>\n"
        for cmd in module.commands:
            # Escape HTML in commands
            safe_cmd = cmd.replace('<', '&lt;').replace('>', '&gt;')
            msg += f"  <code>{safe_cmd}</code>\n"
        msg += "\n"
    
    # Show capabilities command
    msg += "<b>System</b>\n"
    msg += "  <code>/capabilities</code> - Show hardware capabilities\n"
    msg += "  <code>/help</code> - Show this help\n"
    msg += "  <code>/status</code> - System status\n"
    
    return msg

# =====================================================
#  STATUS REPORTING
# =====================================================

def get_system_status(modules: Dict[str, NetPetModule], caps: NetPetCapabilities) -> str:
    """Generate system status message"""
    
    enabled_count = len([m for m in modules.values() if m.enabled])
    total_count = len(modules)
    
    msg = "🔮 <b>NetPet System Status</b>\n\n"
    
    # Module status
    msg += f"<b>Modules:</b> {enabled_count}/{total_count} active\n\n"
    
    # Hardware summary
    msg += "<b>Hardware:</b>\n"
    msg += f"  WiFi: {len(caps.wifi_adapters)} adapter(s)\n"
    msg += f"  BLE Scanner: {len(caps.ble_adapters)} adapter(s)\n"
    msg += f"  BLE Sniffer: {len(caps.ble_sniffers)} device(s)\n"
    msg += f"  LoRa: {len(caps.lora_modules)} module(s)\n\n"
    
    # Active capabilities
    msg += "<b>Capabilities:</b>\n"
    active_caps = []
    if caps.can_scan_wifi:
        active_caps.append("WiFi Scanning")
    if caps.can_scan_ble:
        active_caps.append("BLE Scanning")
    if caps.can_capture_wifi:
        active_caps.append("WiFi Capture")
    if caps.can_capture_ble:
        active_caps.append("BLE Capture")
    if caps.can_pineapple_mode:
        active_caps.append("Pineapple Mode")
    
    for cap in active_caps:
        msg += f"  ✅ {cap}\n"
    
    return msg

# =====================================================
#  MAIN
# =====================================================

if __name__ == "__main__":
    print("\n🔮 NetPet Module Loader\n")
    
    # Load or detect capabilities
    print("📡 Loading hardware capabilities...")
    caps = load_capabilities()
    
    if not caps:
        print("⚠️  No saved capabilities found, scanning hardware...")
        from hardware_detector import determine_capabilities, save_capabilities
        caps = determine_capabilities()
        save_capabilities(caps)
    
    print(f"✅ Found {len(caps.wifi_adapters)} WiFi, {len(caps.ble_adapters)} BLE, {len(caps.ble_sniffers)} Sniffers\n")
    
    # Load modules
    print("🔧 Loading modules based on capabilities...")
    modules = load_modules(caps)
    
    enabled_modules = [m for m in modules.values() if m.enabled]
    disabled_modules = [m for m in modules.values() if not m.enabled]
    
    print(f"✅ Loaded {len(enabled_modules)}/{len(modules)} modules\n")
    
    # Show enabled modules
    print("=" * 70)
    print("✅ ENABLED MODULES")
    print("=" * 70)
    for module in enabled_modules:
        print(f"\n{module.name}")
        print(f"  {module.description}")
        print(f"  Commands: {', '.join(module.commands)}")
    
    # Show disabled modules
    if disabled_modules:
        print("\n" + "=" * 70)
        print("❌ DISABLED MODULES (Missing Hardware)")
        print("=" * 70)
        for module in disabled_modules:
            print(f"\n{module.name}")
            print(f"  Requires: {', '.join(module.requires)}")
            print(f"  Commands: {', '.join(module.commands)}")
    
    # Show command router info
    print("\n" + "=" * 70)
    print("🎯 COMMAND ROUTER")
    print("=" * 70)
    router = CommandRouter(modules)
    print(f"\nAvailable commands: {len(router.available_commands)}")
    print(f"Unavailable commands: {len(router.unavailable_commands)}")
    
    # Test some commands
    print("\n📝 Testing command availability:")
    test_commands = ['/ble', '/wifi', '/investigate', '/pineapple', '/devices']
    for cmd in test_commands:
        if router.is_command_available(cmd):
            print(f"  ✅ {cmd} - Available")
        else:
            reason = router.get_unavailable_reason(cmd)
            suggestion = router.suggest_hardware(cmd)
            print(f"  ❌ {cmd} - {reason}")
            if suggestion:
                print(f"     💡 Need: {suggestion}")
    
    print()
