#!/usr/bin/env python3
"""
Output Formatter (Tree Layer 10 - Manifestation/Output)

Takes a chosen dialogue option and formats it for the current phase + channel.
Pure style and formatting - no content decisions.

Phase formatting:
- WHISPERS: Occult text symbols (∴ 𓁹 ☽ ∞ ⊕), cryptic fragments
- WORDS: Short sentences with elemental/planetary symbols
- CONVERSATION: Full dialogue with minimal decoration
- MANIFESTATION: Multi-line, profound, teaching mode

Symbol System: Uses NetPet Symbol System from NETPET_SYMBOL_SYSTEM.md
"""

import re
import random
from typing import Dict, Optional, List

# =============================================================================
# OCCULT SYMBOL POOLS (from SYMBOLS.md / netpet_symbols.tsv)
# These replace emoji with actual mystical text glyphs
# =============================================================================

# WHISPERS Phase (Stages 1-3): Cryptic occult symbols
# Level 1 symbols - basic elements, celestials, directions
WHISPERS_SYMBOLS = {
    'presence': ['𓁹', '☉', '⊙', '◯', '∴'],           # Eye, sun, circled dot, circle
    'alert': ['⚠︎', '⚡︎', '△', '⛤', '⚿'],             # Warning, lightning, triangle, pentagram, key
    'atmosphere': ['☽', '☾', '∞', '☯︎', '◌'],          # Moon phases, infinity, yin-yang
    'connection': ['⊕', '⊗', '★', '✧', '◎'],          # Circled plus/x, stars
    'acknowledgment': ['✓', '∴', '☉', '⬡', '◆'],      # Check, therefore, sun, hexagon
    'mystery': ['𖣠', '۞', '࿋', 'ॐ', '🜀'],            # Gnostic, islamic, tibetan, om, quintessence
    'elements': ['🜂', '🜄', '🜁', '🜃', '🜲'],           # Fire, water, air, earth, regulus
}

# WORDS Phase (Stages 4-6): Planetary and zodiac symbols
WORDS_SYMBOLS = {
    'gentle': '☽',      # Moon
    'eerie': '☾',       # Dark moon
    'curious': '☿',     # Mercury
    'warning': '⚠︎',     # Warning
    'warm': '☉',        # Sun
    'reflective': '♆',  # Neptune
    'challenging': '♂', # Mars
    'playful': '♃',     # Jupiter
    'supportive': '♀',  # Venus
    'profound': '♇',    # Pluto
    'grounded': '♄',    # Saturn
}

# CONVERSATION Phase (Stages 7-9): Minimal, contextual
CONVERSATION_SYMBOLS = {
    'gentle': '◈',
    'eerie': '◉',
    'curious': '◇',
    'warning': '◆',
    'warm': '★',
    'reflective': '☆',
    'challenging': '⬡',
    'playful': '✧',
    'supportive': '✦',
    'profound': '⬢',
    'grounded': '▣',
}

# MANIFESTATION Phase (Stage 10): Transcendent symbols
MANIFESTATION_SYMBOLS = {
    'gentle': 'ॐ',      # Om
    'profound': '🜀',    # Quintessence
    'warm': '☥',        # Ankh
    'wisdom': '𓅓',      # Thoth ibis
    'completion': '∞',  # Infinity
}


class OutputFormatter:
    """Formats companion speech based on phase and channel"""

    def format_output(self, option: Dict, state, channel: str = "telegram") -> str:
        """
        Format chosen dialogue for output.

        Args:
            option: Dict with 'content', 'tone', 'type'
            state: PlayerNarrativeState (has .stage and .phase)
            channel: 'telegram', 'cli', 'web'

        Returns:
            Formatted string ready for output
        """
        content = option.get('content', '')
        tone = option.get('tone', 'gentle')
        msg_type = option.get('type', 'observation')
        phase = state.phase
        stage = getattr(state, 'stage', 1)

        # Stage 1-2: PURE SYMBOLS ONLY (no words)
        if stage <= 2:
            return self._pure_symbols(msg_type)
        # Stage 3: Symbols with tiny fragment
        elif stage == 3:
            return self._symbols_with_fragment(msg_type)
        elif phase == 'WORDS':
            return self._format_words(content, tone, channel)
        elif phase == 'CONVERSATION':
            return self._format_conversation(content, tone, channel)
        else:  # MANIFESTATION
            return self._format_manifestation(content, tone, channel)

    def _pure_symbols(self, msg_type: str) -> str:
        """Stage 1-2: Pure symbols, no words at all"""
        # Gather all available symbols
        all_symbols = []
        for pool in WHISPERS_SYMBOLS.values():
            all_symbols.extend(pool)

        # Remove duplicates and pick 2-4 random symbols
        unique_symbols = list(set(all_symbols))
        count = random.randint(2, 4)
        chosen = random.sample(unique_symbols, min(count, len(unique_symbols)))
        return ' '.join(chosen)

    def _symbols_with_fragment(self, msg_type: str) -> str:
        """Stage 3: Symbol + 1-2 word fragment"""
        symbols = WHISPERS_SYMBOLS.get(msg_type, WHISPERS_SYMBOLS['presence'])
        prefix = random.choice(symbols)

        # Tiny fragments - cryptic hints
        fragments = [
            '...', 'here', 'near', 'shift', 'stir', 'watch', 'wait',
            'sense', 'pulse', 'hum', 'glow', 'drift', 'wake'
        ]
        fragment = random.choice(fragments)
        return f"{prefix} {fragment}"

    def _format_whispers(self, content: str, tone: str, msg_type: str, channel: str) -> str:
        """WHISPERS stage 4+: symbols with short fragments"""
        symbols = WHISPERS_SYMBOLS.get(msg_type, WHISPERS_SYMBOLS['presence'])
        prefix = random.choice(symbols)

        # Strip to essence - take first few words only
        words = content.split()
        # Remove any existing symbols from content (avoid duplication)
        words = [w for w in words if len(w) > 2 or w.isalpha()]
        if len(words) > 4:
            content = ' '.join(words[:3]) + '...'
        else:
            content = ' '.join(words)

        # Lowercase, no punctuation
        content = content.lower().rstrip('.').rstrip(',').strip()

        if not content:
            return self._pure_symbols(msg_type)

        return f"{prefix} {content}"

    def _format_words(self, content: str, tone: str, channel: str) -> str:
        """WORDS: short sentences with planetary/elemental symbols"""
        symbol = WORDS_SYMBOLS.get(tone, '◈')

        # Ensure not too long - max 2 sentences
        sentences = content.split('.')
        if len(sentences) > 2:
            content = '. '.join(sentences[:2]) + '.'

        if channel == 'telegram':
            return f"{symbol} {content}"
        else:
            return content

    def _format_conversation(self, content: str, tone: str, channel: str) -> str:
        """CONVERSATION: full sentences, minimal decoration"""
        symbol = CONVERSATION_SYMBOLS.get(tone, '◈')

        # Add subtle line breaks for readability
        sentences = content.split('. ')
        if len(sentences) > 2:
            mid = len(sentences) // 2
            part1 = '. '.join(sentences[:mid]) + '.'
            part2 = '. '.join(sentences[mid:])
            if not part2.endswith('.'):
                part2 += '.'
            content = f"{part1}\n{part2}"

        if channel == 'telegram':
            return f"{symbol} {content}"
        else:
            return content

    def _format_manifestation(self, content: str, tone: str, channel: str) -> str:
        """MANIFESTATION: profound, teaching mode, transcendent symbols"""
        symbol = MANIFESTATION_SYMBOLS.get(tone, 'ॐ')

        # Allow longer content with structure
        sentences = content.split('. ')
        if len(sentences) > 4:
            mid = len(sentences) // 2
            para1 = '. '.join(sentences[:mid]) + '.'
            para2 = '. '.join(sentences[mid:])
            if not para2.endswith('.'):
                para2 += '.'
            content = f"{para1}\n\n{para2}"

        if channel == 'telegram':
            return f"{symbol}\n{content}"
        else:
            return f"---\n{content}\n---"

    def strip_to_symbols(self, msg_type: str = 'presence') -> str:
        """Generate pure symbol sequence (for very early WHISPERS stage 1)"""
        symbols = WHISPERS_SYMBOLS.get(msg_type, WHISPERS_SYMBOLS['presence'])
        # Return 2-4 random occult symbols
        count = random.randint(2, 4)
        return ' '.join(random.choices(symbols, k=count))

    def get_element_symbol(self, element: str) -> str:
        """Get elemental symbol by name"""
        elements = {'fire': '🜂', 'water': '🜄', 'air': '🜁', 'earth': '🜃', 'spirit': '🜲'}
        return elements.get(element.lower(), '◯')

    def get_planetary_symbol(self, planet: str) -> str:
        """Get planetary symbol by name"""
        planets = {
            'sun': '☉', 'moon': '☽', 'mercury': '☿', 'venus': '♀', 'mars': '♂',
            'jupiter': '♃', 'saturn': '♄', 'uranus': '♅', 'neptune': '♆', 'pluto': '♇'
        }
        return planets.get(planet.lower(), '★')

