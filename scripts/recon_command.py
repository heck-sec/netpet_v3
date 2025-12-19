#!/usr/bin/env python3
"""
NetPet /recon command - Passive reconnaissance on known devices

Unlike /investigate (active scanning), /recon analyzes existing data:
  - Historical patterns
  - Location/network behavior  
  - Anomaly detection
  - Intel aggregation

Commands:
    /recon <uid>           - Full recon report
    /recon <uid> -h        - Historical data only
    /recon <uid> -l        - Location patterns
    /recon <uid> -n        - Network behavior
    /recon <uid> -a        - Anomaly detection
    /recon <uid> -A        - AI-enhanced analysis (send to Oracle)
"""
import sqlite3
from datetime import datetime, timedelta
from typing import List, Callable, Dict, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'


def handle_recon_command(args: List[str], send_msg: Callable, get_db: Callable) -> None:
    """Handle /recon command"""
    if not args:
        send_msg(
            "🔍 <b>Recon - Passive Intelligence</b>\n\n"
            "Usage: /recon &lt;uid&gt; [flags]\n\n"
            "<b>Flags:</b>\n"
            "  -h  Historical data\n"
            "  -l  Location patterns\n"
            "  -n  Network behavior\n"
            "  -a  Anomaly detection\n"
            "  -A  AI analysis (Oracle)\n\n"
            "<i>No flags = full report</i>"
        )
        return

    uid = args[0].upper()
    flags = ''.join(args[1:]).lower().replace('-', '')
    
    # AI flag check
    use_ai = 'A' in ''.join(args[1:])  # Case sensitive for AI
    
    # Get device
    device = _get_device_by_uid(uid)
    if not device:
        send_msg(f"❌ Device [{uid}] not found")
        return
    
    # Build report based on flags
    report_parts = []
    
    name = device.get('custom_name') or device.get('hostname') or device.get('vendor') or 'Unknown'
    report_parts.append(f"🔍 <b>Recon: {name}</b> [{uid}]\n")
    
    # Default to all if no specific flags
    show_all = not any(f in flags for f in ['h', 'l', 'n', 'a'])
    
    if show_all or 'h' in flags:
        report_parts.append(_get_historical(device))
    
    if show_all or 'l' in flags:
        report_parts.append(_get_location_patterns(device))
    
    if show_all or 'n' in flags:
        report_parts.append(_get_network_behavior(device))
    
    if show_all or 'a' in flags:
        report_parts.append(_get_anomalies(device))
    
    report = '\n'.join(report_parts)
    send_msg(report)
    
    # AI analysis if requested
    if use_ai:
        send_msg("🤖 Sending to Oracle for analysis...")
        _send_to_oracle(device, report, send_msg)


def _get_device_by_uid(uid: str) -> Optional[Dict]:
    """Get device by UID"""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # First get base device
        cursor.execute("SELECT * FROM devices WHERE uid = ?", (uid,))
        row = cursor.fetchone()
        if not row:
            conn.close()
            return None

        device = dict(row)
        device_id = device['id']  # Preserve the real device ID

        # Get optional details
        cursor.execute("SELECT * FROM device_details WHERE device_id = ?", (device_id,))
        details = cursor.fetchone()
        if details:
            details_dict = dict(details)
            details_dict.pop('id', None)  # Remove device_details id to not overwrite
            details_dict.pop('device_id', None)  # Already have it
            device.update(details_dict)

        cursor.execute("SELECT * FROM device_classifications WHERE device_id = ?", (device['id'],))
        classification = cursor.fetchone()
        if classification:
            device['device_type'] = classification['device_type']
            device['confidence'] = classification['confidence']

        cursor.execute("SELECT * FROM device_trust WHERE device_id = ?", (device['id'],))
        trust = cursor.fetchone()
        if trust:
            device['trust_level'] = trust['trust_level']

        conn.close()
        return device
    except Exception as e:
        return None


def _get_historical(device: Dict) -> str:
    """Get historical data for device"""
    lines = ["<b>📊 Historical Data</b>"]
    
    first = device.get('first_seen', 'Unknown')
    last = device.get('last_seen', 'Unknown')
    
    # Calculate time known
    try:
        first_dt = datetime.fromisoformat(first.replace('Z', '+00:00'))
        days_known = (datetime.now() - first_dt.replace(tzinfo=None)).days
        lines.append(f"  First seen: {first[:10]} ({days_known}d ago)")
    except:
        lines.append(f"  First seen: {first[:19] if first else 'Unknown'}")
    
    lines.append(f"  Last seen: {last[:19] if last else 'Unknown'}")
    
    # Get sighting count
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM device_sightings WHERE device_id = ?", (device['id'],))
        count = cursor.fetchone()[0]
        conn.close()
        lines.append(f"  Sightings: {count}")
    except:
        pass
    
    lines.append("")
    return '\n'.join(lines)


def _get_location_patterns(device: Dict) -> str:
    """Get location/network patterns"""
    lines = ["<b>📍 Location Patterns</b>"]
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Get networks seen on
        cursor.execute("""
            SELECT DISTINCT n.ssid, n.bssid, COUNT(*) as times
            FROM device_sightings ds
            JOIN networks n ON ds.network_id = n.id
            WHERE ds.device_id = ?
            GROUP BY n.id ORDER BY times DESC LIMIT 5
        """, (device['id'],))
        networks = cursor.fetchall()
        
        if networks:
            for ssid, bssid, times in networks:
                lines.append(f"  📶 {ssid or bssid[:8]} ({times}x)")
        else:
            lines.append("  No network history")
        
        conn.close()
    except:
        lines.append("  Unable to fetch location data")
    
    lines.append("")
    return '\n'.join(lines)


def _get_network_behavior(device: Dict) -> str:
    """Get network behavior patterns"""
    lines = ["<b>🌐 Network Behavior</b>"]
    has_data = False

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        # Get DNS queries if available
        try:
            cursor.execute("""
                SELECT domain, COUNT(*) as cnt
                FROM dns_queries
                WHERE device_id = ?
                GROUP BY domain ORDER BY cnt DESC LIMIT 5
            """, (device['id'],))
            dns = cursor.fetchall()

            if dns:
                has_data = True
                lines.append("  <i>Top DNS queries:</i>")
                for domain, cnt in dns:
                    lines.append(f"    • {domain} ({cnt}x)")
        except Exception:
            pass  # Table may not exist

        # Get port scan results if any
        try:
            cursor.execute("""
                SELECT ports, services, os_detection
                FROM investigation_results
                WHERE device_id = ?
                ORDER BY timestamp DESC LIMIT 1
            """, (device['id'],))
            inv = cursor.fetchone()

            if inv and inv[0]:
                has_data = True
                lines.append(f"  <i>Open ports:</i> {inv[0][:50]}")
        except Exception:
            pass  # Table may not exist

        conn.close()

        if not has_data:
            lines.append("  No network behavior data")
            lines.append("  <i>Run /investigate to collect</i>")

    except Exception:
        lines.append("  No network data available")

    lines.append("")
    return '\n'.join(lines)


def _get_anomalies(device: Dict) -> str:
    """Detect anomalies in device behavior"""
    lines = ["<b>⚠️ Anomaly Detection</b>"]
    anomalies = []

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        # Check for MAC randomization
        if device.get('vendor') and 'random' in device['vendor'].lower():
            anomalies.append("🎲 MAC randomization detected")

        # Check for unusual activity times
        cursor.execute("""
            SELECT strftime('%H', timestamp) as hour, COUNT(*)
            FROM device_sightings
            WHERE device_id = ?
            GROUP BY hour ORDER BY COUNT(*) DESC
        """, (device['id'],))
        hours = cursor.fetchall()

        if hours:
            late_night = sum(1 for h, c in hours if int(h) >= 2 and int(h) <= 5)
            if late_night > 0:
                anomalies.append("🌙 Active during unusual hours (2-5am)")

        # Check trust level vs behavior
        trust = device.get('trust_level')
        if trust == 'unknown' or not trust:
            anomalies.append("❓ Device not classified")

        # Check for long absence then return
        cursor.execute("""
            SELECT MAX(timestamp) as last,
                   julianday('now') - julianday(MAX(timestamp)) as days_ago
            FROM device_sightings WHERE device_id = ?
        """, (device['id'],))
        absence = cursor.fetchone()
        if absence and absence[1] and absence[1] > 7:
            anomalies.append(f"👻 Returned after {int(absence[1])}d absence")

        conn.close()

    except Exception:
        pass

    if anomalies:
        for a in anomalies:
            lines.append(f"  {a}")
    else:
        lines.append("  ✅ No anomalies detected")

    lines.append("")
    return '\n'.join(lines)


def _send_to_oracle(device: Dict, report: str, send_msg: Callable) -> None:
    """Send recon data to n8n Oracle for AI analysis"""
    try:
        import requests

        payload = {
            'command': 'recon',
            'device_uid': device.get('uid'),
            'device_name': device.get('custom_name') or device.get('hostname'),
            'device_type': device.get('device_type'),
            'report': report,
            'request': 'Analyze this device reconnaissance data. Identify security concerns, patterns, or recommendations.'
        }

        response = requests.post(
            'http://100.72.32.3:5678/webhook/netpet_ai',
            json=payload,
            timeout=30
        )

        if response.ok:
            result = response.json()
            ai_response = result.get('response', result.get('message', 'No analysis available'))
            send_msg(f"🤖 <b>Oracle Analysis:</b>\n\n{ai_response}")
        else:
            send_msg("⚠️ Oracle unavailable")

    except Exception as e:
        send_msg(f"⚠️ Could not reach Oracle: {str(e)[:50]}")
