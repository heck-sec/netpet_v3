#!/usr/bin/env python3
"""
NetPet Predict Command
Telegram handler for /predict command - behavioral prediction engine interface
"""

import sys
sys.path.insert(0, '/opt/netpet')

from core.prediction_engine import PredictionEngine


def handle_predict(send_msg, args: str):
    """
    Handle /predict command
    
    Usage:
        /predict              - Show current status and make prediction
        /predict status       - Show detailed status
        /predict anomalies    - Show recent anomalies
        /predict device <uid> - Show device patterns
        /predict rebuild      - Force rebuild baseline
        /predict learn        - Reset to learning mode
    """
    engine = PredictionEngine()
    parts = args.strip().lower().split() if args else []
    subcommand = parts[0] if parts else 'status'
    
    if subcommand == 'status':
        handle_status(send_msg, engine)
    elif subcommand == 'anomalies':
        handle_anomalies(send_msg, engine)
    elif subcommand == 'device' and len(parts) > 1:
        handle_device_pattern(send_msg, engine, parts[1])
    elif subcommand == 'rebuild':
        handle_rebuild(send_msg, engine)
    elif subcommand == 'learn':
        handle_learn_mode(send_msg, engine)
    else:
        # Default: show status and make prediction
        handle_status(send_msg, engine)


def handle_status(send_msg, engine: PredictionEngine):
    """Show prediction engine status"""
    status = engine.get_status()
    
    # Format learning states
    learning_info = ""
    for state in status.get('learning_states', []):
        mode_emoji = "📚" if state['mode'] == 'learning' else "🎯"
        samples = state.get('samples_collected', 0)
        required = state.get('min_samples_required', 168)
        pct = min(100, int(samples / required * 100)) if required else 0
        
        learning_info += f"\n{mode_emoji} <b>{state['location_id']}</b>: {state['mode']}"
        if state['mode'] == 'learning':
            learning_info += f" ({pct}% - {samples}/{required})"
    
    # Format anomaly counts
    anomalies = status.get('anomalies_24h', {})
    anomaly_text = ""
    if anomalies:
        for sev, count in sorted(anomalies.items(), key=lambda x: ['critical', 'high', 'medium', 'low', 'info'].index(x[0]) if x[0] in ['critical', 'high', 'medium', 'low', 'info'] else 5):
            emoji = {'critical': '🔴', 'high': '🟠', 'medium': '🟡', 'low': '🟢', 'info': 'ℹ️'}.get(sev, '⚪')
            anomaly_text += f"\n  {emoji} {sev}: {count}"
    else:
        anomaly_text = "\n  ✅ None"
    
    # Make a prediction
    prediction = engine.make_prediction()
    pred_text = ""
    
    if prediction.get('status') == 'learning':
        pred_text = f"\n📚 {prediction['message']}"
    elif prediction.get('status') == 'predicted':
        expected = prediction.get('expected_count', 0)
        devices = prediction.get('expected_devices', [])
        pred_text = f"\n🎯 Expecting {expected} devices this hour"
    elif prediction.get('status') == 'no_baseline':
        pred_text = f"\n⚠️ {prediction['message']}"
    
    msg = f"""🔮 <b>Prediction Engine</b>

<b>Locations:</b>{learning_info}

<b>Last 24h Stats:</b>
• Predictions: {status.get('predictions_24h', 0)}
• Avg anomaly score: {status.get('avg_anomaly_score_24h', 0)}
• Max anomaly score: {status.get('max_anomaly_score_24h', 0)}
• Devices tracked: {status.get('devices_tracked', 0)}

<b>Anomalies (24h):</b>{anomaly_text}

<b>Current Prediction:</b>{pred_text}
"""
    send_msg(msg)


def handle_anomalies(send_msg, engine: PredictionEngine):
    """Show recent anomalies"""
    anomalies = engine.get_recent_anomalies(limit=10)

    if not anomalies:
        send_msg("✅ No anomalies detected recently")
        return

    msg = "🚨 <b>Recent Anomalies</b>\n"

    for a in anomalies:
        emoji = {'critical': '🔴', 'high': '🟠', 'medium': '🟡', 'low': '🟢', 'info': 'ℹ️'}.get(a['severity'], '⚪')
        device_info = f"[{a['uid']}]" if a.get('uid') else ""
        name = a.get('custom_name') or device_info or "location-wide"
        uid = a.get('uid', '')

        msg += f"\n{emoji} <b>{a['severity'].upper()}</b> | {name}"
        msg += f"\n   {a['description']}"
        msg += f"\n   📅 {a['detected_at'][:16]}"

        # Show action hint for unclassified devices
        if uid and a.get('anomaly_type') in ('new_device', 'unexpected'):
            msg += f"\n   💡 <code>/classify {uid} &lt;type&gt; -p</code>\n"
        else:
            msg += "\n"

    msg += "\n<i>Tip: Classifying devices teaches the prediction engine what's expected</i>"
    send_msg(msg)


def handle_device_pattern(send_msg, engine: PredictionEngine, uid: str):
    """Show patterns for a device"""
    import sqlite3
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM devices WHERE UPPER(uid) = UPPER(?)", (uid,))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        send_msg(f"❌ Device [{uid}] not found")
        return
    
    device_id = row[0]
    pattern = engine.get_device_pattern(device_id)
    
    if not pattern.get('patterns'):
        send_msg(f"📊 No patterns recorded for [{uid}]")
        return
    
    days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    
    msg = f"📊 <b>Device [{uid}] Patterns</b>\n"
    msg += f"Total observations: {pattern.get('total_observations', 0)}\n"
    msg += f"Peak time: {pattern.get('peak_time', 'Unknown')}\n\n"
    msg += "<b>Top time slots:</b>\n"
    
    for p in pattern.get('patterns', [])[:5]:
        day = days[p['day_of_week']]
        hour = p['hour_of_day']
        count = p['appearance_count']
        signal = p.get('avg_signal')
        signal_text = f" ({signal} dBm)" if signal else ""
        msg += f"• {day} {hour:02d}:00 - {count} times{signal_text}\n"
    
    send_msg(msg)


def handle_rebuild(send_msg, engine: PredictionEngine):
    """Force rebuild baseline"""
    result = engine.force_baseline_rebuild()
    send_msg(f"🔧 Baseline rebuilt for {result['location']}")


def handle_learn_mode(send_msg, engine: PredictionEngine):
    """Reset to learning mode"""
    import sqlite3
    location = engine.get_current_location()
    conn = sqlite3.connect('/opt/netpet/db/grimoire.db')
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE learning_state SET mode = 'learning', samples_collected = 0, baseline_ready_at = NULL
        WHERE location_id = ?
    """, (location,))
    conn.commit()
    conn.close()
    send_msg(f"📚 Reset to learning mode for {location}")

