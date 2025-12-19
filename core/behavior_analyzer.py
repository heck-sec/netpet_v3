"""
Behavior Analyzer - Extract patterns from sightings data for n8n/AI

Analyzes:
- Time-of-day activity patterns
- Day-of-week patterns  
- Presence/absence patterns
- Activity frequency
"""
import sqlite3
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from collections import defaultdict

DB_PATH = "/opt/netpet/db/grimoire.db"


def get_device_behavior(mac: str = None, device_id: int = None, days: int = 30) -> Dict:
    """
    Get behavioral patterns for a device.
    
    Args:
        mac: Device MAC address
        device_id: Device ID (alternative to MAC)
        days: Number of days to analyze (default 30)
    
    Returns:
        Dictionary with behavioral patterns
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get device info
    if mac:
        cursor.execute("SELECT id, uid FROM devices WHERE UPPER(mac) = UPPER(?)", (mac,))
    elif device_id:
        cursor.execute("SELECT id, uid FROM devices WHERE id = ?", (device_id,))
    else:
        return {"error": "Must provide mac or device_id"}
    
    row = cursor.fetchone()
    if not row:
        return {"error": "Device not found"}
    
    dev_id, uid = row
    
    # Get sightings for analysis period
    cutoff = datetime.now() - timedelta(days=days)
    cursor.execute("""
        SELECT seen_at, rssi, interface, protocol
        FROM sightings
        WHERE device_id = ? AND seen_at >= ?
        ORDER BY seen_at
    """, (dev_id, cutoff.isoformat()))
    
    sightings = cursor.fetchall()
    conn.close()
    
    if not sightings:
        return {
            "uid": uid,
            "total_sightings": 0,
            "patterns": None,
            "summary": "No sightings in analysis period"
        }
    
    # Analyze patterns
    hourly = defaultdict(int)
    daily = defaultdict(int)
    weekly = defaultdict(int)
    rssi_values = []
    
    for seen_at, rssi, interface, protocol in sightings:
        try:
            dt = datetime.fromisoformat(seen_at.replace('Z', '+00:00'))
            hourly[dt.hour] += 1
            daily[dt.strftime('%Y-%m-%d')] += 1
            weekly[dt.strftime('%A')] += 1
            if rssi:
                rssi_values.append(rssi)
        except:
            continue
    
    # Calculate metrics
    total = len(sightings)
    days_seen = len(daily)
    avg_per_day = total / max(days_seen, 1)
    
    # Peak hours (top 3)
    sorted_hours = sorted(hourly.items(), key=lambda x: x[1], reverse=True)
    peak_hours = [{"hour": h, "count": c} for h, c in sorted_hours[:3]]
    
    # Peak days of week
    sorted_days = sorted(weekly.items(), key=lambda x: x[1], reverse=True)
    
    # Signal strength
    avg_rssi = sum(rssi_values) / len(rssi_values) if rssi_values else None
    
    # Presence calculation
    first_seen = sightings[0][0]
    last_seen = sightings[-1][0]
    
    # Generate summary
    summary = generate_behavior_summary(
        total=total,
        days_seen=days_seen,
        avg_per_day=avg_per_day,
        peak_hours=peak_hours,
        sorted_days=sorted_days
    )
    
    return {
        "uid": uid,
        "analysis_period_days": days,
        "total_sightings": total,
        "days_active": days_seen,
        "avg_sightings_per_day": round(avg_per_day, 1),
        "first_seen": first_seen,
        "last_seen": last_seen,
        "patterns": {
            "hourly": dict(hourly),
            "by_day_of_week": dict(weekly),
            "peak_hours": peak_hours,
            "peak_day": sorted_days[0] if sorted_days else None
        },
        "signal": {
            "avg_rssi": round(avg_rssi, 1) if avg_rssi else None,
            "samples": len(rssi_values)
        },
        "summary": summary
    }


def generate_behavior_summary(total, days_seen, avg_per_day, peak_hours, sorted_days) -> str:
    """Generate human-readable behavior summary"""
    parts = []
    
    # Activity level
    if avg_per_day > 50:
        parts.append("Always connected (infrastructure or always-on device)")
    elif avg_per_day > 20:
        parts.append("Very active (likely always-on)")
    elif avg_per_day > 5:
        parts.append("Regularly active")
    elif avg_per_day > 1:
        parts.append("Occasionally active")
    else:
        parts.append("Rarely seen")
    
    # Peak hours
    if peak_hours:
        hours_str = ", ".join([f"{h['hour']}:00" for h in peak_hours])
        parts.append(f"Most active at {hours_str}")
    
    # Day patterns
    if sorted_days and len(sorted_days) >= 2:
        top_day = sorted_days[0][0]
        parts.append(f"Peak day: {top_day}")
    
    return ". ".join(parts) + "."


def get_behavior_for_investigation(device_id: int) -> Dict:
    """Get behavior data formatted for investigation output"""
    behavior = get_device_behavior(device_id=device_id, days=30)
    
    if behavior.get("error") or not behavior.get("patterns"):
        return None
    
    return {
        "sightings_30d": behavior["total_sightings"],
        "days_active": behavior["days_active"],
        "avg_per_day": behavior["avg_sightings_per_day"],
        "peak_hours": behavior["patterns"]["peak_hours"],
        "summary": behavior["summary"]
    }

