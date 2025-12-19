#!/usr/bin/env python3
"""
NetPet Modular System Test
Demonstrates the self-aware hardware detection and module loading
"""

import sys
import os

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from hardware_detector import determine_capabilities, print_capabilities, get_telegram_status
from module_loader import load_modules, CommandRouter, generate_telegram_help, get_system_status

def main():
    print("\n" + "=" * 70)
    print("🔮 NetPet Modular System Test")
    print("=" * 70)
    print("\nThis demonstrates NetPet's self-awareness and adaptive capabilities.\n")
    
    input("Press Enter to scan hardware...")
    
    # Step 1: Detect hardware
    print("\n📡 Step 1: Scanning hardware...\n")
    caps = determine_capabilities()
    print_capabilities(caps)
    
    input("\nPress Enter to load modules...")
    
    # Step 2: Load modules based on hardware
    print("\n🔧 Step 2: Loading modules based on detected hardware...\n")
    modules = load_modules(caps)
    
    enabled = [m for m in modules.values() if m.enabled]
    disabled = [m for m in modules.values() if not m.enabled]
    
    print(f"Loaded {len(enabled)}/{len(modules)} modules\n")
    
    print("✅ ENABLED MODULES:")
    for module in enabled:
        print(f"  • {module.name}")
        print(f"    Commands: {', '.join(module.commands)}")
    
    if disabled:
        print("\n❌ DISABLED MODULES:")
        for module in disabled:
            print(f"  • {module.name} - Missing: {', '.join(module.requires)}")
    
    input("\nPress Enter to test command routing...")
    
    # Step 3: Test command router
    print("\n🎯 Step 3: Testing command router...\n")
    router = CommandRouter(modules)
    
    test_commands = [
        '/help',
        '/wifi',
        '/ble',
        '/scan',
        '/devices',
        '/investigate AA:BB:CC:DD:EE:FF',
        '/pcap ble AA:BB:CC:DD:EE:FF',
        '/pineapple start',
        '/monitor on',
        '/mesh status'
    ]
    
    print("Testing commands:\n")
    for cmd in test_commands:
        base_cmd = cmd.split()[0]
        if router.is_command_available(base_cmd):
            print(f"  ✅ {cmd}")
        else:
            reason = router.get_unavailable_reason(base_cmd)
            suggestion = router.suggest_hardware(base_cmd)
            print(f"  ❌ {cmd}")
            if suggestion:
                print(f"     💡 {suggestion}")
    
    input("\nPress Enter to see Telegram messages...")
    
    # Step 4: Generate Telegram messages
    print("\n📱 Step 4: Telegram messages that would be sent...\n")
    
    print("─" * 70)
    print("/capabilities command output:")
    print("─" * 70)
    print(get_telegram_status(caps))
    
    print("\n" + "─" * 70)
    print("/help command output:")
    print("─" * 70)
    print(generate_telegram_help(modules))
    
    print("\n" + "─" * 70)
    print("/status command output:")
    print("─" * 70)
    print(get_system_status(modules, caps))
    
    # Step 5: Simulate adding hardware
    print("\n" + "=" * 70)
    print("🔮 What Happens When You Plug In New Hardware?")
    print("=" * 70)
    print()
    print("When you plug in a BLE adapter:")
    print("  1. Run: sudo python3 hardware_detector.py")
    print("  2. NetPet detects the new adapter")
    print("  3. Saves updated capabilities.json")
    print("  4. Restart bot or run: /reload")
    print("  5. New commands automatically available!")
    print()
    print("Commands that will enable when BLE adapter is added:")
    print("  • /ble - List BLE devices")
    print("  • /scan ble - Scan for BLE devices")
    print("  • /devices ble - Show BLE devices")
    print("  • /proximity <device> - Track device distance")
    print()
    
    print("=" * 70)
    print("✅ Test Complete!")
    print("=" * 70)
    print()
    print("📁 Files created:")
    print("  • hardware_detector.py - Hardware scanning")
    print("  • module_loader.py - Module management")
    print("  • capabilities.json - Saved capabilities (will be created)")
    print()
    print("🚀 Next: Integrate with telegram_bot_v3.py")
    print()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n👋 Test cancelled\n")
    except Exception as e:
        print(f"\n❌ Error: {e}\n")
