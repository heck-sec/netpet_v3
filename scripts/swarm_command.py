"""
Swarm Command Handler - Multi-device orchestration

Usage:
    /swarm           - Show swarm status and mode
    /swarm all       - Commands go to ALL nodes
    /swarm potato    - Commands only to Le Potato
    /swarm pi        - Commands only to Pi Zero
    /swarm <name>    - Commands to specific named node
    /nodes           - List all swarm nodes
    /nodes status    - Detailed node health
"""

import sqlite3
import socket
from datetime import datetime, timedelta
from typing import List, Callable, Optional, Dict

DB_PATH = "/opt/netpet/db/grimoire.db"

# Node name aliases
NODE_ALIASES = {
    'potato': 'le-potato',
    'lepotato': 'le-potato', 
    'le-potato': 'le-potato',
    'pi': 'pi-zero',
    'pizero': 'pi-zero',
    'pi-zero': 'pi-zero',
    'pi0': 'pi-zero',
    'swarm': 'swarm',  # Special: all nodes
    'all': 'swarm',
}


def get_current_node() -> str:
    """Get this device's node name"""
    hostname = socket.gethostname().lower()
    if 'potato' in hostname:
        return 'le-potato'
    elif 'pi' in hostname or 'zero' in hostname:
        return 'pi-zero'
    return hostname


def handle_swarm_command(args: List[str], send_msg: Callable, get_db: Callable) -> None:
    """Handle /swarm [all|potato|pi|<name>]"""
    conn = get_db()
    cursor = conn.cursor()
    current_node = get_current_node()
    
    if not args:
        # Show current mode
        cursor.execute("""
            SELECT value FROM settings WHERE key = 'swarm_mode'
        """)
        row = cursor.fetchone()
        current_mode = row[0] if row else 'swarm'
        
        mode_desc = {
            'swarm': '🐝 ALL nodes receive commands',
            'le-potato': '🥔 Only Le Potato receives commands',
            'pi-zero': '🥧 Only Pi Zero receives commands'
        }.get(current_mode, f'📍 Only {current_mode} receives commands')
        
        send_msg(
            f"🐝 <b>Swarm Mode:</b> <code>{current_mode}</code>\n"
            f"{mode_desc}\n\n"
            f"<b>You are on:</b> {current_node}\n\n"
            f"<b>Usage:</b>\n"
            f"/swarm all - All nodes\n"
            f"/swarm potato - Le Potato only\n"
            f"/swarm pi - Pi Zero only"
        )
        conn.close()
        return
    
    # Set new mode
    target = args[0].lower()
    resolved = NODE_ALIASES.get(target, target)
    
    cursor.execute("""
        INSERT INTO settings (key, value, updated_at)
        VALUES ('swarm_mode', ?, CURRENT_TIMESTAMP)
        ON CONFLICT(key) DO UPDATE SET
            value = excluded.value,
            updated_at = CURRENT_TIMESTAMP
    """, (resolved,))
    conn.commit()
    conn.close()
    
    emoji = {'swarm': '🐝', 'le-potato': '🥔', 'pi-zero': '🥧'}.get(resolved, '📍')
    
    if resolved == 'swarm':
        send_msg(f"{emoji} <b>Swarm mode:</b> Commands go to ALL nodes")
    else:
        send_msg(f"{emoji} <b>Target mode:</b> Commands go to <code>{resolved}</code> only")


def handle_nodes_command(args: List[str], send_msg: Callable, get_db: Callable) -> None:
    """Handle /nodes [status]"""
    conn = get_db()
    cursor = conn.cursor()
    current_node = get_current_node()
    
    # Get registered nodes
    cursor.execute("""
        SELECT node_name, node_type, last_heartbeat, capabilities, status
        FROM netpet_nodes
        ORDER BY node_type DESC, node_name
    """)
    nodes = cursor.fetchall()
    
    if not nodes:
        # Self-register this node
        _register_self(cursor, current_node)
        conn.commit()
        cursor.execute("SELECT node_name, node_type, last_heartbeat, capabilities, status FROM netpet_nodes")
        nodes = cursor.fetchall()
    
    now = datetime.now()
    detailed = args and args[0].lower() in ['status', 'health', '-v']
    
    msg = "🐝 <b>NetPet Swarm</b>\n\n"
    
    for name, node_type, heartbeat, caps, status in nodes:
        # Check if online (heartbeat within 5 min)
        is_current = (name == current_node)
        
        if heartbeat:
            try:
                hb_time = datetime.fromisoformat(heartbeat)
                age = now - hb_time
                online = age < timedelta(minutes=5)
            except:
                online = False
                age = None
        else:
            online = is_current
            age = None
        
        emoji = {'master': '🥔', 'scout': '🥧'}.get(node_type, '📍')
        status_icon = '🟢' if online else '🔴'
        current_marker = ' ← YOU' if is_current else ''
        
        msg += f"{emoji} <b>{name}</b> {status_icon}{current_marker}\n"
        
        if detailed:
            msg += f"   Type: {node_type}\n"
            if caps:
                msg += f"   Caps: {caps}\n"
            if age:
                msg += f"   Last seen: {_format_age(age)}\n"
        
        msg += "\n"
    
    # Show current mode
    cursor.execute("SELECT value FROM settings WHERE key = 'swarm_mode'")
    row = cursor.fetchone()
    mode = row[0] if row else 'swarm'
    msg += f"<b>Mode:</b> <code>{mode}</code>"
    
    conn.close()
    send_msg(msg)


def _register_self(cursor, node_name: str):
    """Register this node in the swarm"""
    node_type = 'master' if 'potato' in node_name else 'scout'
    caps = _detect_capabilities()
    
    cursor.execute("""
        INSERT INTO netpet_nodes (node_name, node_type, last_heartbeat, capabilities, status)
        VALUES (?, ?, CURRENT_TIMESTAMP, ?, 'online')
        ON CONFLICT(node_name) DO UPDATE SET
            last_heartbeat = CURRENT_TIMESTAMP,
            capabilities = excluded.capabilities,
            status = 'online'
    """, (node_name, node_type, caps))


def _detect_capabilities() -> str:
    """Detect what this node can do"""
    caps = []
    import shutil
    if shutil.which('hcitool') or shutil.which('bluetoothctl'):
        caps.append('ble')
    if shutil.which('iw') or shutil.which('iwlist'):
        caps.append('wifi')
    if shutil.which('rtl_433') or shutil.which('hackrf_info'):
        caps.append('rf')
    if shutil.which('zbdump') or shutil.which('zbwireshark'):
        caps.append('zigbee')
    return ','.join(caps) if caps else 'base'


def _format_age(delta: timedelta) -> str:
    """Format timedelta as human readable"""
    secs = int(delta.total_seconds())
    if secs < 60:
        return f"{secs}s ago"
    elif secs < 3600:
        return f"{secs // 60}m ago"
    else:
        return f"{secs // 3600}h ago"

