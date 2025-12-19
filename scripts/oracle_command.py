#!/usr/bin/env python3
"""
NetPet /oracle command - Gateway to Oracle engines
Backend intelligence: predictions, patterns, analysis, status

The Oracle sees all - it's the brain of NetPet analyzing patterns,
making predictions, and surfacing intelligence.

Usage:
    /oracle             - Show Oracle status
    /oracle predict     - What does Oracle predict for now?
    /oracle ble         - Analyze BLE devices with AI
    /oracle patterns    - Show detected behavioral patterns
    /oracle anomalies   - Show recent anomalies
    /oracle analyze <uid> - Deep analysis of specific device
"""

import sqlite3
from typing import List, Callable, Optional, Dict
from datetime import datetime, timedelta

DB_PATH = '/opt/netpet/db/grimoire.db'

# Try to import engines
try:
    from core.prediction_engine import PredictionEngine
    PREDICTION_AVAILABLE = True
except ImportError:
    PREDICTION_AVAILABLE = False

try:
    from core.intelligence_engine import IntelligenceEngine
    INTELLIGENCE_AVAILABLE = True
except ImportError:
    INTELLIGENCE_AVAILABLE = False

try:
    from core.confidence_engine import ConfidenceEngine
    CONFIDENCE_AVAILABLE = True
except ImportError:
    CONFIDENCE_AVAILABLE = False

try:
    from core.ble_classifier import get_classifier
    BLE_CLASSIFIER_AVAILABLE = True
except ImportError:
    BLE_CLASSIFIER_AVAILABLE = False


def handle_oracle_command(args: List[str], send_msg: Callable, get_db: Callable = None):
    """Handle /oracle command - gateway to backend intelligence"""
    
    if not args:
        _handle_status(send_msg)
        return
    
    subcmd = args[0].lower()
    
    if subcmd == 'status':
        _handle_status(send_msg)
    elif subcmd == 'predict':
        _handle_predict(args[1:], send_msg)
    elif subcmd == 'ble':
        _handle_ble_analysis(args[1:], send_msg)
    elif subcmd in ['patterns', 'pattern']:
        _handle_patterns(send_msg)
    elif subcmd in ['anomalies', 'anomaly']:
        _handle_anomalies(send_msg)
    elif subcmd == 'analyze':
        _handle_analyze(args[1:], send_msg)
    else:
        send_msg(
            "🔮 <b>Oracle Commands</b>\n\n"
            "/oracle - Status overview\n"
            "/oracle predict - Current predictions\n"
            "/oracle ble [limit] - Analyze BLE devices\n"
            "/oracle patterns - Behavioral patterns\n"
            "/oracle anomalies - Recent anomalies\n"
            "/oracle analyze &lt;uid&gt; - Deep device analysis"
        )


def _handle_status(send_msg: Callable):
    """Show Oracle status - what engines are active, what they're seeing"""
    msg = "🔮 <b>Oracle Status</b>\n\n"
    
    # Engine availability
    msg += "<b>Engines:</b>\n"
    msg += f"  {'✅' if PREDICTION_AVAILABLE else '❌'} PredictionEngine\n"
    msg += f"  {'✅' if INTELLIGENCE_AVAILABLE else '❌'} IntelligenceEngine\n"
    msg += f"  {'✅' if CONFIDENCE_AVAILABLE else '❌'} ConfidenceEngine\n"
    msg += f"  {'✅' if BLE_CLASSIFIER_AVAILABLE else '❌'} BLE Classifier\n\n"
    
    if PREDICTION_AVAILABLE:
        try:
            pe = PredictionEngine(DB_PATH)
            status = pe.get_status()
            
            msg += "<b>Prediction Status:</b>\n"
            msg += f"  📍 Location: {status.get('current_location', 'unknown')}\n"
            msg += f"  📊 Devices tracked: {status.get('devices_tracked', 0)}\n"
            msg += f"  📈 Predictions (24h): {status.get('predictions_24h', 0)}\n"
            
            avg_anomaly = status.get('avg_anomaly_score_24h', 0)
            if avg_anomaly > 50:
                msg += f"  ⚠️ Avg anomaly score: {avg_anomaly}% (HIGH)\n"
            elif avg_anomaly > 25:
                msg += f"  🟡 Avg anomaly score: {avg_anomaly}%\n"
            else:
                msg += f"  🟢 Avg anomaly score: {avg_anomaly}%\n"
            
            # Learning states
            for loc, state in status.get('learning_states', {}).items():
                mode = state.get('mode', 'unknown')
                if mode == 'learning':
                    samples = state.get('samples_collected', 0)
                    msg += f"  📚 {loc}: Learning ({samples} samples)\n"
                else:
                    msg += f"  ✅ {loc}: Active baseline\n"
        except Exception as e:
            msg += f"  ⚠️ Error getting prediction status: {e}\n"
    
    msg += "\n<i>Use /oracle predict for current predictions</i>"
    send_msg(msg)


def _handle_predict(args: List[str], send_msg: Callable):
    """Show current predictions from PredictionEngine"""
    if not PREDICTION_AVAILABLE:
        send_msg("❌ PredictionEngine not available")
        return
    
    try:
        pe = PredictionEngine(DB_PATH)
        prediction = pe.make_prediction()
        
        msg = "🔮 <b>Oracle Prediction</b>\n\n"
        
        status = prediction.get('status')
        if status == 'learning':
            samples = prediction.get('samples', 0)
            required = prediction.get('required', 168)
            pct = int((samples / required) * 100)
            msg += f"📚 <b>Learning Mode</b>\n"
            msg += f"   {samples}/{required} samples ({pct}%)\n"
            msg += f"   Need ~{(required - samples)} more hours\n\n"
            msg += "<i>Oracle is still learning your patterns.</i>"
        elif status == 'active':
            msg += f"📍 Location: {prediction.get('location', 'unknown')}\n"
            msg += f"⏰ Time slot: {prediction.get('hour', '?')}:00\n\n"
            
            expected = prediction.get('expected_devices', [])
            msg += f"<b>Expected devices:</b> {len(expected)}\n"
            for dev in expected[:10]:
                msg += f"  • {dev}\n"
            
            if len(expected) > 10:
                msg += f"  <i>...and {len(expected) - 10} more</i>\n"
        else:
            msg += f"Status: {prediction.get('message', 'Unknown')}"
        
        send_msg(msg)
    except Exception as e:
        send_msg(f"❌ Prediction error: {e}")


def _handle_ble_analysis(args: List[str], send_msg: Callable):
    """Analyze BLE devices with classifier - identify unknown devices"""
    if not BLE_CLASSIFIER_AVAILABLE:
        send_msg("❌ BLE Classifier not available")
        return
    
    limit = 20
    if args and args[0].isdigit():
        limit = min(int(args[0]), 50)
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # Get BLE devices ordered by signal strength
    cursor = conn.execute("""
        SELECT 
            bs.mac, bs.name, bs.rssi,
            MAX(bs.seen_at) as last_seen,
            COUNT(*) as sightings,
            d.uid as linked_uid,
            dc.device_type as current_type
        FROM ble_sightings bs
        LEFT JOIN devices d ON UPPER(bs.mac) = UPPER(d.mac)
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        GROUP BY bs.mac
        ORDER BY bs.rssi DESC
        LIMIT ?
    """, (limit,))
    
    devices = cursor.fetchall()
    conn.close()
    
    if not devices:
        send_msg("📱 No BLE devices to analyze")
        return
    
    classifier = get_classifier()
    
    msg = "🔮 <b>Oracle BLE Analysis</b>\n\n"
    
    identified = 0
    unknown = 0
    
    for dev in devices:
        mac = dev['mac']
        name = dev['name']
        rssi = dev['rssi']
        current_type = dev['current_type']
        uid = (dev['linked_uid'] or mac[-4:].replace(':', '')).upper()
        
        # Classify with Oracle
        result = classifier.classify(name, None, None, rssi)
        predicted_type = result.get('type', 'unknown')
        confidence = result.get('confidence', 0)
        emoji = result.get('emoji', '📶')
        display_name = result.get('display_name') or name or "Unknown"
        
        # Signal emoji
        def sig_emoji(r):
            if r is None: return "❓"
            if r > -50: return "🟢"
            if r > -70: return "🟡"
            if r > -85: return "🟠"
            return "🔴"
        
        sig = sig_emoji(rssi)
        rssi_str = f"{rssi}dB" if rssi else ""
        
        # Build analysis line
        if predicted_type != 'unknown' and confidence > 0.3:
            identified += 1
            conf_pct = int(confidence * 100)
            msg += f"{emoji} [{uid}] {display_name[:18]}\n"
            msg += f"   {sig} {rssi_str} → <b>{predicted_type}</b> ({conf_pct}%)\n"
        else:
            unknown += 1
            if unknown <= 5:  # Only show first 5 unknowns in detail
                msg += f"❓ [{uid}] {display_name[:18]} {rssi_str}\n"
    
    msg += f"\n<b>Summary:</b>\n"
    msg += f"  ✅ Identified: {identified}\n"
    msg += f"  ❓ Unknown: {unknown}\n"
    
    if unknown > 0:
        msg += "\n<i>Use /ble info &lt;mac&gt; to get service UUIDs</i>"
    
    send_msg(msg)


def _handle_patterns(send_msg: Callable):
    """Show detected behavioral patterns"""
    if not PREDICTION_AVAILABLE:
        send_msg("❌ PredictionEngine not available")
        return
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # Get device patterns
    cursor = conn.execute("""
        SELECT 
            dp.device_id,
            d.uid,
            dd.custom_name,
            dp.typical_hours,
            dp.typical_days,
            dp.appearance_count,
            dp.last_seen
        FROM device_patterns dp
        JOIN devices d ON dp.device_id = d.id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        ORDER BY dp.appearance_count DESC
        LIMIT 15
    """)
    
    patterns = cursor.fetchall()
    conn.close()
    
    if not patterns:
        send_msg("🔮 No behavioral patterns recorded yet.\n\nOracle needs time to learn.")
        return
    
    msg = "🔮 <b>Behavioral Patterns</b>\n\n"
    
    for p in patterns:
        uid = (p['uid'] or '????').upper()
        name = p['custom_name'] or uid
        count = p['appearance_count']
        
        # Parse typical hours/days
        hours = p['typical_hours'] or ''
        days = p['typical_days'] or ''
        
        msg += f"<b>{name}</b> [{uid}]\n"
        msg += f"   Seen {count}x"
        if hours:
            msg += f" | Hours: {hours[:20]}"
        msg += "\n"
    
    send_msg(msg)


def _handle_anomalies(send_msg: Callable):
    """Show recent anomalies detected by Oracle"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    cursor = conn.execute("""
        SELECT 
            detected_at,
            severity,
            anomaly_type,
            description,
            device_id
        FROM anomaly_log
        ORDER BY detected_at DESC
        LIMIT 15
    """)
    
    anomalies = cursor.fetchall()
    conn.close()
    
    if not anomalies:
        send_msg("🔮 <b>No anomalies detected</b>\n\n✅ All patterns normal")
        return
    
    msg = "🔮 <b>Recent Anomalies</b>\n\n"
    
    severity_emoji = {'low': '🟡', 'medium': '🟠', 'high': '🔴', 'critical': '💀'}
    
    for a in anomalies:
        emoji = severity_emoji.get(a['severity'], '⚪')
        time_str = a['detected_at'][:16] if a['detected_at'] else ''
        desc = (a['description'] or a['anomaly_type'] or 'Unknown')[:40]
        
        msg += f"{emoji} {desc}\n"
        msg += f"   <i>{time_str}</i>\n"
    
    send_msg(msg)


def _handle_analyze(args: List[str], send_msg: Callable):
    """Deep analysis of specific device using all Oracle engines"""
    if not args:
        send_msg("Usage: /oracle analyze &lt;uid&gt;")
        return
    
    uid = args[0].upper()
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # Find device by UID (case-insensitive)
    cursor = conn.execute("""
        SELECT d.*, dc.device_type, dc.confidence, dd.custom_name, dd.hostname
        FROM devices d
        LEFT JOIN device_classifications dc ON d.id = dc.device_id
        LEFT JOIN device_details dd ON d.id = dd.device_id
        WHERE UPPER(d.uid) = ? OR UPPER(d.mac) LIKE ?
        LIMIT 1
    """, (uid, f'%{uid}'))
    
    device = cursor.fetchone()
    
    if not device:
        conn.close()
        send_msg(f"❌ Device {uid} not found")
        return
    
    device_id = device['id']
    
    msg = f"🔮 <b>Oracle Analysis: {uid}</b>\n\n"
    
    # Basic info
    name = device['custom_name'] or device['hostname'] or device['device_type'] or 'Unknown'
    msg += f"<b>Name:</b> {name}\n"
    msg += f"<b>MAC:</b> <code>{device['mac']}</code>\n"
    if device['ip']:
        msg += f"<b>IP:</b> {device['ip']}\n"
    msg += f"<b>Type:</b> {device['device_type'] or 'unknown'}\n"
    msg += f"<b>Confidence:</b> {int((device['confidence'] or 0) * 100)}%\n\n"
    
    # Get signal history
    cursor.execute("""
        SELECT COUNT(*) as arp_count FROM arp_scans WHERE UPPER(mac) = UPPER(?)
    """, (device['mac'],))
    arp = cursor.fetchone()
    
    cursor.execute("""
        SELECT COUNT(*) as ble_count FROM ble_sightings WHERE UPPER(mac) = UPPER(?)
    """, (device['mac'],))
    ble = cursor.fetchone()
    
    cursor.execute("""
        SELECT COUNT(*) as wifi_count FROM wifi_scans WHERE UPPER(bssid) = UPPER(?)
    """, (device['mac'],))
    wifi = cursor.fetchone()
    
    msg += "<b>Signal History:</b>\n"
    if arp['arp_count'] > 0:
        msg += f"  📡 ARP: {arp['arp_count']} sightings\n"
    if ble['ble_count'] > 0:
        msg += f"  📱 BLE: {ble['ble_count']} sightings\n"
    if wifi['wifi_count'] > 0:
        msg += f"  📶 WiFi: {wifi['wifi_count']} sightings\n"
    
    # Pattern analysis if available
    cursor.execute("""
        SELECT * FROM device_patterns WHERE device_id = ?
    """, (device_id,))
    pattern = cursor.fetchone()
    
    if pattern:
        msg += "\n<b>Behavioral Pattern:</b>\n"
        msg += f"  Appearances: {pattern['appearance_count']}\n"
        if pattern['typical_hours']:
            msg += f"  Typical hours: {pattern['typical_hours'][:30]}\n"
    
    conn.close()
    
    msg += "\n<i>Use /investigate &lt;uid&gt; for active scanning</i>"
    send_msg(msg)

