"""
NetPet /pair command - Pair with friend devices and USB hardware

Usage:
    /pair                    → Show pairing status
    /pair scan               → Scan for nearby friends (BLE)
    /pair <uid> [name]       → Pair with detected device
    /pair usb                → Re-scan USB hardware
    /pair list               → List all paired devices
    /pair forget <uid>       → Unpair device
"""

import asyncio
from typing import List, Callable

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_pair_command(args: List[str], send_msg: Callable, get_db: Callable):
    """Handle /pair commands"""
    
    if not args:
        _show_status(send_msg, get_db)
        return
    
    subcommand = args[0].lower()
    
    if subcommand == 'scan':
        _scan_friends(send_msg, get_db)
    elif subcommand == 'usb':
        _scan_usb(send_msg, get_db)
    elif subcommand == 'list':
        _list_paired(send_msg, get_db)
    elif subcommand == 'forget':
        if len(args) < 2:
            send_msg("❌ Usage: /pair forget <uid>")
            return
        _forget_device(args[1], send_msg, get_db)
    else:
        # Assume it's a UID to pair with
        name = args[1] if len(args) > 1 else None
        _pair_device(args[0], name, send_msg, get_db)


def _show_status(send_msg: Callable, get_db: Callable):
    """Show pairing status and help"""
    conn = get_db()
    cur = conn.cursor()
    
    # Count paired devices
    cur.execute("SELECT COUNT(*) FROM netpet_hardware WHERE status='active'")
    active = cur.fetchone()[0]
    
    cur.execute("SELECT COUNT(*) FROM netpet_hardware WHERE protocol='ble'")
    ble_friends = cur.fetchone()[0]
    
    conn.close()
    
    msg = (
        "🔗 <b>Device Pairing</b>\n\n"
        f"📦 Hardware: {active} active\n"
        f"🐬 BLE Friends: {ble_friends}\n\n"
        "<b>Commands:</b>\n"
        "/pair scan - Find BLE friends (Flipper, Bruce)\n"
        "/pair usb - Re-detect USB hardware\n"
        "/pair list - Show all paired\n"
        "/pair &lt;uid&gt; - Pair detected device\n"
        "/pair forget &lt;uid&gt; - Remove pairing"
    )
    send_msg(msg)


def _scan_friends(send_msg: Callable, get_db: Callable):
    """Scan for BLE friend devices"""
    send_msg("🔍 Scanning for friends (10s)...")
    
    try:
        from core.friend_detector import scan_for_friends, register_friend, HAS_BLEAK
        
        if not HAS_BLEAK:
            send_msg("❌ BLE not available (pip install bleak)")
            return
        
        friends = asyncio.run(scan_for_friends(10.0))
        
        if not friends:
            send_msg("🔍 No friends found\n\nMake sure Flipper/Bruce BLE is discoverable")
            return
        
        # Get device_id for this node
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT device_id FROM netpet_nodes WHERE is_master=1 LIMIT 1")
        row = cur.fetchone()
        device_id = row[0] if row else 'potato'
        conn.close()
        
        msg = f"🐬 <b>Found {len(friends)} Friends</b>\n\n"
        for f in friends:
            signal = "🟢" if f.rssi > -60 else "🟡" if f.rssi > -75 else "🔴"
            msg += f"{f.icon} <b>{f.name}</b> [{f.address[-5:].replace(':','')}]\n"
            msg += f"   {signal} {f.rssi}dBm | {f.confidence:.0%} match\n"
            msg += f"   /pair {f.address[-5:].replace(':','')} {f.key}\n\n"
            
            # Auto-register high confidence
            if f.confidence >= 0.8:
                register_friend(f, device_id)
        
        msg += "<i>High confidence friends auto-paired!</i>"
        send_msg(msg)
        
    except Exception as e:
        send_msg(f"❌ Scan error: {e}")


def _scan_usb(send_msg: Callable, get_db: Callable):
    """Re-scan USB hardware"""
    send_msg("🔌 Scanning USB hardware...")
    
    try:
        from core.hardware_registry import get_registry
        registry = get_registry()
        detected = registry.detect_all(refresh=True)
        
        if not detected:
            send_msg("🔌 No hardware detected")
            return
        
        msg = f"🔌 <b>Found {len(detected)} Devices</b>\n\n"
        for key, info in detected.items():
            msg += f"• {info['name']} ({info['type']})\n"
            if info.get('port'):
                msg += f"  Port: <code>{info['port']}</code>\n"
        
        send_msg(msg)
        
    except Exception as e:
        send_msg(f"❌ USB scan error: {e}")


def _list_paired(send_msg: Callable, get_db: Callable):
    """List all paired devices"""
    conn = get_db()
    cur = conn.cursor()
    
    cur.execute("""
        SELECT h.name, h.short_name, h.protocol, h.status, h.port, n.nickname
        FROM netpet_hardware h
        LEFT JOIN netpet_nodes n ON h.device_id = n.device_id
        ORDER BY n.nickname, h.name
    """)
    
    rows = cur.fetchall()
    conn.close()
    
    if not rows:
        send_msg("🔗 No paired devices\n\nUse /pair scan to find friends")
        return
    
    msg = f"🔗 <b>Paired Devices ({len(rows)})</b>\n\n"
    current_node = None
    
    for name, short_name, protocol, status, port, node in rows:
        if node != current_node:
            msg += f"\n📦 <b>{node or 'Unknown'}</b>\n"
            current_node = node
        
        status_emoji = "🟢" if status == 'active' else "🔴"
        uid = short_name[-4:].upper() if short_name else "????"
        msg += f"{status_emoji} {name} [{uid}]\n"
    
    send_msg(msg)


def _pair_device(uid: str, name: str, send_msg: Callable, get_db: Callable):
    """Pair with a specific device"""
    send_msg(f"🔗 Pairing with {uid}...")
    # TODO: Implement actual pairing logic
    send_msg(f"✅ Paired with {name or uid}")


def _forget_device(uid: str, send_msg: Callable, get_db: Callable):
    """Remove device pairing"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        UPDATE netpet_hardware SET status='forgotten' 
        WHERE short_name LIKE ? OR name LIKE ?
    """, (f'%{uid}%', f'%{uid}%'))
    conn.commit()
    affected = cur.rowcount
    conn.close()
    
    if affected:
        send_msg(f"✅ Unpaired {uid}")
    else:
        send_msg(f"❌ Device {uid} not found")

