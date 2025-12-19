# 02 - Implementation Guide

**Document:** Step-by-step build guide for agents  
**Status:** Ready for implementation  
**Created:** 2025-12-03  

---

## Overview

This guide provides exact steps for implementing the Device Identity & Friends system. Follow phases in order. Each phase builds on the previous.

**Target:** Le Potato (ARM64, Armbian)  
**SSH:** `sshpass -p '0pH@n1m' ssh root@100.72.32.3`  
**Deploy Path:** `/opt/netpet/`  
**Database:** `/opt/netpet/db/grimoire.db`

---

## Pre-Implementation Checklist

Before starting, verify:

```bash
# SSH to Le Potato
sshpass -p '0pH@n1m' ssh root@100.72.32.3

# Check Python version (need 3.8+)
python3 --version

# Check existing NetPet service
systemctl status netpet-telegram

# Check database exists
ls -la /opt/netpet/db/grimoire.db

# Check what's currently plugged in
lsusb
ls /dev/tty*
```

---

## Phase 1: USB Serial Foundation

### Step 1.1: Install pyusb

```bash
# On Le Potato
pip3 install pyusb

# Also need libusb
apt-get install -y libusb-1.0-0-dev

# Test pyusb works
python3 -c "import usb.core; print('pyusb OK')"
```

### Step 1.2: Create USB Identity Module

Create `/opt/netpet/core/identity/usb_identity.py`:

```python
"""
USB Identity Module - Read USB serial numbers

This is the FOUNDATION of persistent device identity.
USB serial numbers NEVER change.
"""
import usb.core
import usb.util
from typing import Optional, Dict, List

class USBIdentity:
    """Read USB device serial numbers and identifiers"""
    
    # Known friend USB IDs
    KNOWN_FRIENDS = {
        (0x0483, 0x5740): {'type': 'flipper', 'name': 'Flipper Zero', 'emoji': '🐬'},
        (0x303a, 0x1001): {'type': 'bruce', 'name': 'Bruce (T-Embed)', 'emoji': '🦈'},
        (0x1d50, 0x6089): {'type': 'hackrf', 'name': 'HackRF PortaPack', 'emoji': '📡'},
        (0x1d50, 0x605b): {'type': 'yardstick', 'name': 'YARD Stick One', 'emoji': '🦆'},
        (0x1d50, 0x6002): {'type': 'ubertooth', 'name': 'Ubertooth One', 'emoji': '🦷'},
    }
    
    @staticmethod
    def get_serial_number(device) -> Optional[str]:
        """Get USB serial number from device"""
        try:
            if device.iSerialNumber:
                return usb.util.get_string(device, device.iSerialNumber)
        except (usb.core.USBError, ValueError):
            pass
        return None
    
    @staticmethod
    def get_manufacturer(device) -> Optional[str]:
        """Get manufacturer string from device"""
        try:
            if device.iManufacturer:
                return usb.util.get_string(device, device.iManufacturer)
        except (usb.core.USBError, ValueError):
            pass
        return None
    
    @staticmethod
    def get_product(device) -> Optional[str]:
        """Get product string from device"""
        try:
            if device.iProduct:
                return usb.util.get_string(device, device.iProduct)
        except (usb.core.USBError, ValueError):
            pass
        return None
    
    @classmethod
    def scan_all(cls) -> List[Dict]:
        """Scan all USB devices and return info"""
        devices = []
        for dev in usb.core.find(find_all=True):
            info = {
                'vendor_id': hex(dev.idVendor),
                'product_id': hex(dev.idProduct),
                'serial': cls.get_serial_number(dev),
                'manufacturer': cls.get_manufacturer(dev),
                'product': cls.get_product(dev),
                'bus': dev.bus,
                'address': dev.address,
            }
            
            # Check if this is a known friend
            key = (dev.idVendor, dev.idProduct)
            if key in cls.KNOWN_FRIENDS:
                info.update(cls.KNOWN_FRIENDS[key])
                info['is_friend'] = True
            else:
                info['is_friend'] = False
            
            devices.append(info)
        return devices
    
    @classmethod
    def find_friends(cls) -> List[Dict]:
        """Find all connected friend devices"""
        return [d for d in cls.scan_all() if d.get('is_friend')]
    
    @classmethod
    def wait_for_friend(cls, friend_type: str = None, timeout: int = 60) -> Optional[Dict]:
        """Wait for a friend device to be plugged in"""
        import time
        start = time.time()
        initial_serials = {d['serial'] for d in cls.find_friends() if d['serial']}
        
        while time.time() - start < timeout:
            current = cls.find_friends()
            for friend in current:
                if friend['serial'] and friend['serial'] not in initial_serials:
                    if friend_type is None or friend.get('type') == friend_type:
                        return friend
            time.sleep(0.5)
        return None


# Test when run directly
if __name__ == '__main__':
    print("Scanning USB devices...")
    for dev in USBIdentity.scan_all():
        print(f"\n{dev.get('product', 'Unknown')}:")
        print(f"  Vendor: {dev['vendor_id']} Product: {dev['product_id']}")
        print(f"  Serial: {dev.get('serial', 'None')}")
        print(f"  Friend: {dev.get('is_friend', False)}")
```

### Step 1.3: Create Database Tables

Run this SQL on grimoire.db:

```sql
-- Device Anchors - THE persistent identity
CREATE TABLE IF NOT EXISTS device_anchors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT UNIQUE NOT NULL,
    anchor_type TEXT NOT NULL,
    anchor_value TEXT NOT NULL,
    device_class TEXT,
    friendly_name TEXT,
    emoji TEXT,
    profile_id INTEGER,
    confidence REAL DEFAULT 1.0,
    first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP,
    FOREIGN KEY (profile_id) REFERENCES user_profiles(id)
);

CREATE INDEX IF NOT EXISTS idx_anchors_uid ON device_anchors(uid);
CREATE INDEX IF NOT EXISTS idx_anchors_type ON device_anchors(anchor_type);

-- Device Identifiers - All MACs/IPs linked to an anchor
CREATE TABLE IF NOT EXISTS device_identifiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_id INTEGER NOT NULL,
    identifier_type TEXT NOT NULL,
    identifier_value TEXT NOT NULL,
    linked_by TEXT,
    confidence REAL DEFAULT 0.5,
    first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_seen TIMESTAMP,
    seen_count INTEGER DEFAULT 1,
    FOREIGN KEY (anchor_id) REFERENCES device_anchors(id) ON DELETE CASCADE,
    UNIQUE(identifier_type, identifier_value)
);

CREATE INDEX IF NOT EXISTS idx_identifiers_anchor ON device_identifiers(anchor_id);
CREATE INDEX IF NOT EXISTS idx_identifiers_value ON device_identifiers(identifier_value);

-- Friends table - Hardware friends with USB serial as anchor
CREATE TABLE IF NOT EXISTS friends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_id INTEGER NOT NULL,
    usb_serial TEXT UNIQUE,
    usb_vendor_id TEXT,
    usb_product_id TEXT,
    friend_type TEXT NOT NULL,
    firmware_version TEXT,
    connection_type TEXT,
    serial_port TEXT,
    baud_rate INTEGER DEFAULT 115200,
    capabilities TEXT,
    spells TEXT,
    is_connected INTEGER DEFAULT 0,
    last_command TEXT,
    last_response TEXT,
    last_activity TIMESTAMP,
    FOREIGN KEY (anchor_id) REFERENCES device_anchors(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_friends_type ON friends(friend_type);
CREATE INDEX IF NOT EXISTS idx_friends_connected ON friends(is_connected);
```

### Step 1.4: Create Friend Manager Module

Create `/opt/netpet/core/friends/friend_manager.py`:

```python
"""
Friend Manager - CRUD operations for hardware friends
"""
import sqlite3
from datetime import datetime
from typing import Optional, Dict, List
import sys
sys.path.insert(0, '/opt/netpet')

from core.identity.usb_identity import USBIdentity

DB_PATH = '/opt/netpet/db/grimoire.db'

def generate_uid(serial: str) -> str:
    """Generate 4-char UID from serial number"""
    import hashlib
    return hashlib.md5(serial.encode()).hexdigest()[:4].upper()

def pair_friend(friend_type: str = None, timeout: int = 60) -> Optional[Dict]:
    """
    Wait for a friend device to be plugged in and register it.
    Returns the new friend record or None if timeout.
    """
    print(f"🔌 Waiting for {'any friend' if not friend_type else friend_type} device...")
    print(f"   Plug in your device within {timeout} seconds...")

    friend_data = USBIdentity.wait_for_friend(friend_type, timeout)

    if not friend_data:
        return None

    if not friend_data.get('serial'):
        # No serial number - can't create permanent identity
        return {'error': 'Device has no USB serial number'}

    # Generate UID from serial
    uid = generate_uid(friend_data['serial'])

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # Check if already registered
        cursor.execute('SELECT id FROM friends WHERE usb_serial = ?', (friend_data['serial'],))
        existing = cursor.fetchone()

        if existing:
            # Update last_seen and return existing
            cursor.execute('''
                UPDATE friends SET is_connected = 1, last_activity = ?
                WHERE usb_serial = ?
            ''', (datetime.now().isoformat(), friend_data['serial']))
            conn.commit()
            return {'status': 'already_registered', 'uid': uid, **friend_data}

        # Create device anchor first
        cursor.execute('''
            INSERT INTO device_anchors (uid, anchor_type, anchor_value, device_class, friendly_name, emoji)
            VALUES (?, 'usb_serial', ?, 'friend', ?, ?)
        ''', (uid, friend_data['serial'], friend_data.get('name', 'Unknown Friend'), friend_data.get('emoji', '🔧')))

        anchor_id = cursor.lastrowid

        # Create friend record
        capabilities = '["serial"]'  # Default capability
        if friend_data.get('type') == 'flipper':
            capabilities = '["subghz", "nfc", "rfid", "ir", "ble", "gpio"]'
        elif friend_data.get('type') == 'bruce':
            capabilities = '["subghz", "wifi", "ir"]'
        elif friend_data.get('type') == 'hackrf':
            capabilities = '["spectrum", "replay", "1mhz_6ghz"]'
        elif friend_data.get('type') == 'yardstick':
            capabilities = '["subghz", "300_928mhz"]'

        cursor.execute('''
            INSERT INTO friends (
                anchor_id, usb_serial, usb_vendor_id, usb_product_id,
                friend_type, capabilities, is_connected, last_activity
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
        ''', (
            anchor_id,
            friend_data['serial'],
            friend_data['vendor_id'],
            friend_data['product_id'],
            friend_data.get('type', 'unknown'),
            capabilities,
            datetime.now().isoformat()
        ))

        conn.commit()

        return {
            'status': 'registered',
            'uid': uid,
            'anchor_id': anchor_id,
            **friend_data
        }

    except Exception as e:
        conn.rollback()
        return {'error': str(e)}
    finally:
        conn.close()

def get_friends(connected_only: bool = False) -> List[Dict]:
    """Get all registered friends"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    query = '''
        SELECT f.*, a.uid, a.friendly_name, a.emoji
        FROM friends f
        JOIN device_anchors a ON f.anchor_id = a.id
    '''
    if connected_only:
        query += ' WHERE f.is_connected = 1'

    cursor.execute(query)
    friends = [dict(row) for row in cursor.fetchall()]
    conn.close()

    return friends

def get_friend_by_name(name: str) -> Optional[Dict]:
    """Get friend by name or UID"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute('''
        SELECT f.*, a.uid, a.friendly_name, a.emoji
        FROM friends f
        JOIN device_anchors a ON f.anchor_id = a.id
        WHERE LOWER(a.friendly_name) = LOWER(?) OR LOWER(a.uid) = LOWER(?)
    ''', (name, name))

    row = cursor.fetchone()
    conn.close()

    return dict(row) if row else None

def rename_friend(name: str, new_name: str) -> bool:
    """Rename a friend"""
    friend = get_friend_by_name(name)
    if not friend:
        return False

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE device_anchors SET friendly_name = ? WHERE id = ?
    ''', (new_name, friend['anchor_id']))
    conn.commit()
    conn.close()
    return True

def set_friend_emoji(name: str, emoji: str) -> bool:
    """Set friend's emoji"""
    friend = get_friend_by_name(name)
    if not friend:
        return False

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE device_anchors SET emoji = ? WHERE id = ?
    ''', (emoji, friend['anchor_id']))
    conn.commit()
    conn.close()
    return True
```

### Step 1.5: Add /friend Command to Telegram Bot

Add to `telegram_bot_potato.py`:

```python
# Near top of file, add import
sys.path.insert(0, '/opt/netpet')
from core.friends.friend_manager import (
    pair_friend, get_friends, get_friend_by_name,
    rename_friend, set_friend_emoji
)

# Add command handler
async def cmd_friend(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /friend command"""
    args = context.args if context.args else []

    if not args:
        # List all friends
        friends = get_friends()
        if not friends:
            await update.message.reply_text(
                "🔧 No friends registered yet.\n\n"
                "Use `/friend pair` to register a device."
            )
            return

        lines = ["🔧 **Your Friends**\n"]
        for f in friends:
            status = "🟢" if f['is_connected'] else "⚫"
            emoji = f.get('emoji', '🔧')
            name = f.get('friendly_name', 'Unknown')
            uid = f.get('uid', '????')
            ftype = f.get('friend_type', 'unknown')
            lines.append(f"{status} {emoji} **{name}** [{uid}] - {ftype}")

        await update.message.reply_text('\n'.join(lines), parse_mode='Markdown')
        return

    subcommand = args[0].lower()

    if subcommand == 'pair':
        # Pair a new friend
        friend_type = args[1].lower() if len(args) > 1 else None
        await update.message.reply_text(
            f"🔌 Plug in your {friend_type or 'friend'} device now...\n"
            "Waiting 60 seconds..."
        )

        result = pair_friend(friend_type, timeout=60)

        if not result:
            await update.message.reply_text("⏰ Timeout - no new device detected.")
            return

        if result.get('error'):
            await update.message.reply_text(f"❌ Error: {result['error']}")
            return

        if result.get('status') == 'already_registered':
            await update.message.reply_text(
                f"✅ **{result.get('name')}** already registered!\n"
                f"UID: `{result.get('uid')}`"
            , parse_mode='Markdown')
            return

        emoji = result.get('emoji', '🔧')
        await update.message.reply_text(
            f"✅ **Friend Registered!**\n\n"
            f"{emoji} **{result.get('name')}**\n"
            f"UID: `{result.get('uid')}`\n"
            f"Serial: `{result.get('serial')}`\n\n"
            f"Use `/play {result.get('type')}` to interact!"
        , parse_mode='Markdown')

    elif subcommand == 'info':
        if len(args) < 2:
            await update.message.reply_text("Usage: `/friend info <name>`")
            return

        friend = get_friend_by_name(args[1])
        if not friend:
            await update.message.reply_text(f"❌ Friend '{args[1]}' not found.")
            return

        emoji = friend.get('emoji', '🔧')
        await update.message.reply_text(
            f"{emoji} **{friend.get('friendly_name')}** [{friend.get('uid')}]\n\n"
            f"Type: {friend.get('friend_type')}\n"
            f"Serial: `{friend.get('usb_serial')}`\n"
            f"USB: {friend.get('usb_vendor_id')}:{friend.get('usb_product_id')}\n"
            f"Capabilities: {friend.get('capabilities')}\n"
            f"Connected: {'🟢 Yes' if friend.get('is_connected') else '⚫ No'}"
        , parse_mode='Markdown')

    elif subcommand == 'rename':
        if len(args) < 3:
            await update.message.reply_text("Usage: `/friend rename <old> <new>`")
            return

        if rename_friend(args[1], args[2]):
            await update.message.reply_text(f"✅ Renamed to **{args[2]}**", parse_mode='Markdown')
        else:
            await update.message.reply_text(f"❌ Friend '{args[1]}' not found.")

    elif subcommand == 'emoji':
        if len(args) < 3:
            await update.message.reply_text("Usage: `/friend emoji <name> <emoji>`")
            return

        if set_friend_emoji(args[1], args[2]):
            await update.message.reply_text(f"✅ Set emoji to {args[2]}")
        else:
            await update.message.reply_text(f"❌ Friend '{args[1]}' not found.")

    else:
        await update.message.reply_text(
            "**Friend Commands:**\n"
            "`/friend` - List all friends\n"
            "`/friend pair [type]` - Pair new device\n"
            "`/friend info <name>` - Show friend details\n"
            "`/friend rename <old> <new>` - Rename\n"
            "`/friend emoji <name> <emoji>` - Set emoji"
        , parse_mode='Markdown')

# Add to command handlers (in the main setup)
application.add_handler(CommandHandler("friend", cmd_friend))
```

---

## Phase 2: Friend Connectivity (/play)

### Step 2.1: Install Additional Libraries

```bash
pip3 install pyserial
pip3 install flipperzero-protobuf  # For Flipper RPC
pip3 install rfcat-mirror          # For YARD Stick (maintained fork)
```

### Step 2.2: Create Device Interface Modules

Create `/opt/netpet/core/friends/flipper.py`:

```python
"""
Flipper Zero Interface

Supports both CLI commands (simple) and RPC protocol (advanced).
CLI is simpler and works with all firmware versions.
"""
import serial
import time
from typing import Optional, Dict, List

class FlipperInterface:
    """Interface for Flipper Zero via USB serial"""

    def __init__(self, port: str = '/dev/ttyACM0', baud: int = 115200):
        self.port = port
        self.baud = baud
        self.serial = None

    def connect(self) -> bool:
        """Open serial connection"""
        try:
            self.serial = serial.Serial(self.port, self.baud, timeout=2)
            time.sleep(0.5)  # Wait for device to be ready
            return True
        except Exception as e:
            print(f"Connection failed: {e}")
            return False

    def disconnect(self):
        """Close serial connection"""
        if self.serial:
            self.serial.close()
            self.serial = None

    def send_command(self, cmd: str) -> str:
        """Send CLI command and get response"""
        if not self.serial:
            return "Not connected"

        try:
            # Clear buffer
            self.serial.reset_input_buffer()

            # Send command (Flipper uses \r\n or just \n)
            self.serial.write(f"{cmd}\n".encode())
            self.serial.flush()

            # Read response (wait for prompt)
            time.sleep(0.5)
            response = self.serial.read(4096).decode('utf-8', errors='replace')

            return response.strip()
        except Exception as e:
            return f"Error: {e}"

    def get_info(self) -> Dict:
        """Get device info"""
        if not self.connect():
            return {'error': 'Connection failed'}

        try:
            info = {
                'device_info': self.send_command('device_info'),
                'power_info': self.send_command('power info'),
            }
            return info
        finally:
            self.disconnect()

    def scan_subghz(self, frequency: int = 433920000) -> str:
        """Start SubGHz scan"""
        if not self.connect():
            return "Connection failed"

        try:
            # SubGHz CLI commands
            result = self.send_command(f'subghz rx {frequency}')
            return result
        finally:
            self.disconnect()

    def scan_nfc(self) -> str:
        """Start NFC scan"""
        if not self.connect():
            return "Connection failed"

        try:
            result = self.send_command('nfc detect')
            return result
        finally:
            self.disconnect()

    def storage_list(self, path: str = '/ext') -> str:
        """List files on SD card"""
        if not self.connect():
            return "Connection failed"

        try:
            result = self.send_command(f'storage list {path}')
            return result
        finally:
            self.disconnect()


# Spells available for Flipper
FLIPPER_SPELLS = {
    'info': {
        'description': 'Get device info',
        'method': 'get_info',
        'args': []
    },
    'scan subghz': {
        'description': 'Scan SubGHz frequencies',
        'method': 'scan_subghz',
        'args': ['frequency']
    },
    'scan nfc': {
        'description': 'Scan for NFC tags',
        'method': 'scan_nfc',
        'args': []
    },
    'ls': {
        'description': 'List files on SD card',
        'method': 'storage_list',
        'args': ['path']
    }
}
```

Create `/opt/netpet/core/friends/bruce.py`:

```python
"""
Bruce (T-Embed CC1101) Interface

NOTE: Bruce firmware varies! This assumes Marauder-like serial commands.
Other firmwares (Nemo, stock) may use different protocols.
"""
import serial
import time
from typing import Optional, Dict

class BruceInterface:
    """Interface for Bruce/T-Embed via USB serial"""

    def __init__(self, port: str = '/dev/ttyUSB0', baud: int = 115200):
        self.port = port
        self.baud = baud
        self.serial = None

    def connect(self) -> bool:
        """Open serial connection"""
        try:
            self.serial = serial.Serial(self.port, self.baud, timeout=2)
            time.sleep(0.5)
            return True
        except Exception as e:
            print(f"Connection failed: {e}")
            return False

    def disconnect(self):
        """Close serial connection"""
        if self.serial:
            self.serial.close()
            self.serial = None

    def send_command(self, cmd: str) -> str:
        """Send command and get response"""
        if not self.serial:
            return "Not connected"

        try:
            self.serial.reset_input_buffer()
            # Marauder uses \r\n
            self.serial.write(f"{cmd}\r\n".encode())
            self.serial.flush()

            time.sleep(1)  # Marauder can be slow
            response = self.serial.read(4096).decode('utf-8', errors='replace')

            return response.strip()
        except Exception as e:
            return f"Error: {e}"

    def get_info(self) -> Dict:
        """Get device info (if supported by firmware)"""
        if not self.connect():
            return {'error': 'Connection failed'}

        try:
            # Try common info commands
            return {
                'version': self.send_command('version'),
            }
        finally:
            self.disconnect()

    def scan_wifi(self) -> str:
        """Scan WiFi networks (Marauder command)"""
        if not self.connect():
            return "Connection failed"

        try:
            # This is Marauder-specific!
            result = self.send_command('SCAN_WIFI')
            return result
        finally:
            self.disconnect()

    def scan_ble(self) -> str:
        """Scan BLE devices (if firmware supports)"""
        if not self.connect():
            return "Connection failed"

        try:
            result = self.send_command('SCAN_BLE')
            return result
        finally:
            self.disconnect()


# Spells available for Bruce (Marauder firmware)
BRUCE_SPELLS = {
    'info': {
        'description': 'Get device info',
        'method': 'get_info',
        'args': []
    },
    'scan wifi': {
        'description': 'Scan WiFi networks',
        'method': 'scan_wifi',
        'args': [],
        'note': 'Marauder firmware only'
    },
    'scan ble': {
        'description': 'Scan BLE devices',
        'method': 'scan_ble',
        'args': [],
        'note': 'Marauder firmware only'
    }
}
```

### Step 2.3: Add /play Command

Add to `telegram_bot_potato.py`:

```python
from core.friends.flipper import FlipperInterface, FLIPPER_SPELLS
from core.friends.bruce import BruceInterface, BRUCE_SPELLS

async def cmd_play(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /play command - interact with friends"""
    args = context.args if context.args else []

    if not args:
        # Show available friends and their spells
        friends = get_friends(connected_only=True)
        if not friends:
            await update.message.reply_text(
                "🎮 No friends connected!\n\n"
                "Plug in a friend device and use `/friend pair`"
            )
            return

        lines = ["🎮 **Available Friends**\n"]
        for f in friends:
            emoji = f.get('emoji', '🔧')
            name = f.get('friendly_name', 'Unknown')
            ftype = f.get('friend_type', 'unknown')
            lines.append(f"{emoji} **{name}** - `/play {ftype}`")

        await update.message.reply_text('\n'.join(lines), parse_mode='Markdown')
        return

    friend_name = args[0].lower()
    spell = ' '.join(args[1:]).lower() if len(args) > 1 else None

    # Find the friend
    friend = get_friend_by_name(friend_name)
    if not friend:
        # Try by type
        friends = get_friends()
        friend = next((f for f in friends if f.get('friend_type') == friend_name), None)

    if not friend:
        await update.message.reply_text(f"❌ Friend '{friend_name}' not found.")
        return

    ftype = friend.get('friend_type')
    port = friend.get('serial_port') or ('/dev/ttyACM0' if ftype == 'flipper' else '/dev/ttyUSB0')

    if not spell:
        # Show available spells for this friend
        spells = FLIPPER_SPELLS if ftype == 'flipper' else BRUCE_SPELLS if ftype == 'bruce' else {}
        lines = [f"🎮 **{friend.get('friendly_name')}** Spells:\n"]
        for name, info in spells.items():
            lines.append(f"• `/play {ftype} {name}` - {info['description']}")
        await update.message.reply_text('\n'.join(lines), parse_mode='Markdown')
        return

    # Execute the spell
    await update.message.reply_text(f"🔮 Casting `{spell}`...")

    try:
        if ftype == 'flipper':
            iface = FlipperInterface(port)
            if spell == 'info':
                result = iface.get_info()
            elif spell == 'scan nfc':
                result = iface.scan_nfc()
            elif spell.startswith('scan'):
                result = iface.scan_subghz()
            else:
                result = f"Unknown spell: {spell}"
        elif ftype == 'bruce':
            iface = BruceInterface(port)
            if spell == 'info':
                result = iface.get_info()
            elif spell == 'scan wifi':
                result = iface.scan_wifi()
            else:
                result = f"Unknown spell: {spell}"
        else:
            result = f"No interface for {ftype}"

        response = json.dumps(result, indent=2) if isinstance(result, dict) else str(result)
        await update.message.reply_text(f"✨ **Result:**\n```\n{response[:3500]}\n```", parse_mode='Markdown')
    except Exception as e:
        await update.message.reply_text(f"❌ Spell failed: {e}")

# Add handler
application.add_handler(CommandHandler("play", cmd_play))
```

---

## Phase 3: BLE Identity Resolution

### Step 3.1: Read BlueZ Bonding Data

Create `/opt/netpet/core/identity/ble_identity.py`:

```python
"""
BLE Identity - Read BlueZ bonding data and resolve random MACs via IRK
"""
import os
import configparser
from pathlib import Path
from typing import Dict, List, Optional

BLUETOOTH_DIR = '/var/lib/bluetooth'

def get_bonded_devices() -> List[Dict]:
    """Get all bonded BLE devices from BlueZ storage"""
    devices = []

    if not os.path.exists(BLUETOOTH_DIR):
        return devices

    for adapter in os.listdir(BLUETOOTH_DIR):
        if ':' not in adapter:
            continue

        adapter_path = Path(BLUETOOTH_DIR) / adapter
        for device_dir in adapter_path.iterdir():
            if not device_dir.is_dir() or ':' not in device_dir.name:
                continue

            info_file = device_dir / 'info'
            if info_file.exists():
                device = parse_info_file(info_file)
                device['mac'] = device_dir.name
                device['adapter'] = adapter
                devices.append(device)

    return devices

def parse_info_file(path: Path) -> Dict:
    """Parse BlueZ info file"""
    config = configparser.ConfigParser()
    config.read(path)

    info = {}
    if 'General' in config:
        info['name'] = config['General'].get('Name', '')
    if 'IdentityResolvingKey' in config:
        info['irk'] = config['IdentityResolvingKey'].get('Key', '')
    if 'LongTermKey' in config:
        info['ltk'] = config['LongTermKey'].get('Key', '')

    return info

def resolve_random_mac(random_mac: str, irk: str) -> bool:
    """Check if random MAC was generated with this IRK"""
    try:
        from Crypto.Cipher import AES
        mac_bytes = bytes.fromhex(random_mac.replace(':', ''))

        # Check if resolvable random address (bits 7-6 = 01)
        if (mac_bytes[0] & 0xC0) != 0x40:
            return False

        prand = mac_bytes[:3]
        hash_val = mac_bytes[3:]

        irk_bytes = bytes.fromhex(irk)
        cipher = AES.new(irk_bytes, AES.MODE_ECB)
        plaintext = b'\x00' * 13 + prand
        expected = cipher.encrypt(plaintext)[-3:]

        return hash_val == expected
    except:
        return False
```

### Step 3.2: Create Tables and Integrate

```sql
-- BLE Bonds table
CREATE TABLE IF NOT EXISTS ble_bonds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anchor_id INTEGER NOT NULL,
    public_address TEXT,
    irk TEXT,
    ltk TEXT,
    last_random_mac TEXT,
    bonded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (anchor_id) REFERENCES device_anchors(id) ON DELETE CASCADE
);
```

---

## Phase 4: Composite Fingerprinting

### Step 4.1: DHCP Passive Capture

```python
# core/identity/fingerprinter.py
from scapy.all import sniff, DHCP, Ether

def capture_dhcp_fingerprints(interface='eth0', timeout=60):
    """Passively capture DHCP fingerprints"""
    fingerprints = {}

    def process(pkt):
        if DHCP in pkt:
            mac = pkt[Ether].src.upper()
            for opt in pkt[DHCP].options:
                if isinstance(opt, tuple):
                    if opt[0] == 'param_req_list':
                        fingerprints[mac] = ','.join(str(x) for x in opt[1])

    sniff(filter='udp port 67 or 68', prn=process, iface=interface, timeout=timeout)
    return fingerprints
```

---

## Deployment

```bash
# SSH and install deps
ssh root@100.72.32.3 "pip3 install pyusb pyserial bleak pycryptodome"

# Create directories
ssh root@100.72.32.3 "mkdir -p /opt/netpet/core/{identity,friends}"

# Copy modules (from local)
scp -r core/identity/* root@100.72.32.3:/opt/netpet/core/identity/
scp -r core/friends/* root@100.72.32.3:/opt/netpet/core/friends/

# Run migrations
cat migrations/*.sql | ssh root@100.72.32.3 "sqlite3 /opt/netpet/db/grimoire.db"

# Deploy bot and restart
scp telegram_bot_potato.py root@100.72.32.3:/opt/netpet/scripts/telegram_bot.py
ssh root@100.72.32.3 "systemctl restart netpet-telegram"
```

---

## Test Commands

```
/friend              → List (empty initially)
/friend pair         → Plug in device, wait 60s
/friend pair flipper → Wait for Flipper specifically
/friend info ABCD    → Show friend details
/play flipper        → Show spells
/play flipper info   → Get device info
/nearby              → Scan for wild friends
```
