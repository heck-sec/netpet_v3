#!/usr/bin/env python3
"""
Test script for HackRF Friend
Run this to test HackRF functionality before integrating into NetPet
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from friends.hackrf_friend import HackRFFriend


def main():
    print("🔧 NetPet HackRF Friend Test\n")
    
    hackrf = HackRFFriend()
    
    # Test 1: Check connection
    print("Test 1: Checking HackRF connection...")
    if hackrf.check_connected():
        print(f"✅ HackRF connected! Serial: {hackrf.serial}\n")
    else:
        print("❌ HackRF not detected. Please connect it via USB.\n")
        return
    
    # Test 2: Get device info
    print("Test 2: Getting device info...")
    info = hackrf.get_info()
    if 'error' not in info:
        print(f"✅ Device: {info['device']}")
        print(f"   Serial: {info.get('serial', 'N/A')}")
        print(f"   Firmware: {info.get('firmware', 'N/A')}")
        print(f"   Part ID: {info.get('part_id', 'N/A')}\n")
    else:
        print(f"❌ Error: {info['error']}\n")
        return
    
    # Test 3: Quick frequency sweep
    print("Test 3: Quick frequency sweep (2.4-2.5 GHz WiFi band)...")
    print("This will take ~10 seconds...")
    
    sweep_result = hackrf.sweep(2400, 2500, duration=10)
    
    if sweep_result.get('status') == 'complete':
        print(f"✅ Sweep complete!")
        print(f"   Frequency range: {sweep_result['freq_min']}-{sweep_result['freq_max']} MHz")
        print(f"   Timestamp: {sweep_result['timestamp']}")
        
        # Show first few lines of output
        output_lines = sweep_result['output'].split('\n')[:5]
        print(f"   Output preview:")
        for line in output_lines:
            if line.strip():
                print(f"     {line}")
        print()
    else:
        print(f"❌ Sweep failed: {sweep_result.get('error', 'Unknown error')}\n")
    
    print("=" * 60)
    print("🎉 HackRF Friend is working!")
    print()
    print("Next steps:")
    print("  1. Try different frequency ranges")
    print("  2. Record RF signals with hackrf.record()")
    print("  3. Integrate into NetPet commands")
    print()
    print("Example commands to try manually:")
    print("  hackrf_sweep -f 88:108 -1          # FM radio band")
    print("  hackrf_sweep -f 433:434 -1         # 433 MHz (remotes)")
    print("  hackrf_sweep -f 2400:2500 -1       # WiFi 2.4 GHz")
    print("=" * 60)


if __name__ == '__main__':
    main()
