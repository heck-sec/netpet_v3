#!/usr/bin/env python3
"""
NetPet AI Plugin
Plugin-style handlers for telegram_bot integration
Import this module to add AI capabilities without modifying telegram_bot_v4.py
"""

import sys
import os
from typing import List, Callable

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

try:
    from core.ai_assistant import AIAssistant
    from core.profile_manager import ProfileManager
    AI_AVAILABLE = True
except ImportError as e:
    AI_AVAILABLE = False
    print(f"⚠️  AI Assistant not available: {e}")


class AIPlugin:
    """
    Plugin for AI assistant functionality
    Provides handlers that can be called from telegram_bot
    """
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db",
                 send_message_func: Callable = None):
        """
        Initialize AI plugin
        
        Args:
            db_path: Path to grimoire.db
            send_message_func: Function to send Telegram messages
        """
        self.db_path = db_path
        self.send_message = send_message_func or self._default_send_message
        
        if AI_AVAILABLE:
            self.assistant = AIAssistant(db_path)
            self.profile_mgr = ProfileManager(db_path)
        else:
            self.assistant = None
            self.profile_mgr = None
    
    def _default_send_message(self, message: str):
        """Default message sender (prints to console)"""
        print(message)
    
    def is_available(self) -> bool:
        """Check if AI plugin is available"""
        return AI_AVAILABLE and self.assistant is not None
    
    def handle_ai_command(self, args: List[str]):
        """
        Handle /ai command
        
        Args:
            args: Command arguments (message parts)
        
        Usage:
            /ai <message>
            /ai horoscope
            /ai How's my network?
            /ai Fixed the scanner bug
        """
        if not self.is_available():
            self.send_message("❌ AI Assistant not available")
            return
        
        if not args:
            self.send_message(
                "🤖 <b>AI Assistant</b>\n\n"
                "Usage:\n"
                "/ai &lt;message&gt; - Chat with AI\n"
                "/ai horoscope - Get daily horoscope\n"
                "/ai Fixed bug - Auto-log to journal\n\n"
                "Examples:\n"
                "• /ai How's my network?\n"
                "• /ai What did I work on yesterday?\n"
                "• /ai horoscope\n"
                "• /ai Implemented AI assistant module"
            )
            return
        
        # Join args into message
        message = " ".join(args)
        
        # Show processing indicator
        self.send_message("🤖 Processing...")
        
        try:
            # Process message
            response, intent = self.assistant.process_message(message)
            
            # Send response
            self.send_message(response)
            
        except Exception as e:
            self.send_message(f"❌ AI error: {str(e)}")
    
    def handle_profile_command(self, args: List[str]):
        """
        Handle /profile command
        
        Args:
            args: Command arguments
        
        Usage:
            /profile show
            /profile set username=phenomenaut birth_month=10 birth_day=15
            /profile sync pizero
        """
        if not self.is_available():
            self.send_message("❌ Profile management not available")
            return
        
        if not args:
            self.send_message(
                "👤 <b>Profile Management</b>\n\n"
                "Usage:\n"
                "/profile show - Show current profile\n"
                "/profile set &lt;key=value&gt; ... - Set profile data\n"
                "/profile sync &lt;device&gt; - Sync to another device\n\n"
                "Set Parameters:\n"
                "• username=&lt;name&gt;\n"
                "• birth_month=&lt;1-12&gt;\n"
                "• birth_day=&lt;1-31&gt;\n"
                "• birth_year=&lt;year&gt;\n\n"
                "Example:\n"
                "/profile set username=phenomenaut birth_month=10 birth_day=15"
            )
            return
        
        subcommand = args[0].lower()
        
        try:
            if subcommand == 'show':
                # Show current profile
                profile = self.profile_mgr.get_profile(device_id='potato')
                if profile:
                    self.send_message(self.profile_mgr.format_profile(profile))
                else:
                    self.send_message("❌ No profile found. Use /profile set to create one.")
            
            elif subcommand == 'set':
                # Parse key=value pairs
                params = {}
                for arg in args[1:]:
                    if '=' in arg:
                        key, value = arg.split('=', 1)
                        params[key] = value
                
                if not params:
                    self.send_message("❌ Usage: /profile set username=name birth_month=10 birth_day=15")
                    return
                
                # Extract parameters
                username = params.get('username')
                birth_month = int(params['birth_month']) if 'birth_month' in params else None
                birth_day = int(params['birth_day']) if 'birth_day' in params else None
                birth_year = int(params['birth_year']) if 'birth_year' in params else None
                
                if not username:
                    self.send_message("❌ Username required: username=yourname")
                    return
                
                # Create/update profile
                user_id = self.profile_mgr.create_or_update_profile(
                    username=username,
                    birth_month=birth_month,
                    birth_day=birth_day,
                    birth_year=birth_year,
                    device_id='potato'
                )
                
                # Show updated profile
                profile = self.profile_mgr.get_profile(user_id=user_id)
                self.send_message("✅ Profile updated!\n\n" + self.profile_mgr.format_profile(profile))
            
            elif subcommand == 'sync':
                # Sync to another device
                if len(args) < 2:
                    self.send_message("❌ Usage: /profile sync &lt;device&gt;\nExample: /profile sync pizero")
                    return
                
                target_device = args[1]
                
                # Get current profile
                profile = self.profile_mgr.get_profile(device_id='potato')
                if not profile:
                    self.send_message("❌ No profile to sync. Create one first with /profile set")
                    return
                
                # Sync to target
                success = self.profile_mgr.sync_profile_to_device(
                    username=profile['username'],
                    target_device_id=target_device
                )
                
                if success:
                    self.send_message(f"✅ Profile synced to {target_device}")
                else:
                    self.send_message(f"❌ Failed to sync profile to {target_device}")
            
            else:
                self.send_message(f"❌ Unknown subcommand: {subcommand}\nUse /profile for help")
        
        except ValueError as e:
            self.send_message(f"❌ Invalid value: {str(e)}")
        except Exception as e:
            self.send_message(f"❌ Profile error: {str(e)}")
    
    def handle_morning_report(self):
        """
        Generate and send morning report
        Called by cron or manually
        """
        if not self.is_available():
            return
        
        try:
            response, _ = self.assistant.process_message(
                message="Generate my morning report with astrology, device health, and yesterday's work summary",
                device_id='potato'
            )
            self.send_message(response)
        except Exception as e:
            self.send_message(f"❌ Morning report error: {str(e)}")
    
    def handle_evening_reminder(self):
        """
        Send evening reminder to log work
        Called by cron
        """
        if not self.is_available():
            return
        
        try:
            response, _ = self.assistant.process_message(
                message="Evening reminder: encourage me to log my final work updates for the day",
                device_id='potato'
            )
            self.send_message(response)
        except Exception as e:
            self.send_message(f"❌ Evening reminder error: {str(e)}")


# =====================================================
#  PLUGIN REGISTRATION
# =====================================================

def register_commands(telegram_bot_module, db_path: str = "/opt/netpet/db/grimoire.db"):
    """
    Register AI commands with telegram bot
    
    Args:
        telegram_bot_module: The telegram_bot module
        db_path: Database path
    
    Usage in telegram_bot_v4.py:
        from core.ai_plugin import register_commands
        register_commands(sys.modules[__name__])
    """
    # Get send_message function from telegram_bot
    send_func = getattr(telegram_bot_module, 'send_telegram_message', None)
    
    # Create plugin instance
    plugin = AIPlugin(db_path=db_path, send_message_func=send_func)
    
    # Register handlers
    telegram_bot_module.handle_ai_command = plugin.handle_ai_command
    telegram_bot_module.handle_profile_command = plugin.handle_profile_command
    telegram_bot_module.AI_PLUGIN_AVAILABLE = plugin.is_available()
    
    return plugin


# =====================================================
#  STANDALONE TESTING
# =====================================================

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Test AI Plugin')
    parser.add_argument('command', choices=['ai', 'profile', 'morning', 'evening'], help='Command to test')
    parser.add_argument('args', nargs='*', help='Command arguments')
    parser.add_argument('--db', default='/opt/netpet/db/grimoire.db', help='Database path')
    
    args = parser.parse_args()
    
    # Create plugin with console output
    plugin = AIPlugin(db_path=args.db)
    
    if args.command == 'ai':
        plugin.handle_ai_command(args.args)
    elif args.command == 'profile':
        plugin.handle_profile_command(args.args)
    elif args.command == 'morning':
        plugin.handle_morning_report()
    elif args.command == 'evening':
        plugin.handle_evening_reminder()

