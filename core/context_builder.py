#!/usr/bin/env python3
"""
Context Builder for AI Reports
Builds timezone-aware context from user profile and lunar data
"""

from typing import Dict, Optional
from datetime import datetime
from zoneinfo import ZoneInfo

from .profile_manager import ProfileManager
from .lunar_utils import get_lunar_context


class ContextBuilder:
    """Builds AI context with timezone awareness from user profile"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.profile_manager = ProfileManager(db_path)
    
    def get_user_context(self, username: Optional[str] = None, 
                        device_id: Optional[str] = None) -> Dict:
        """
        Get complete user context with timezone-aware lunar data
        
        Args:
            username: Username to lookup (optional)
            device_id: Device ID to lookup (optional, defaults to 'potato')
        
        Returns:
            Dictionary with user profile and lunar context
        """
        # Get user profile
        if not device_id:
            device_id = "potato"
        
        profile = self.profile_manager.get_profile(
            username=username,
            device_id=device_id
        )
        
        if not profile:
            # Create default profile if none exists
            profile = {
                'username': 'default',
                'device_id': device_id,
                'timezone': 'America/Chicago',
                'preferences': {}
            }
        
        # Get timezone from profile
        timezone = profile.get('timezone', 'America/Chicago')
        
        # Get current time in user's timezone
        tz = ZoneInfo(timezone)
        now = datetime.now(tz)
        
        # Get lunar context with timezone
        lunar_context = get_lunar_context(date=now, timezone=timezone)
        
        # Build complete context
        context = {
            'user': {
                'username': profile.get('username'),
                'display_name': profile.get('display_name'),
                'device_id': profile.get('device_id'),
                'timezone': timezone,
                'zodiac_sign': profile.get('zodiac_sign'),
                'preferences': profile.get('preferences', {})
            },
            'time': {
                'timestamp': now.isoformat(),
                'timezone': timezone,
                'day_of_week': now.strftime('%A'),
                'date': now.strftime('%Y-%m-%d'),
                'time': now.strftime('%H:%M:%S'),
                'hour': now.hour,
                'is_morning': 5 <= now.hour < 12,
                'is_afternoon': 12 <= now.hour < 17,
                'is_evening': 17 <= now.hour < 22,
                'is_night': now.hour >= 22 or now.hour < 5
            },
            'lunar': lunar_context
        }
        
        return context
    
    def get_morning_context(self, username: Optional[str] = None,
                           device_id: Optional[str] = None) -> Dict:
        """Get context for morning report"""
        context = self.get_user_context(username, device_id)
        context['report_type'] = 'morning'
        return context
    
    def get_evening_context(self, username: Optional[str] = None,
                           device_id: Optional[str] = None) -> Dict:
        """Get context for evening report"""
        context = self.get_user_context(username, device_id)
        context['report_type'] = 'evening'
        return context
    
    def format_context_for_ai(self, context: Dict) -> str:
        """
        Format context as human-readable string for AI prompt
        
        Args:
            context: Context dictionary from get_user_context()
        
        Returns:
            Formatted string for AI prompt
        """
        user = context['user']
        time = context['time']
        lunar = context['lunar']
        
        lines = []
        lines.append(f"Current Time: {time['day_of_week']}, {time['date']} at {time['time']} ({time['timezone']})")
        lines.append(f"User: {user.get('display_name') or user['username']} (Device: {user['device_id']})")
        
        if user.get('zodiac_sign'):
            lines.append(f"User's Zodiac: {user['zodiac_sign']}")
        
        lines.append(f"\nLunar Context:")
        lines.append(f"  Moon Phase: {lunar['moon_phase']['phase']} ({int(lunar['moon_phase']['illumination']*100)}% illuminated)")
        lines.append(f"  Planetary Hour: {lunar['planetary_hour']['planet']} {lunar['planetary_hour']['symbol']}")
        lines.append(f"  Current Zodiac: {lunar['zodiac']['sign']} {lunar['zodiac']['symbol']}")
        
        return "\n".join(lines)


if __name__ == "__main__":
    # Test the context builder
    builder = ContextBuilder()
    context = builder.get_user_context(device_id="potato")
    print(builder.format_context_for_ai(context))

