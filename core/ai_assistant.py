#!/usr/bin/env python3
"""
NetPet AI Assistant
Modular AI system for daily journaling, horoscopes, and intelligent assistance
"""

import os
import sys
import sqlite3
import json
import requests
import uuid
import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/opt/netpet/logs/ai_assistant.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.journal import Journal
from core.daily_report import DailyReportGenerator
from core.lunar_utils import get_lunar_context, format_lunar_context
from core.profile_manager import ProfileManager
from core.network_intel import NetworkIntel, format_intel_for_ai


class AIAssistant:
    """
    AI Assistant for NetPet
    Handles chat, journaling, horoscopes, and context management
    """
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db",
                n8n_webhook_url: Optional[str] = None):
        self.db_path = db_path
        self.n8n_webhook_url = n8n_webhook_url or self._discover_n8n_webhook()
        
        # Initialize modules
        self.journal = Journal(db_path)
        self.report_gen = DailyReportGenerator(db_path)
        self.profile_mgr = ProfileManager(db_path)
        self.network_intel = NetworkIntel(db_path)
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _discover_n8n_webhook(self) -> Optional[str]:
        """
        Discover n8n webhook URL for AI assistant.

        Uses a dedicated config file for AI webhook since it needs to be stable
        and point to local n8n instance, while other webhooks may use cloud tunnels.

        Falls back to /var/tmp/n8n_tunnel_url.txt if AI-specific config doesn't exist.
        """
        # Try AI-specific config first (permanent local URL)
        ai_webhook_file = "/var/tmp/n8n_ai_webhook_url.txt"
        try:
            with open(ai_webhook_file, "r") as f:
                webhook_url = f.read().strip()
                if webhook_url:
                    logger.info(f"Read AI webhook URL from dedicated config: {webhook_url}")
                    return webhook_url
        except FileNotFoundError:
            logger.debug(f"AI webhook config not found: {ai_webhook_file}, trying fallback")
        except Exception as e:
            logger.warning(f"Error reading AI webhook config: {e}")

        # Fallback to general tunnel file (for backward compatibility)
        try:
            with open("/var/tmp/n8n_tunnel_url.txt", "r") as f:
                tunnel_url = f.read().strip()
                logger.info(f"Read tunnel URL from file: {tunnel_url}")

                if not tunnel_url:
                    logger.warning("Tunnel URL file is empty")
                    return None

                # The tunnel file contains just the base URL
                base_url = tunnel_url.rstrip('/')

                # Build the AI webhook URL
                webhook_url = f"{base_url}/webhook/netpet_ai"
                logger.info(f"Constructed webhook URL: {webhook_url}")
                return webhook_url

        except FileNotFoundError:
            logger.error("Tunnel URL file not found: /var/tmp/n8n_tunnel_url.txt")
            return None
        except Exception as e:
            logger.error(f"Error discovering n8n webhook: {e}")
            return None
    
    def detect_intent(self, message: str) -> str:
        """
        Detect user intent from message
        
        Args:
            message: User message
        
        Returns:
            Intent: 'journal', 'horoscope', 'query', 'chat'
        """
        message_lower = message.lower().strip()
        
        # Horoscope keywords
        if any(word in message_lower for word in ['horoscope', 'astrology', 'astro', 'zodiac', 'stars', 'cosmic']):
            return 'horoscope'
        
        # Journal detection - statements about work/progress
        journal_indicators = [
            'fixed', 'implemented', 'working on', 'completed', 'finished',
            'started', 'debugging', 'tested', 'deployed', 'created',
            'updated', 'added', 'removed', 'refactored', 'built'
        ]
        if any(word in message_lower for word in journal_indicators):
            return 'journal'
        
        # Query keywords
        if any(word in message_lower for word in ['how many', 'what', 'when', 'where', 'show me', 'list']):
            return 'query'
        
        # Default to chat
        return 'chat'
    
    def build_context(self, user_profile: Optional[Dict] = None,
                    days_back: int = 30) -> Dict:
        """
        Build context for AI

        Args:
            user_profile: User profile dict
            days_back: Days of journal history to include (default: 30 for 1 month)

        Returns:
            Context dictionary
        """
        context = {}

        # Lunar context
        try:
            lunar = get_lunar_context()
            context['lunar'] = lunar
            logger.info(f"Lunar context generated: {lunar.get('moon_phase', {}).get('name', 'unknown')}")
        except Exception as e:
            logger.error(f"Failed to get lunar context: {e}", exc_info=True)
            context['lunar'] = {}

        # Network intelligence (actionable events, not generic stats)
        try:
            intel = self.network_intel.get_morning_intel()
            context['network_intel'] = intel
            context['network_intel_formatted'] = format_intel_for_ai(intel)
            logger.info(f"Network intel: {len(intel.get('new_devices', []))} new, {len(intel.get('disappeared_devices', []))} missing")
        except Exception as e:
            logger.error(f"Failed to get network intel: {e}", exc_info=True)
            context['network_intel'] = {}
            context['network_intel_formatted'] = "Network intelligence unavailable"

        # Journal summary (last N days - default 30 days / 1 month)
        try:
            start_date = datetime.now() - timedelta(days=days_back)
            entries = self.journal.get_entries(limit=500)  # Fetch more for month of data

            # Filter to last N days
            recent_entries = []
            for entry in entries:
                entry_date = datetime.fromisoformat(entry['created_at'])
                if entry_date >= start_date:
                    recent_entries.append({
                        'date': entry['created_at'],
                        'content': entry['content'],  # Full content - no truncation
                        'project': entry.get('project'),
                        'type': entry.get('entry_type')
                    })

            context['journal'] = {
                'entries_count': len(recent_entries),
                'recent_entries': recent_entries,  # All entries from the month
                'days_back': days_back
            }
            logger.info(f"Journal context: {len(recent_entries)} entries from last {days_back} days")
        except Exception as e:
            logger.error(f"Failed to get journal entries: {e}", exc_info=True)
            context['journal'] = {'recent_entries': []}

        # User profile
        if user_profile:
            context['user'] = {
                'username': user_profile.get('username', 'User'),
                'zodiac': user_profile.get('zodiac_sign'),
                'birth_month': user_profile.get('birth_month'),
                'birth_day': user_profile.get('birth_day')
            }
            logger.info(f"User profile: {user_profile.get('username', 'unknown')}")
        else:
            context['user'] = {'username': 'User'}
            logger.warning("No user profile provided")

        return context
    
    def save_conversation(self, user_id: Optional[int], session_id: str,
                        message_type: str, content: str,
                        context_data: Optional[Dict] = None,
                        model: Optional[str] = None,
                        intent: Optional[str] = None) -> int:
        """
        Save conversation to database
        
        Args:
            user_id: User ID
            session_id: Session identifier
            message_type: 'user', 'assistant', 'system'
            content: Message content
            context_data: Context dict
            model: AI model used
            intent: Detected intent
        
        Returns:
            Conversation ID
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO ai_conversations (
                user_id, session_id, message_type, content,
                context_data, model, intent, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id, session_id, message_type, content,
            json.dumps(context_data or {}), model, intent,
            datetime.now().isoformat()
        ))
        
        conv_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return conv_id
    
    def send_to_n8n(self, command: str, user_message: str,
                    context: Dict, user_profile: Optional[Dict] = None) -> Dict:
        """
        Send request to n8n workflow

        Args:
            command: Command type (chat, horoscope, morning, evening)
            user_message: User's message
            context: Context dict
            user_profile: User profile

        Returns:
            Response dict
        """
        if not self.n8n_webhook_url:
            logger.error("n8n webhook URL not configured")
            return {
                'success': False,
                'error': 'n8n webhook URL not configured',
                'response': '❌ AI service not available. Please configure n8n webhook.'
            }

        # Ensure user_profile has at least username
        if not user_profile:
            user_profile = {'username': 'User'}
        elif 'username' not in user_profile:
            user_profile['username'] = 'User'

        payload = {
            'command': command,
            'user_message': user_message,
            'context': context,
            'user_profile': user_profile,
            'timestamp': datetime.now().isoformat()
        }

        logger.info(f"Sending to n8n: {self.n8n_webhook_url}")
        logger.debug(f"Payload: {json.dumps(payload, indent=2)}")

        try:
            response = requests.post(
                self.n8n_webhook_url,
                json=payload,
                timeout=30
            )

            logger.info(f"n8n response status: {response.status_code}")
            logger.debug(f"n8n response body: {response.text}")

            if response.status_code == 200:
                data = response.json()
                return {
                    'success': True,
                    'response': data.get('response', data.get('message', 'No response')),
                    'model': data.get('model'),
                    'tokens': data.get('tokens')
                }
            else:
                logger.error(f"n8n returned error status {response.status_code}: {response.text}")
                return {
                    'success': False,
                    'error': f'HTTP {response.status_code}',
                    'response': f'❌ AI service error: {response.status_code}'
                }

        except requests.exceptions.Timeout:
            logger.error("n8n request timeout")
            return {
                'success': False,
                'error': 'Timeout',
                'response': '❌ AI service timeout. Please try again.'
            }
        except Exception as e:
            logger.error(f"n8n request exception: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e),
                'response': f'❌ AI service error: {str(e)}'
            }
    
    def process_message(self, message: str, username: Optional[str] = None,
                        device_id: str = "potato") -> Tuple[str, str]:
        """
        Process user message and return response
        
        Args:
            message: User message
            username: Username (optional)
            device_id: Device identifier
        
        Returns:
            Tuple of (response_text, intent)
        """
        # Get user profile
        user_profile = None
        if username:
            user_profile = self.profile_mgr.get_profile(username=username)
        if not user_profile:
            user_profile = self.profile_mgr.get_profile(device_id=device_id)
        
        # Detect intent
        intent = self.detect_intent(message)
        
        # Generate session ID
        session_id = str(uuid.uuid4())
        
        # Save user message
        user_id = user_profile['id'] if user_profile else None
        self.save_conversation(
            user_id=user_id,
            session_id=session_id,
            message_type='user',
            content=message,
            intent=intent
        )
        
        # Handle journal intent locally
        if intent == 'journal':
            try:
                entry_id = self.journal.add_entry(
                    content=message,
                    project=None,  # Could be extracted from message
                    entry_type='note'
                )
                response = f"✅ Journal entry logged (ID: {entry_id})"
                
                # Save assistant response
                self.save_conversation(
                    user_id=user_id,
                    session_id=session_id,
                    message_type='assistant',
                    content=response,
                    intent=intent
                )
                
                return (response, intent)
            except Exception as e:
                return (f"❌ Failed to log entry: {str(e)}", intent)
        
        # Build context for AI
        context = self.build_context(user_profile=user_profile)
        
        # Map intent to command
        command_map = {
            'horoscope': 'horoscope',
            'query': 'chat',
            'chat': 'chat'
        }
        command = command_map.get(intent, 'chat')
        
        # Send to n8n
        result = self.send_to_n8n(
            command=command,
            user_message=message,
            context=context,
            user_profile=user_profile
        )
        
        response_text = result['response']

        # Save assistant response
        self.save_conversation(
            user_id=user_id,
            session_id=session_id,
            message_type='assistant',
            content=response_text,
            context_data=context,
            model=result.get('model'),
            intent=intent
        )

        # Save morning/evening AI responses to journal for memory
        msg_lower = message.lower()
        if 'morning' in msg_lower or 'evening' in msg_lower:
            try:
                entry_type = 'ai_morning' if 'morning' in msg_lower else 'ai_evening'
                self.journal.add_entry(
                    content=response_text,
                    project='netpet',
                    entry_type=entry_type
                )
                logger.info(f"Saved {entry_type} response to journal")
            except Exception as e:
                logger.error(f"Failed to save AI response to journal: {e}")

        return (response_text, intent)


# =====================================================
#  CLI INTERFACE
# =====================================================
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='NetPet AI Assistant')
    parser.add_argument('--message', help='Message to process')
    parser.add_argument('--username', help='Username')
    parser.add_argument('--device', default='potato', help='Device ID')
    parser.add_argument('--morning', action='store_true', help='Generate morning report')
    parser.add_argument('--evening', action='store_true', help='Generate evening reminder')
    parser.add_argument('--db', default='/opt/netpet/db/grimoire.db', help='Database path')
    parser.add_argument('--webhook', help='n8n webhook URL')
    
    args = parser.parse_args()
    
    assistant = AIAssistant(db_path=args.db, n8n_webhook_url=args.webhook)
    
    if args.morning:
        # Generate morning report
        response, _ = assistant.process_message(
            message="Generate my morning report",
            username=args.username,
            device_id=args.device
        )
        print(response)
    
    elif args.evening:
        # Generate evening reminder
        response, _ = assistant.process_message(
            message="Evening reminder to log my work",
            username=args.username,
            device_id=args.device
        )
        print(response)
    
    elif args.message:
        # Process message
        response, intent = assistant.process_message(
            message=args.message,
            username=args.username,
            device_id=args.device
        )
        print(f"Intent: {intent}")
        print(f"Response: {response}")
    
    else:
        print("Error: Specify --message, --morning, or --evening")
        sys.exit(1)

