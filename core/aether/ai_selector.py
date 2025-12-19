#!/usr/bin/env python3
"""
AI Selector (Tree Layer 11 - Hidden Bridge/Meta-intelligence)

The meta-brain that:
1. Analyzes user's emotional state (mood classifier)
2. Merges signal tags from various sources (RF, camera, scans)
3. Chooses the right dialogue option from the pool

"Given everything I know, this is the one thing I'm going to say right now."
"""

import sqlite3
import json
import random
import logging
from typing import Dict, List, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class AISelector:
    """Selects best dialogue option based on mood, context, and state"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.n8n_webhook = None
    
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def analyze_mood(self, context: Dict) -> Dict:
        """
        Analyze mood from context.
        
        Returns:
            Dict with sentiment (-1 to 1), authenticity_score (0-1), arousal (0-1)
        """
        # Stub implementation - use heuristics for now
        # TODO: Integrate with LLM classifier via n8n
        
        sentiment = 0.0  # neutral
        authenticity = 0.7  # assume mostly authentic
        arousal = 0.3  # assume calm
        
        journal = context.get('journal_summary', '').lower()
        
        # Simple keyword analysis
        positive_words = ['good', 'great', 'happy', 'excited', 'progress', 'fixed', 'done', 'completed']
        negative_words = ['bad', 'stuck', 'frustrated', 'tired', 'angry', 'failed', 'broken', 'stressed']
        avoidant_words = ['fine', 'okay', 'whatever', 'nothing', "don't know", 'busy']
        arousal_words = ['urgent', 'alert', 'new device', 'anomaly', 'warning', 'attack']
        
        for word in positive_words:
            if word in journal:
                sentiment += 0.15
        for word in negative_words:
            if word in journal:
                sentiment -= 0.15
        for word in avoidant_words:
            if word in journal:
                authenticity -= 0.1
        for word in arousal_words:
            if word in journal or word in str(context.get('scan_summary', '')):
                arousal += 0.2
        
        # Check for alerts
        if context.get('has_alert'):
            arousal += 0.3
        
        # Clamp values
        sentiment = max(-1, min(1, sentiment))
        authenticity = max(0, min(1, authenticity))
        arousal = max(0, min(1, arousal))
        
        return {
            'sentiment': round(sentiment, 2),
            'authenticity_score': round(authenticity, 2),
            'arousal': round(arousal, 2)
        }
    
    def merge_signal_tags(self, raw_events: List) -> List[str]:
        """
        Merge and normalize signal tags from various sources.
        
        Args:
            raw_events: List of events (RF sweeps, camera motion, device alerts, etc.)
        
        Returns:
            List of normalized tag strings
        """
        tags = set()
        
        for event in raw_events:
            if isinstance(event, dict):
                event_type = event.get('type', '')
                
                if 'new_device' in event_type or event.get('new_device'):
                    tags.add('new_device_detected')
                if 'motion' in event_type:
                    tags.add('motion_detected')
                if 'rf' in event_type or 'signal' in event_type:
                    tags.add('rf_activity')
                if event.get('anomaly') or 'anomaly' in event_type:
                    tags.add('anomaly_detected')
                if event.get('late_night') or event.get('hour', 12) < 5:
                    tags.add('late_night_activity')
                if event.get('disappeared'):
                    tags.add('device_disappeared')
                    
            elif isinstance(event, str):
                # Direct tag strings
                tags.add(event.lower().replace(' ', '_'))
        
        return list(tags)
    
    def choose_dialogue(self, options: List[Dict], state, mood: Dict, tags: List[str]) -> Dict:
        """
        Choose best dialogue option from pool.
        
        Args:
            options: List of dialogue options from DialoguePool
            state: PlayerNarrativeState
            mood: Dict from analyze_mood()
            tags: List from merge_signal_tags()
        
        Returns:
            Chosen option dict
        """
        if not options:
            return {'id': 'empty', 'tone': 'gentle', 'content': '...', 'type': 'presence'}
        
        # Score each option
        scored = []
        last_id = state.last_dialogue_id
        
        for opt in options:
            score = 10.0  # base score
            tone = opt.get('tone', '')
            opt_type = opt.get('type', '')
            
            # Avoid repetition
            if opt.get('id') == last_id:
                score -= 5
            
            # Mood-based adjustments
            sentiment = mood.get('sentiment', 0)
            arousal = mood.get('arousal', 0)
            trust = state.trust_level
            
            # When user is fragile (negative sentiment), avoid fear-amplifying
            if sentiment < -0.3:
                if tone in ('warning', 'eerie', 'challenging'):
                    score -= 3
                if tone in ('warm', 'gentle', 'supportive'):
                    score += 2
            
            # When trust is high and stable, allow challenging content
            if trust > 70 and arousal < 0.5:
                if tone == 'challenging':
                    score += 2
            
            # Match tags to content type
            if 'anomaly_detected' in tags and opt_type == 'alert':
                score += 3
            if 'new_device_detected' in tags and opt_type in ('alert', 'observation'):
                score += 2
            if 'late_night_activity' in tags and tone == 'eerie':
                score += 1
            
            scored.append((score, opt))
        
        # Sort by score descending
        scored.sort(key=lambda x: x[0], reverse=True)
        
        # Add some randomness - pick from top 2 if scores are close
        if len(scored) > 1 and scored[0][0] - scored[1][0] < 2:
            chosen = random.choice([scored[0][1], scored[1][1]])
        else:
            chosen = scored[0][1]
        
        return chosen

