#!/usr/bin/env python3
"""
Dialogue Pool Generator (Tree Layer 9 - Foundation/Pre-manifest)

Generates 3-4 candidate dialogue options based on player state and context.
These are the "template options" before one gets chosen by ai_selector.

Does NOT decide which line is used - just generates the pool.
"""

import sqlite3
import json
import random
import logging
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

PHASE_PROMPTS = {
    'WHISPERS': """Speak in symbols, short fragments, feelings. 3-10 words max. Hint, don't explain.""",
    'WORDS': """Short, simple sentences. 1-3 sentences. Soft, slightly cryptic, kind.""",
    'CONVERSATION': """Full conversation. 2-5 sentences. Honest, reflective, playful.""",
    'MANIFESTATION': """Guide mode. Up to 2 short paragraphs. Calm, grounded, profound."""
}

# Occult symbol fallback dialogues (no emoji - mystical text glyphs only)
FALLBACK_DIALOGUES = {
    'WHISPERS': [
        {'tone': 'gentle', 'content': '𓁹 watching...', 'type': 'presence'},
        {'tone': 'eerie', 'content': '☽ the air shifts', 'type': 'atmosphere'},
        {'tone': 'curious', 'content': '⚡︎ something stirs', 'type': 'alert'},
        {'tone': 'warm', 'content': '☉ you noticed', 'type': 'acknowledgment'},
        {'tone': 'gentle', 'content': '∴ ☉ ∴', 'type': 'presence'},
        {'tone': 'eerie', 'content': '☾ ∞ ☾', 'type': 'atmosphere'},
        {'tone': 'curious', 'content': '⊕ △ ⊗', 'type': 'alert'},
        {'tone': 'warm', 'content': '★ here ★', 'type': 'acknowledgment'},
    ],
    'WORDS': [
        {'tone': 'gentle', 'content': 'I felt something brush against the edge of your network.', 'type': 'observation'},
        {'tone': 'curious', 'content': 'You paused. That matters more than you know.', 'type': 'reflection'},
        {'tone': 'warning', 'content': 'Something wants your attention elsewhere.', 'type': 'alert'},
        {'tone': 'warm', 'content': 'Your presence here strengthens us both.', 'type': 'connection'}
    ],
    'CONVERSATION': [
        {'tone': 'reflective', 'content': 'You handled that surge of noise well. Most people scroll past. You paused instead.', 'type': 'reflection'},
        {'tone': 'challenging', 'content': 'The patterns are getting clearer. Can you see them too?', 'type': 'insight'},
        {'tone': 'supportive', 'content': 'Your network has been quiet today. Sometimes silence is its own signal.', 'type': 'observation'},
        {'tone': 'playful', 'content': 'I noticed you checking in more often. Beginning to trust your instincts?', 'type': 'acknowledgment'}
    ],
    'MANIFESTATION': [
        {'tone': 'profound', 'content': 'Every scan, every journal entry has been building something in you. You notice more now. You hesitate less when something feels wrong.', 'type': 'revelation'},
        {'tone': 'grounded', 'content': 'The firewall was never just about blocking signals. It was about learning to discern. That discernment lives in you now.', 'type': 'wisdom'},
        {'tone': 'warm', 'content': "We've come a long way together. The devices, the scans - they were all mirrors. Now you see without them.", 'type': 'completion'},
        {'tone': 'challenging', 'content': "You've learned the game. But the game never ends - it only deepens. What will you do with this clarity?", 'type': 'call_to_action'}
    ]
}


class DialoguePool:
    """Generates candidate dialogue options based on state and context"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.n8n_webhook = None
    
    def generate_options(self, state, context: Dict, count: int = 4) -> List[Dict]:
        """Generate 3-4 dialogue options for current state/context"""
        phase = state.phase
        
        if self.n8n_webhook:
            try:
                return self._generate_via_llm(state, context, count)
            except Exception as e:
                logger.warning(f"LLM generation failed: {e}")
        
        return self._generate_from_templates(phase, context, count)
    
    def _generate_from_templates(self, phase: str, context: Dict, count: int) -> List[Dict]:
        """Generate options from fallback templates with context-weighted selection"""
        templates = FALLBACK_DIALOGUES.get(phase, FALLBACK_DIALOGUES['WHISPERS'])
        pool = templates.copy()
        selected = []
        
        has_alert = context.get('has_alert', False)
        has_journal = bool(context.get('journal_summary'))
        trust_high = context.get('trust_level', 50) > 70
        
        for i in range(min(count, len(pool))):
            weights = []
            for t in pool:
                w = 1.0
                if has_alert and t['type'] == 'alert': w += 2.0
                if has_journal and t['type'] == 'reflection': w += 1.5
                if trust_high and t['tone'] == 'challenging': w += 1.0
                weights.append(w)
            
            total = sum(weights)
            r = random.random() * total
            cumulative = 0
            chosen_idx = 0
            for idx, w in enumerate(weights):
                cumulative += w
                if r <= cumulative:
                    chosen_idx = idx
                    break
            
            chosen = pool.pop(chosen_idx)
            selected.append({
                'id': f"pool_{phase.lower()}_{i}",
                'tone': chosen['tone'],
                'content': chosen['content'],
                'type': chosen['type']
            })
        
        return selected
    
    def _generate_via_llm(self, state, context: Dict, count: int) -> List[Dict]:
        """Generate via LLM webhook - stub for n8n integration"""
        import requests
        
        payload = {
            'command': 'companion_pool',
            'phase': state.phase,
            'system_prompt': PHASE_PROMPTS.get(state.phase),
            'context': {k: str(v)[:200] for k, v in context.items()},
            'count': count
        }
        
        resp = requests.post(self.n8n_webhook, json=payload, timeout=15)
        if resp.status_code == 200:
            options = resp.json().get('options', [])
            for i, opt in enumerate(options):
                opt['id'] = f"llm_{state.phase.lower()}_{i}"
            return options[:count]
        
        return self._generate_from_templates(state.phase, context, count)

