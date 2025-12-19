#!/usr/bin/env python3
"""
Lunar and Planetary Calculation Utilities
Python port of lunar-utils.js for NetPet daily reports
Enhanced with ephem for accurate planetary positions
"""

import math
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo

# Try to import ephem for accurate planetary positions
try:
    import ephem
    EPHEM_AVAILABLE = True
except ImportError:
    EPHEM_AVAILABLE = False


# Planetary colors
PLANET_COLORS = {
    "Sun": "#ffd700",
    "Moon": "#c0c0ff",
    "Mercury": "#ff6b35",
    "Venus": "#ff00ff",
    "Mars": "#ff3333",
    "Jupiter": "#9d4edd",
    "Saturn": "#4361ee",
    "Uranus": "#00bcd4",
    "Neptune": "#3f51b5",
    "Pluto": "#9c27b0",
}

# Zodiac colors
ZODIAC_COLORS = {
    "Aries": "#ff4757",
    "Taurus": "#26de81",
    "Gemini": "#fed330",
    "Cancer": "#45aaf2",
    "Leo": "#ffa502",
    "Virgo": "#7bed9f",
    "Libra": "#ff6b81",
    "Scorpio": "#ee5a6f",
    "Sagittarius": "#a29bfe",
    "Capricorn": "#4bcffa",
    "Aquarius": "#00d2d3",
    "Pisces": "#c7b8ea",
}

# Planet symbols
PLANET_SYMBOLS = {
    "Sun": "☉",
    "Moon": "☾",
    "Mars": "♂",
    "Mercury": "☿",
    "Jupiter": "♃",
    "Venus": "♀",
    "Saturn": "♄",
}

# Zodiac symbols
ZODIAC_SYMBOLS = {
    "Aries": "♈",
    "Taurus": "♉",
    "Gemini": "♊",
    "Cancer": "♋",
    "Leo": "♌",
    "Virgo": "♍",
    "Libra": "♎",
    "Scorpio": "♏",
    "Sagittarius": "♐",
    "Capricorn": "♑",
    "Aquarius": "♒",
    "Pisces": "♓",
}


def get_moon_phase(date: Optional[datetime] = None) -> Dict:
    """
    Calculate current moon phase
    
    Args:
        date: Date to calculate for (default: now)
    
    Returns:
        Dictionary with phase information
    """
    if date is None:
        date = datetime.now()
    
    year = date.year
    month = date.month
    day = date.day
    
    # Calculate Julian date
    a = math.floor((14 - month) / 12)
    y = year + 4800 - a
    m = month + 12 * a - 3
    jd = (day +
          math.floor((153 * m + 2) / 5) +
          365 * y +
          math.floor(y / 4) -
          math.floor(y / 100) +
          math.floor(y / 400) -
          32045)
    
    # Calculate moon phase (0 = new moon, 0.5 = full moon, 1 = new moon)
    phase = ((jd - 2451550.1) / 29.530588853) % 1
    illumination = (1 - math.cos(phase * 2 * math.pi)) / 2
    
    # Determine phase name
    if phase < 0.0625 or phase >= 0.9375:
        name = "New Moon"
        emoji = "🌑"
    elif phase < 0.1875:
        name = "Waxing Crescent"
        emoji = "🌒"
    elif phase < 0.3125:
        name = "First Quarter"
        emoji = "🌓"
    elif phase < 0.4375:
        name = "Waxing Gibbous"
        emoji = "🌔"
    elif phase < 0.5625:
        name = "Full Moon"
        emoji = "🌕"
    elif phase < 0.6875:
        name = "Waning Gibbous"
        emoji = "🌖"
    elif phase < 0.8125:
        name = "Last Quarter"
        emoji = "🌗"
    else:
        name = "Waning Crescent"
        emoji = "🌘"
    
    return {
        'name': name,
        'emoji': emoji,
        'percentage': round(illumination * 100),
        'illumination': illumination,
        'phase': phase
    }


def get_planetary_hour(date: Optional[datetime] = None) -> Dict:
    """
    Get current planetary hour using traditional Chaldean order
    
    Args:
        date: Date to calculate for (default: now)
    
    Returns:
        Dictionary with planetary hour information
    """
    if date is None:
        date = datetime.utcnow()
    
    hour = date.hour
    day_of_week = date.weekday()  # Monday = 0, Sunday = 6
    
    # Adjust to Sunday = 0
    day_of_week = (day_of_week + 1) % 7
    
    # Traditional Chaldean order
    chaldean_order = ["Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon"]
    
    # Each day starts with its ruler
    day_rulers = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]
    day_ruler = day_rulers[day_of_week]
    
    # Find starting position in Chaldean order
    day_start = chaldean_order.index(day_ruler)
    
    # Calculate which planetary hour we're in (0-23)
    planet_index = (day_start + hour) % 7
    planet = chaldean_order[planet_index]
    
    start_time = date.replace(minute=0, second=0, microsecond=0)
    end_time = start_time + timedelta(hours=1)
    
    return {
        'planet': planet,
        'symbol': PLANET_SYMBOLS[planet],
        'color': PLANET_COLORS[planet],
        'start_time': start_time.isoformat(),
        'end_time': end_time.isoformat()
    }


def get_zodiac_sign(date: Optional[datetime] = None) -> Dict:
    """
    Get current zodiac sign (sun sign)
    
    Args:
        date: Date to calculate for (default: now)
    
    Returns:
        Dictionary with zodiac information
    """
    if date is None:
        date = datetime.now()
    
    month = date.month
    day = date.day
    
    # Zodiac date ranges
    if (month == 3 and day >= 21) or (month == 4 and day <= 19):
        sign = "Aries"
    elif (month == 4 and day >= 20) or (month == 5 and day <= 20):
        sign = "Taurus"
    elif (month == 5 and day >= 21) or (month == 6 and day <= 20):
        sign = "Gemini"
    elif (month == 6 and day >= 21) or (month == 7 and day <= 22):
        sign = "Cancer"
    elif (month == 7 and day >= 23) or (month == 8 and day <= 22):
        sign = "Leo"
    elif (month == 8 and day >= 23) or (month == 9 and day <= 22):
        sign = "Virgo"
    elif (month == 9 and day >= 23) or (month == 10 and day <= 22):
        sign = "Libra"
    elif (month == 10 and day >= 23) or (month == 11 and day <= 21):
        sign = "Scorpio"
    elif (month == 11 and day >= 22) or (month == 12 and day <= 21):
        sign = "Sagittarius"
    elif (month == 12 and day >= 22) or (month == 1 and day <= 19):
        sign = "Capricorn"
    elif (month == 1 and day >= 20) or (month == 2 and day <= 18):
        sign = "Aquarius"
    else:
        sign = "Pisces"
    
    return {
        'sign': sign,
        'symbol': ZODIAC_SYMBOLS[sign],
        'color': ZODIAC_COLORS[sign]
    }


def get_planetary_positions(date: Optional[datetime] = None) -> Dict:
    """
    Get positions of all planets using ephem library.
    Returns degree and sign for each planet.

    Args:
        date: Date to calculate for (default: now)

    Returns:
        Dictionary with planet positions
    """
    if not EPHEM_AVAILABLE:
        return {'error': 'ephem library not installed', 'planets': {}}

    if date is None:
        date = datetime.utcnow()

    # Convert to ephem date
    ephem_date = ephem.Date(date)

    # Zodiac signs in order (each is 30 degrees)
    zodiac_signs = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
                    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]

    def ecliptic_to_zodiac(lon_rad):
        """Convert ecliptic longitude (radians) to zodiac sign and degree"""
        lon_deg = math.degrees(lon_rad) % 360
        sign_idx = int(lon_deg / 30)
        degree = lon_deg % 30
        return {
            'sign': zodiac_signs[sign_idx],
            'symbol': ZODIAC_SYMBOLS[zodiac_signs[sign_idx]],
            'degree': round(degree, 1),
            'total_degrees': round(lon_deg, 1)
        }

    planets = {}

    # Sun
    sun = ephem.Sun(ephem_date)
    planets['Sun'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(sun).lon)),
        'symbol': '☉'
    }

    # Moon
    moon = ephem.Moon(ephem_date)
    planets['Moon'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(moon).lon)),
        'symbol': '☽'
    }

    # Mercury
    mercury = ephem.Mercury(ephem_date)
    planets['Mercury'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(mercury).lon)),
        'symbol': '☿'
    }

    # Venus
    venus = ephem.Venus(ephem_date)
    planets['Venus'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(venus).lon)),
        'symbol': '♀'
    }

    # Mars
    mars = ephem.Mars(ephem_date)
    planets['Mars'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(mars).lon)),
        'symbol': '♂'
    }

    # Jupiter
    jupiter = ephem.Jupiter(ephem_date)
    planets['Jupiter'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(jupiter).lon)),
        'symbol': '♃'
    }

    # Saturn
    saturn = ephem.Saturn(ephem_date)
    planets['Saturn'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(saturn).lon)),
        'symbol': '♄'
    }

    # Uranus
    uranus = ephem.Uranus(ephem_date)
    planets['Uranus'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(uranus).lon)),
        'symbol': '⛢'
    }

    # Neptune
    neptune = ephem.Neptune(ephem_date)
    planets['Neptune'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(neptune).lon)),
        'symbol': '♆'
    }

    # Pluto
    pluto = ephem.Pluto(ephem_date)
    planets['Pluto'] = {
        **ecliptic_to_zodiac(float(ephem.Ecliptic(pluto).lon)),
        'symbol': '♇'
    }

    return {
        'timestamp': date.isoformat(),
        'planets': planets
    }


def format_planetary_positions(positions: Dict) -> str:
    """Format planetary positions for display"""
    if 'error' in positions:
        return f"⚠️ {positions['error']}"

    lines = ["⭐ <b>Planetary Positions</b>\n"]
    for name, data in positions.get('planets', {}).items():
        lines.append(f"{data['symbol']} {name}: {data['degree']}° {data['sign']}")

    return "\n".join(lines)


def get_lunar_context(date: Optional[datetime] = None, timezone: str = "America/Chicago") -> Dict:
    """
    Get complete lunar and astrological context

    Args:
        date: Date to calculate for (default: now in specified timezone)
        timezone: IANA timezone string (e.g., 'America/Chicago', 'America/New_York')

    Returns:
        Dictionary with all astrological information
    """
    if date is None:
        # Get current time in specified timezone
        tz = ZoneInfo(timezone)
        date = datetime.now(tz)

    moon_phase = get_moon_phase(date)
    planetary_hour = get_planetary_hour(date)
    zodiac = get_zodiac_sign(date)
    planetary_positions = get_planetary_positions(date)

    return {
        'timestamp': date.isoformat(),
        'timezone': timezone,
        'day_of_week': date.strftime('%A'),
        'date_string': date.strftime('%Y-%m-%d'),
        'moon_phase': moon_phase,
        'planetary_hour': planetary_hour,
        'zodiac': zodiac,
        'planetary_positions': planetary_positions.get('planets', {})
    }


def format_lunar_context(context: Dict) -> str:
    """
    Format lunar context for display
    
    Args:
        context: Lunar context dictionary
    
    Returns:
        Formatted string
    """
    moon = context['moon_phase']
    planet = context['planetary_hour']
    zodiac = context['zodiac']
    
    text = f"🌙 <b>Lunar Context</b>\n\n"
    text += f"{moon['emoji']} <b>{moon['name']}</b> ({moon['percentage']}% illuminated)\n"
    text += f"{planet['symbol']} Planetary Hour: <b>{planet['planet']}</b>\n"
    text += f"{zodiac['symbol']} Sun in <b>{zodiac['sign']}</b>\n"
    
    return text


# =====================================================
#  CLI TESTING
# =====================================================
if __name__ == "__main__":
    import json
    
    context = get_lunar_context()
    
    print("Lunar Context:")
    print(json.dumps(context, indent=2))
    
    print("\nFormatted:")
    print(format_lunar_context(context))

