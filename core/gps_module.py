#!/usr/bin/env python3
"""
NetPet GPS Module
Clean, modular GPS handling for location awareness.
Supports u-blox and other NMEA-compatible GPS receivers.
"""

import serial
import os
import re
from typing import Optional, Dict, Tuple
from datetime import datetime
from dataclasses import dataclass

# Common GPS device paths in priority order
GPS_DEVICES = ['/dev/ttyACM1', '/dev/ttyACM0', '/dev/ttyUSB0', '/dev/ttyUSB1']

@dataclass
class GPSFix:
    """Represents a GPS position fix"""
    latitude: float
    longitude: float
    altitude: Optional[float] = None
    speed_knots: Optional[float] = None
    satellites: Optional[int] = None
    hdop: Optional[float] = None  # Horizontal dilution of precision
    timestamp: Optional[datetime] = None
    device: Optional[str] = None
    
    @property
    def coords(self) -> Tuple[float, float]:
        return (self.latitude, self.longitude)
    
    @property
    def google_maps_url(self) -> str:
        return f"https://maps.google.com/?q={self.latitude},{self.longitude}"
    
    def to_dict(self) -> Dict:
        return {
            'latitude': self.latitude,
            'longitude': self.longitude,
            'altitude': self.altitude,
            'speed_knots': self.speed_knots,
            'satellites': self.satellites,
            'hdop': self.hdop,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'device': self.device,
            'google_maps': self.google_maps_url
        }


def find_gps_device() -> Optional[str]:
    """Find first available GPS device"""
    for dev in GPS_DEVICES:
        if os.path.exists(dev):
            return dev
    return None


def parse_nmea_coord(coord: str, direction: str) -> Optional[float]:
    """Convert NMEA coordinate (DDMM.MMMMM) to decimal degrees"""
    if not coord or not direction:
        return None
    try:
        # NMEA format: DDMM.MMMMM or DDDMM.MMMMM
        if direction in ('N', 'S'):
            deg = float(coord[:2])
            mins = float(coord[2:])
        else:  # E, W
            deg = float(coord[:3])
            mins = float(coord[3:])
        
        decimal = deg + (mins / 60.0)
        if direction in ('S', 'W'):
            decimal = -decimal
        return round(decimal, 6)
    except (ValueError, IndexError):
        return None


def parse_gprmc(sentence: str) -> Optional[Dict]:
    """Parse GPRMC sentence (Recommended Minimum)"""
    # $GPRMC,075931.00,A,2942.97409,N,09521.65168,W,0.035,,301125,,,A*64
    parts = sentence.split(',')
    if len(parts) < 10 or parts[2] != 'A':  # A = valid fix
        return None
    
    return {
        'latitude': parse_nmea_coord(parts[3], parts[4]),
        'longitude': parse_nmea_coord(parts[5], parts[6]),
        'speed_knots': float(parts[7]) if parts[7] else None,
        'date': parts[9] if parts[9] else None
    }


def parse_gpgga(sentence: str) -> Optional[Dict]:
    """Parse GPGGA sentence (Global Positioning System Fix Data)"""
    # $GPGGA,075931.00,2942.97409,N,09521.65168,W,1,06,2.26,4.2,M,-24.4,M,,*63
    parts = sentence.split(',')
    if len(parts) < 10 or parts[6] == '0':  # 0 = no fix
        return None
    
    return {
        'latitude': parse_nmea_coord(parts[2], parts[3]),
        'longitude': parse_nmea_coord(parts[4], parts[5]),
        'satellites': int(parts[7]) if parts[7] else None,
        'hdop': float(parts[8]) if parts[8] else None,
        'altitude': float(parts[9]) if parts[9] else None
    }


def get_gps_fix(device: str = None, timeout: float = 5.0) -> Optional[GPSFix]:
    """
    Get current GPS fix. Returns None if no fix available.
    
    Args:
        device: GPS device path (auto-detect if None)
        timeout: Seconds to wait for valid fix
    
    Returns:
        GPSFix object or None
    """
    dev = device or find_gps_device()
    if not dev or not os.path.exists(dev):
        return None
    
    try:
        ser = serial.Serial(dev, baudrate=9600, timeout=timeout)
        data = {'device': dev}
        
        # Read lines until we get both GPRMC and GPGGA or timeout
        start = datetime.now()
        while (datetime.now() - start).total_seconds() < timeout:
            line = ser.readline().decode('ascii', errors='ignore').strip()
            
            if line.startswith('$GPRMC'):
                parsed = parse_gprmc(line)
                if parsed:
                    data.update(parsed)
            elif line.startswith('$GPGGA'):
                parsed = parse_gpgga(line)
                if parsed:
                    data.update(parsed)
            
            # If we have lat/lon, we have a fix
            if data.get('latitude') and data.get('longitude'):
                ser.close()
                data['timestamp'] = datetime.now()
                return GPSFix(**{k: v for k, v in data.items() if k in GPSFix.__dataclass_fields__})
        
        ser.close()
        return None
    except Exception:
        return None


def get_location_context() -> Optional[Dict]:
    """
    Get location context for investigations/reports.
    Returns None if no GPS or no fix (keeps output clean).
    """
    fix = get_gps_fix(timeout=3.0)
    if not fix:
        return None

    return {
        'coords': fix.coords,
        'altitude': fix.altitude,
        'satellites': fix.satellites,
        'accuracy': 'high' if fix.hdop and fix.hdop < 2 else 'medium' if fix.hdop and fix.hdop < 5 else 'low',
        'google_maps': fix.google_maps_url,
        'captured_at': fix.timestamp.isoformat() if fix.timestamp else None
    }


def has_gps() -> bool:
    """Check if GPS device is available"""
    return find_gps_device() is not None


# CLI test
if __name__ == '__main__':
    print("🛰️ NetPet GPS Module")
    dev = find_gps_device()
    if dev:
        print(f"📡 Found GPS: {dev}")
        fix = get_gps_fix(timeout=10)
        if fix:
            print(f"📍 Location: {fix.latitude}, {fix.longitude}")
            print(f"🗺️  {fix.google_maps_url}")
            if fix.altitude:
                print(f"⛰️  Altitude: {fix.altitude}m")
            if fix.satellites:
                print(f"🛰️  Satellites: {fix.satellites}")
        else:
            print("⏳ No GPS fix (need clear sky view)")
    else:
        print("❌ No GPS device found")

