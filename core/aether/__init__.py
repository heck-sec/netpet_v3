#!/usr/bin/env python3
"""
NetPet Aether - Game Narrative Layer

Tree of Life game architecture modules:
- narrative_state.py (Layer 6): Tracks player stage/phase
- dialogue_pool.py (Layer 9): Creates 3-4 candidate lines
- output_formatter.py (Layer 10): Formats speech by phase
- ai_selector.py (Layer 11): Chooses the right line based on mood/context

Usage:
    from core.aether import NarrativeEngine
    engine = NarrativeEngine()
    response = engine.generate_companion_response(player_id, context)
"""

from .narrative_state import NarrativeState, PlayerNarrativeState
from .dialogue_pool import DialoguePool
from .output_formatter import OutputFormatter
from .ai_selector import AISelector


class NarrativeEngine:
    """
    Main entry point for the game narrative system.
    Orchestrates all four Sephiroth modules.
    """
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.state_machine = NarrativeState(db_path)
        self.dialogue_pool = DialoguePool(db_path)
        self.formatter = OutputFormatter()
        self.selector = AISelector(db_path)
    
    def generate_companion_response(self, player_id: int, context: dict,
                                    channel: str = "telegram") -> str:
        """
        Generate a companion response through the full pipeline.
        
        Args:
            player_id: Player/profile ID
            context: Dict with journal_summary, scan_summary, astro, etc.
            channel: Output channel (telegram, cli, web)
        
        Returns:
            Formatted companion speech string
        """
        # 1. Get current narrative state (Layer 6)
        state = self.state_machine.get_state(player_id)

        # 2. Analyze mood and merge signal tags (Layer 11)
        mood = self.selector.analyze_mood(context)
        tags = self.selector.merge_signal_tags(context.get('raw_events', []))

        # 3. Generate dialogue pool (Layer 9)
        options = self.dialogue_pool.generate_options(state, context)

        # 4. Select best option (Layer 11)
        chosen = self.selector.choose_dialogue(options, state, mood, tags)

        # 5. Format for output (Layer 10)
        formatted = self.formatter.format_output(chosen, state, channel)
        
        return formatted
    
    def apply_event(self, player_id: int, event: dict) -> PlayerNarrativeState:
        """Apply an event to update player state (XP, trust, etc.)"""
        return self.state_machine.apply_event(player_id, event)

    def get_player_state(self, player_id: int) -> PlayerNarrativeState:
        """Get current player narrative state"""
        return self.state_machine.get_state(player_id)


__all__ = [
    'NarrativeEngine',
    'NarrativeState',
    'PlayerNarrativeState',
    'DialoguePool',
    'OutputFormatter',
    'AISelector'
]

