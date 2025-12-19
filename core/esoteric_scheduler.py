#!/usr/bin/env python3
"""
NetPet Esoteric Scan Scheduler
Uses lunar phases and Norse day gods to determine scan focus and timing.
Coordinates swarm for 24/7 coverage with staggered, non-predictable patterns.

Moon Phases (28-day cycle):
- New Moon → Waxing: Expansion, discovery, new device hunting
- Full Moon: Peak activity, deep scans, vulnerability assessment
- Waning → New: Reflection, analysis, report generation

Norse Day Gods (focus areas):
- Sunday (Sol): Light scans, visibility, reconnaissance
- Monday (Mani/Moon): Passive observation, listening
- Tuesday (Tyr): Offensive tools, penetration testing
- Wednesday (Odin): Wisdom, analysis, AI/pattern detection
- Thursday (Thor): Power scans, deep investigation, hammer time
- Friday (Freya): Beauty/harmony, network health, cleanup
- Saturday (Saturn): Boundaries, defense review, hardening
"""

import json
from datetime import datetime, timedelta
from typing import Dict, List

# Try ephem for accurate moon phase, fallback to calculation
try:
    import ephem
    EPHEM_AVAILABLE = True
except ImportError:
    EPHEM_AVAILABLE = False

# Node configuration - who does what
SWARM_NODES = {
    'potato': {'ip': '100.72.32.3', 'role': 'commander', 'capabilities': ['wifi', 'analysis', 'ai']},
    'scout': {'ip': '100.124.57.29', 'role': 'recon', 'capabilities': ['wifi', 'ble', 'rf', 'zigbee']},
    'pizero': {'ip': '192.168.1.83', 'role': 'sentinel', 'capabilities': ['wifi', 'dns']}
}

# Norse day focus areas
NORSE_DAYS = {
    0: {'god': 'Mani', 'name': 'Moon-day', 'focus': ['passive', 'listening', 'dns_analysis'],
        'tools': ['tcpdump', 'tshark', 'dns_watcher'], 'intensity': 'low'},
    1: {'god': 'Tyr', 'name': 'Tiws-day', 'focus': ['offensive', 'vuln_scan', 'pentest'],
        'tools': ['nmap', 'nuclei', 'nikto'], 'intensity': 'high'},
    2: {'god': 'Odin', 'name': 'Wodens-day', 'focus': ['analysis', 'patterns', 'ai'],
        'tools': ['zeek', 'suricata', 'ml_analysis'], 'intensity': 'medium'},
    3: {'god': 'Thor', 'name': 'Thors-day', 'focus': ['deep_scan', 'investigation', 'brute'],
        'tools': ['masscan', 'hydra', 'full_port_scan'], 'intensity': 'high'},
    4: {'god': 'Freya', 'name': 'Friggs-day', 'focus': ['health', 'cleanup', 'inventory'],
        'tools': ['network_health', 'stale_cleanup', 'asset_audit'], 'intensity': 'low'},
    5: {'god': 'Saturn', 'name': 'Saturns-day', 'focus': ['defense', 'hardening', 'review'],
        'tools': ['firewall_audit', 'credential_check', 'patch_scan'], 'intensity': 'medium'},
    6: {'god': 'Sol', 'name': 'Suns-day', 'focus': ['recon', 'discovery', 'light_scan'],
        'tools': ['arp_scan', 'ble_scan', 'wifi_survey'], 'intensity': 'low'}
}

def get_moon_phase() -> Dict:
    """Get current moon phase (0-1, 0=new, 0.5=full)"""
    if EPHEM_AVAILABLE:
        moon = ephem.Moon()
        moon.compute(datetime.now())
        phase = moon.phase / 100  # 0-1
        illumination = round(moon.phase, 1)
        next_full = str(ephem.next_full_moon(datetime.now()))[:10]
        next_new = str(ephem.next_new_moon(datetime.now()))[:10]
    else:
        # Simple calculation: synodic month = 29.53 days
        # Known new moon: Jan 11, 2024
        known_new = datetime(2024, 1, 11)
        days_since = (datetime.now() - known_new).days
        cycle_position = (days_since % 29.53) / 29.53
        phase = cycle_position
        illumination = round(abs(0.5 - phase) * 200, 1)  # Rough estimate
        next_full = "unavailable"
        next_new = "unavailable"

    # Determine phase name
    if phase < 0.125:
        name = 'new_moon'
        focus = 'discovery'
    elif phase < 0.375:
        name = 'waxing_crescent'
        focus = 'expansion'
    elif phase < 0.625:
        name = 'full_moon'
        focus = 'peak_activity'
    elif phase < 0.875:
        name = 'waning_gibbous'
        focus = 'analysis'
    else:
        name = 'waning_crescent'
        focus = 'reflection'

    return {
        'phase': round(phase, 3),
        'phase_name': name,
        'focus': focus,
        'illumination': illumination,
        'next_full': next_full,
        'next_new': next_new
    }

def get_daily_focus() -> Dict:
    """Get today's focus based on Norse day god"""
    dow = datetime.now().weekday()
    return NORSE_DAYS[dow]

def get_scan_schedule(node: str = 'potato') -> List[Dict]:
    """Generate scan schedule for a node for the next 24 hours
    Uses prime number intervals to avoid predictable patterns
    """
    moon = get_moon_phase()
    day = get_daily_focus()
    
    # Base intervals vary by moon phase
    if moon['focus'] == 'peak_activity':
        base_interval = 7  # More frequent at full moon
    elif moon['focus'] == 'discovery':
        base_interval = 11  # New moon = hunting
    else:
        base_interval = 13  # Standard
    
    # Adjust by day intensity
    intensity_mult = {'low': 1.5, 'medium': 1.0, 'high': 0.7}
    interval = int(base_interval * intensity_mult.get(day['intensity'], 1.0))
    
    # Generate schedule with prime offsets to prevent sync
    node_offsets = {'potato': 0, 'scout': 3, 'pizero': 7}
    offset = node_offsets.get(node, 0)
    
    schedule = []
    now = datetime.now()
    current = now.replace(minute=(now.minute // interval) * interval, second=0, microsecond=0)
    current += timedelta(minutes=offset)
    
    for i in range(24 * 60 // interval):
        scan_time = current + timedelta(minutes=i * interval)
        if scan_time > now + timedelta(hours=24):
            break
        schedule.append({
            'time': scan_time.strftime('%H:%M'),
            'tools': day['tools'][:2],  # Pick top 2 tools for this day
            'focus': day['focus'],
            'moon_boost': moon['focus'] == 'peak_activity'
        })
    
    return schedule

def get_current_context() -> Dict:
    """Get full esoteric context for current moment"""
    moon = get_moon_phase()
    day = get_daily_focus()
    
    return {
        'timestamp': datetime.now().isoformat(),
        'moon': moon,
        'day': day,
        'recommended_action': _get_recommendation(moon, day),
        'schedule': get_scan_schedule()[:5]  # Next 5 scans
    }

def _get_recommendation(moon: Dict, day: Dict) -> str:
    """Generate action recommendation based on current context"""
    if moon['focus'] == 'peak_activity' and day['intensity'] == 'high':
        return "🔴 PEAK POWER - Full offensive capability, deep scans recommended"
    elif moon['focus'] == 'discovery':
        return "🌑 NEW MOON - Hunt for new devices, expand coverage"
    elif day['god'] == 'Odin':
        return "🧙 ODIN'S DAY - Focus on wisdom, analysis, pattern detection"
    elif day['god'] == 'Thor':
        return "⚡ THOR'S DAY - Hammer time! Deep investigation authorized"
    else:
        return f"🌙 {day['name']} - Focus: {', '.join(day['focus'])}"


if __name__ == '__main__':
    context = get_current_context()
    print(json.dumps(context, indent=2, default=str))

