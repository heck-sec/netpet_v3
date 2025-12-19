#!/usr/bin/env python3
"""
NetPet BLE Scanner - Captures full advertisement data
Uses bleak to get company_id, manufacturer_data, service_uuids, tx_power
"""

import asyncio
import sqlite3
import json
import sys
from datetime import datetime
from pathlib import Path

DB_PATH = "/opt/netpet/db/grimoire.db"

async def scan_ble(duration: int = 10, verbose: bool = False) -> list:
    """Scan for BLE devices and return full advertisement data."""
    try:
        from bleak import BleakScanner
    except ImportError:
        print("❌ bleak not installed. Run: pip3 install bleak")
        return []
    
    if verbose:
        print(f"🔵 BLE scanning for {duration}s...")
    
    devices = await BleakScanner.discover(timeout=duration, return_adv=True)
    
    results = []
    for mac, (device, adv) in devices.items():
        # Get company ID from manufacturer data
        company_id = None
        mfr_data_hex = None
        if adv.manufacturer_data:
            company_id = list(adv.manufacturer_data.keys())[0]
            mfr_data_hex = list(adv.manufacturer_data.values())[0].hex()
        
        # Get service UUIDs as JSON list
        service_uuids = json.dumps(adv.service_uuids) if adv.service_uuids else None
        
        # Get real name (not MAC-formatted)
        name = device.name
        if name and name.replace('-', ':').upper() == mac.upper():
            name = None  # It's just the MAC reformatted
        
        results.append({
            'mac': mac.upper(),
            'name': name,
            'rssi': adv.rssi,
            'company_id': company_id,
            'manufacturer_data': mfr_data_hex,
            'service_uuids': service_uuids,
            'tx_power': adv.tx_power,
        })
        
        if verbose:
            cid_str = f"CID:{company_id}" if company_id else "no-cid"
            name_str = name[:20] if name else "(anon)"
            print(f"  {mac} {adv.rssi:>4}dB {cid_str:>10} {name_str}")
    
    if verbose:
        print(f"✅ Found {len(results)} devices")
    
    return results

def save_to_db(devices: list, adapter: str = "hci0"):
    """Save BLE scan results to database."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    now = datetime.now().isoformat()
    
    inserted = 0
    for dev in devices:
        cur.execute("""
            INSERT INTO ble_sightings 
            (mac, name, rssi, company_id, manufacturer_data, service_uuids, tx_power, seen_at, adapter)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            dev['mac'],
            dev['name'],
            dev['rssi'],
            dev['company_id'],
            dev['manufacturer_data'],
            dev['service_uuids'],
            dev['tx_power'],
            now,
            adapter
        ))
        inserted += 1
    
    conn.commit()
    conn.close()
    return inserted

def classify_by_company(company_id: int) -> tuple:
    """Look up company ID and return (name, device_type, emoji)."""
    company_file = Path("/opt/netpet/data/ble/company_ids.json")
    if not company_file.exists():
        return None, None, None
    
    with open(company_file) as f:
        data = json.load(f)
    
    cid_str = str(company_id)
    if cid_str in data.get('companies', {}):
        info = data['companies'][cid_str]
        name = info.get('short_name', info.get('name'))
        device_type = info.get('device_types', [None])[0]
        emoji = info.get('emoji', '📶')
        return name, device_type, emoji
    
    return None, None, None

async def main():
    import argparse
    parser = argparse.ArgumentParser(description='NetPet BLE Scanner')
    parser.add_argument('-t', '--time', type=int, default=10, help='Scan duration (seconds)')
    parser.add_argument('-v', '--verbose', action='store_true', help='Verbose output')
    parser.add_argument('--no-save', action='store_true', help='Do not save to database')
    parser.add_argument('--classify', action='store_true', help='Show classification info')
    args = parser.parse_args()
    
    devices = await scan_ble(args.time, args.verbose)
    
    if args.classify:
        print("\n📊 Classification Analysis:")
        for dev in devices:
            if dev['company_id']:
                mfr, dtype, emoji = classify_by_company(dev['company_id'])
                name = dev['name'] or dev['mac'][-8:]
                print(f"  {emoji or '?'} {name[:20]:<20} CID:{dev['company_id']:<5} = {mfr or 'Unknown'} ({dtype or 'unknown'})")
    
    if not args.no_save:
        count = save_to_db(devices)
        print(f"💾 Saved {count} devices to database")
    
    return devices

if __name__ == "__main__":
    asyncio.run(main())

