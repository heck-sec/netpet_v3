#!/usr/bin/env python3
"""
NetPet /link command - Link multiple signals to same physical device
WiFi MAC + BLE MAC + hostname = same device
"""
import sqlite3
from typing import Callable, List
from pathlib import Path

DB_PATH = Path("/opt/netpet/db/grimoire.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def normalize_mac(mac: str) -> str:
    """Normalize MAC to uppercase with colons"""
    mac = mac.upper().replace('-', ':').replace('.', ':')
    if ':' not in mac and len(mac) == 12:
        mac = ':'.join(mac[i:i+2] for i in range(0, 12, 2))
    return mac

def find_device_by_identifier(identifier: str):
    """Find device by UID, MAC, or partial match"""
    conn = get_db()
    identifier = identifier.upper()
    
    # Try UID first
    cursor = conn.execute("SELECT id, uid, mac, vendor, protocol FROM devices WHERE UPPER(uid) = ?", (identifier,))
    row = cursor.fetchone()
    if row:
        conn.close()
        return dict(row)
    
    # Try MAC (with or without colons)
    normalized = normalize_mac(identifier)
    cursor = conn.execute("SELECT id, uid, mac, vendor, protocol FROM devices WHERE UPPER(mac) = ? OR UPPER(mac) = ?", 
                         (identifier, normalized))
    row = cursor.fetchone()
    if row:
        conn.close()
        return dict(row)
    
    # Try partial MAC (last 4)
    cursor = conn.execute("SELECT id, uid, mac, vendor, protocol FROM devices WHERE UPPER(mac) LIKE ?", (f'%{identifier}',))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def handle_link(send_msg: Callable, args: str):
    """
    /link - Link multiple signals to same device
    
    Usage:
        /link                      - Show link help
        /link <uid1> <uid2>        - Link two devices (uid2 becomes signal of uid1)
        /link show <uid>           - Show all signals for a device
        /link unlink <uid>         - Remove signal link
    """
    parts = args.strip().split() if args.strip() else []
    
    if not parts:
        msg = "🔗 <b>Signal Linker</b>\n\n"
        msg += "Link WiFi + BLE + RF to same physical device\n\n"
        msg += "<b>Commands:</b>\n"
        msg += "/link &lt;primary&gt; &lt;secondary&gt; - Link devices\n"
        msg += "/link show &lt;uid&gt; - Show linked signals\n"
        msg += "/link unlink &lt;uid&gt; - Remove link\n"
        msg += "/link candidates - Show auto-detected candidates\n\n"
        msg += "<i>Example: /link ABC1 DEF2</i>\n"
        msg += "<i>Links DEF2's MAC as secondary signal of ABC1</i>"
        send_msg(msg)
        return
    
    subcmd = parts[0].lower()
    
    # Show linked signals
    if subcmd == 'show' and len(parts) >= 2:
        uid = parts[1].upper()
        device = find_device_by_identifier(uid)
        if not device:
            send_msg(f"❌ Device not found: {uid}")
            return

        conn = get_db()
        cursor = conn.execute("""
            SELECT signal_type, identifier, protocol, last_seen
            FROM device_signals WHERE device_id = ?
        """, (device['id'],))
        signals = [dict(r) for r in cursor.fetchall()]
        conn.close()

        msg = f"🔗 <b>Signals for [{device['uid']}]</b>\n"
        msg += f"Primary: {device['mac']} ({device['protocol']})\n\n"

        if signals:
            for s in signals:
                msg += f"• {s['signal_type'].upper()}: <code>{s['identifier']}</code>\n"
                if s['protocol']:
                    msg += f"  Protocol: {s['protocol']}\n"
        else:
            msg += "<i>No additional signals linked</i>"

        send_msg(msg)
        return
    
    # Show candidates
    if subcmd == 'candidates':
        conn = get_db()
        cursor = conn.execute("""
            SELECT d1.uid as uid1, d1.mac as mac1, d1.protocol as p1, d1.vendor as v1,
                   d2.uid as uid2, d2.mac as mac2, d2.protocol as p2, d2.vendor as v2
            FROM devices d1
            JOIN devices d2 ON d1.id < d2.id
            WHERE d1.vendor = d2.vendor AND d1.vendor IS NOT NULL
              AND d1.protocol != d2.protocol
              AND ABS(julianday(d1.last_seen) - julianday(d2.last_seen)) < 0.01
            LIMIT 10
        """)
        candidates = [dict(r) for r in cursor.fetchall()]
        conn.close()
        
        if not candidates:
            send_msg("🔗 <b>Link Candidates</b>\n\n<i>No candidates found</i>\n\nCandidates appear when WiFi+BLE devices from same vendor are seen together")
            return
        
        msg = "🔗 <b>Link Candidates</b>\n\n"
        for c in candidates:
            msg += f"• [{c['uid1']}] {c['p1']} ↔ [{c['uid2']}] {c['p2']}\n"
            msg += f"  Vendor: {c['v1']}\n"
            msg += f"  /link {c['uid1']} {c['uid2']}\n\n"
        send_msg(msg)
        return
    
    # Unlink
    if subcmd == 'unlink' and len(parts) >= 2:
        uid = parts[1].upper()
        conn = get_db()
        cursor = conn.execute("DELETE FROM device_signals WHERE mac_or_id LIKE ?", (f'%{uid}%',))
        deleted = cursor.rowcount
        conn.commit()
        conn.close()
        send_msg(f"🔗 Removed {deleted} signal link(s) for {uid}")
        return
    
    # Link two devices
    if len(parts) >= 2:
        primary_id = parts[0]
        secondary_id = parts[1]

        primary = find_device_by_identifier(primary_id)
        secondary = find_device_by_identifier(secondary_id)

        if not primary:
            send_msg(f"❌ Primary device not found: {primary_id}")
            return
        if not secondary:
            send_msg(f"❌ Secondary device not found: {secondary_id}")
            return

        # Link secondary's MAC as a signal of primary
        conn = get_db()
        conn.execute("""
            INSERT OR REPLACE INTO device_signals
            (device_id, signal_type, identifier, protocol, last_seen)
            VALUES (?, ?, ?, ?, datetime('now'))
        """, (primary['id'], secondary['protocol'] or 'unknown', secondary['mac'], secondary['protocol']))
        conn.commit()
        conn.close()

        msg = f"🔗 <b>Linked!</b>\n\n"
        msg += f"Primary: [{primary['uid']}] {primary['mac']}\n"
        msg += f"+ Signal: [{secondary['uid']}] {secondary['mac']} ({secondary['protocol']})\n\n"
        msg += f"<i>Use /link show {primary['uid']} to see all signals</i>"
        send_msg(msg)
        return

    send_msg("❌ Usage: /link <primary_uid> <secondary_uid>")

