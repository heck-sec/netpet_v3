#!/usr/bin/env python3
"""
NetPet Profile CLI
Create and manage user profiles on non-Telegram devices (Pi Zero, etc.)
"""

import sys
import os
import argparse
import getpass
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from core.profile_manager import ProfileManager


def create_profile(db_path: str):
    """Interactive profile creation"""
    print("\n🐾 NetPet Profile Creation\n")
    
    pm = ProfileManager(db_path)
    
    # Get username
    username = input("Username: ").strip()
    if not username:
        print("❌ Username required")
        return
    
    # Check if exists
    existing = pm.get_profile(username=username)
    if existing:
        print(f"⚠️  Profile '{username}' already exists")
        overwrite = input("Overwrite? (y/N): ").strip().lower()
        if overwrite != 'y':
            return
    
    # Get birth date (optional)
    print("\nBirth Date (optional, for zodiac/astrology features):")
    birth_month = input("  Month (1-12, or Enter to skip): ").strip()
    birth_day = None
    birth_year = None
    
    if birth_month:
        try:
            birth_month = int(birth_month)
            if birth_month < 1 or birth_month > 12:
                print("❌ Invalid month")
                return
            
            birth_day = int(input("  Day (1-31): ").strip())
            if birth_day < 1 or birth_day > 31:
                print("❌ Invalid day")
                return
            
            birth_year_input = input("  Year (optional): ").strip()
            if birth_year_input:
                birth_year = int(birth_year_input)
        except ValueError:
            print("❌ Invalid date")
            return
    else:
        birth_month = None
    
    # Get display name (optional)
    display_name = input("\nDisplay Name (optional): ").strip() or None
    
    # Get password (optional)
    print("\nPassword Protection (optional):")
    print("  Leave blank for no password")
    password = getpass.getpass("  Password: ").strip()
    
    # Get device ID
    device_id = input("\nDevice ID (potato/pizero/etc): ").strip() or "pizero"
    
    # Create profile
    try:
        user_id = pm.create_or_update_profile(
            username=username,
            birth_month=birth_month,
            birth_day=birth_day,
            birth_year=birth_year,
            display_name=display_name,
            device_id=device_id
        )
        
        # Set password if provided
        if password:
            pm.set_password(username, password)
        
        print(f"\n✅ Profile created successfully (ID: {user_id})")
        
        # Show profile
        profile = pm.get_profile(username=username)
        print(f"\n📋 Profile Details:")
        print(f"  Username: {profile['username']}")
        print(f"  Display Name: {profile.get('display_name', 'N/A')}")
        print(f"  Device: {profile['device_id']}")
        if profile.get('zodiac_sign'):
            print(f"  Zodiac: {profile['zodiac_sign']}")
        print(f"  Password Protected: {'Yes' if profile.get('password_hash') else 'No'}")
        
    except Exception as e:
        print(f"❌ Error creating profile: {e}")


def list_profiles(db_path: str):
    """List all profiles"""
    pm = ProfileManager(db_path)
    
    conn = pm.get_connection()
    cursor = conn.execute("SELECT * FROM user_profiles ORDER BY created_at DESC")
    profiles = cursor.fetchall()
    conn.close()
    
    if not profiles:
        print("\n📋 No profiles found")
        return
    
    print(f"\n📋 NetPet Profiles ({len(profiles)} total)\n")
    
    for profile in profiles:
        print(f"  • {profile['username']}")
        if profile.get('display_name'):
            print(f"    Name: {profile['display_name']}")
        print(f"    Device: {profile['device_id']}")
        if profile.get('zodiac_sign'):
            print(f"    Zodiac: {profile['zodiac_sign']}")
        print(f"    Created: {profile['created_at']}")
        print()


def sync_profile(db_path: str, username: str, target_device: str):
    """Sync profile to another device"""
    pm = ProfileManager(db_path)
    
    print(f"\n🔄 Syncing profile '{username}' to device '{target_device}'...")
    
    success = pm.sync_profile_to_device(username, target_device)
    
    if success:
        print(f"✅ Profile synced successfully")
    else:
        print(f"❌ Profile not found: {username}")


def main():
    parser = argparse.ArgumentParser(description="NetPet Profile CLI")
    parser.add_argument('--db', default='/opt/netpet/db/grimoire.db', help='Database path')
    
    subparsers = parser.add_subparsers(dest='command', help='Commands')
    
    # Create command
    subparsers.add_parser('create', help='Create new profile')
    
    # List command
    subparsers.add_parser('list', help='List all profiles')
    
    # Sync command
    sync_parser = subparsers.add_parser('sync', help='Sync profile to device')
    sync_parser.add_argument('--username', required=True, help='Username to sync')
    sync_parser.add_argument('--target', required=True, help='Target device ID')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    if args.command == 'create':
        create_profile(args.db)
    elif args.command == 'list':
        list_profiles(args.db)
    elif args.command == 'sync':
        sync_profile(args.db, args.username, args.target)


if __name__ == '__main__':
    main()
