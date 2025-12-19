"""
NetPet /enemy command
"""
import os
import time
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'

def handle_enemy_command(args: List[str], send_msg: Callable, get_db: Callable):
    """
    Handle /enemy command - Manage enemy/target devices

    Usage:
        /enemy add <uid|mac|name> [friendly_name]
        /enemy rm <uid|mac|name>
        /enemy list
    """
    if not args:
        send_msg(
            "❌ Usage:\n"
            "/enemy add &lt;uid&gt; [name]\n"
            "/enemy rm &lt;uid&gt;\n"
            "/enemy list"
        )
        return

    subcommand = args[0].lower()

    try:
        if subcommand == 'add':
            if len(args) < 2:
                send_msg("❌ Usage: /enemy add &lt;uid&gt; [name]")
                return

            identifier = args[1]
            friendly_name = ' '.join(args[2:]) if len(args) > 2 else None

            device = resolve_device(identifier)
            if not device:
                send_msg(f"❌ Device {identifier} not found")
                return

            device_id = device['id']
            mac = device['mac']
            uid = device.get('uid', mac[-4:].upper())

            conn = get_db()
            cursor = conn.cursor()

            # Check if relationship exists
            cursor.execute("SELECT friendly_name FROM device_relationships WHERE device_id = ?", (device_id,))
            existing = cursor.fetchone()

            old_name = existing[0] if existing else None

            # Upsert relationship
            cursor.execute("""
                INSERT INTO device_relationships (device_id, mac, relationship, confidence_bonus, pentest_allowed, alert_priority, friendly_name)
                VALUES (?, ?, 'enemy', 0.0, 1, 'high', ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    relationship = 'enemy',
                    confidence_bonus = 0.0,
                    pentest_allowed = 1,
                    alert_priority = 'high',
                    friendly_name = ?,
                    set_at = CURRENT_TIMESTAMP
            """, (device_id, mac, friendly_name, friendly_name))

            conn.commit()
            conn.close()

            message = f"⚠️ <b>Enemy Added</b>\n\n"
            message += f"<b>Device:</b> {uid}\n"
            message += f"<b>MAC:</b> <code>{mac}</code>\n"
            if friendly_name:
                if old_name and old_name != friendly_name:
                    message += f"<b>Name:</b> {friendly_name} <i>(was: {old_name})</i>\n"
                else:
                    message += f"<b>Name:</b> {friendly_name}\n"
            message += f"\n<b>Relationship:</b> Enemy/Target\n"
            message += f"<b>Confidence Bonus:</b> 0%\n"
            message += f"<b>Pen-test:</b> ✅ Encouraged\n"
            message += f"<b>Alerts:</b> 🚨 High priority\n"
            message += f"<b>Game Points:</b> HIGH rewards\n"

            if friendly_name:
                message += f"\n💡 You can now use <code>/investigate {friendly_name}</code>"

            send_msg(message)

        elif subcommand == 'rm':
            if len(args) < 2:
                send_msg("❌ Usage: /enemy rm &lt;uid|name&gt;")
                return

            identifier = args[1]
            device = resolve_device(identifier)
            if not device:
                send_msg(f"❌ Device {identifier} not found")
                return

            device_id = device['id']

            conn = get_db()
            cursor = conn.cursor()

            cursor.execute("DELETE FROM device_relationships WHERE device_id = ? AND relationship = 'enemy'", (device_id,))
            deleted = cursor.rowcount

            conn.commit()
            conn.close()

            if deleted:
                send_msg(f"✅ Removed {device.get('uid', 'device')} from enemies")
            else:
                send_msg(f"❌ {identifier} is not an enemy")

        elif subcommand == 'list':
            conn = get_db()
            cursor = conn.cursor()

            # NORMALIZED SCHEMA - join with device_details for custom_name
            cursor.execute("""
                SELECT d.uid, d.mac, m.custom_name, dr.friendly_name, d.vendor, d.last_seen, dr.game_points
                FROM devices d
                JOIN device_relationships dr ON d.id = dr.device_id
                LEFT JOIN device_details m ON d.id = m.device_id
                WHERE dr.relationship = 'enemy'
                ORDER BY dr.set_at DESC
            """)

            enemies = cursor.fetchall()
            conn.close()

            if not enemies:
                send_msg("No enemies yet. Use <code>/enemy add &lt;uid&gt; [name]</code>")
                return

            message = f"⚠️ <b>Enemies/Targets</b> ({len(enemies)})\n\n"

            for enemy in enemies:
                uid = enemy[0] or enemy[1][-4:].upper()
                name = enemy[3] or enemy[2] or "Unnamed"
                vendor = enemy[4] or "Unknown"
                points = enemy[6] or 0

                message += f"• {name} [{uid}]\n"
                message += f"  {vendor}"
                if points > 0:
                    message += f" | 🎯 {points} pts"
                message += f"\n\n"

            send_msg(message)

        else:
            send_msg(f"❌ Unknown subcommand: {subcommand}\n\nUse: add, rm, list")

    except Exception as e:
        send_msg(f"❌ Error: {e}")


