#!/usr/bin/env python3
"""
Narrative State Machine (Tree Layer 6 - Identity/Meaning)

Tracks player's journey stage and determines what kind of interaction
NetPet should have with them.

Stages 1-10 mapped to Phases:
- 1-3: WHISPERS (symbols, fragments)
- 4-6: WORDS (short sentences)
- 7-9: CONVERSATION (full dialogue)
- 10: MANIFESTATION (guide mode)

Future: Enneagram personality type integration for personalized interactions
"""

import sqlite3
import json
import logging
from typing import Dict, Optional, List
from datetime import datetime
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

PHASES = {
    'WHISPERS': {'stages': [1, 2, 3], 'output_modes': ['symbols']},
    'WORDS': {'stages': [4, 5, 6], 'output_modes': ['symbols', 'short_text']},
    'CONVERSATION': {'stages': [7, 8, 9], 'output_modes': ['symbols', 'short_text', 'full_text']},
    'MANIFESTATION': {'stages': [10], 'output_modes': ['symbols', 'short_text', 'full_text', 'guide']}
}

STAGE_XP_THRESHOLDS = {
    1: 0, 2: 50, 3: 150, 4: 300, 5: 500,
    6: 800, 7: 1200, 8: 1800, 9: 2500, 10: 3500
}

# XP values aligned with AETHER_ENGINE_SPEC.md
EVENT_XP = {
    # Primary actions (spec canonical values)
    'scan': 5,                    # WiFi/BLE scans
    'ble_scan': 5,                # BLE specific scans
    'classify': 10,               # Device classification
    'investigate': 15,            # Investigation command
    'journal': 10,                # Journal entry
    'journal_deep': 20,           # Deep/long journal entry

    # Secondary actions
    'morning_report': 10,         # Morning ritual
    'evening_report': 5,          # Evening check-in
    'breathe': 5,                 # Breathing exercise
    'companion_interaction': 3,   # Talk to companion
    'alert_acknowledged': 8,      # Respond to anomaly

    # Major events
    'threat_blocked': 20,         # Blocked a threat
    'ritual_complete': 20,        # Completed a ritual
    'secret_found': 15,           # Discovered a secret
    'breakthrough': 50,           # Major insight/milestone
}


@dataclass
class PlayerNarrativeState:
    """Player's narrative journey state"""
    player_id: int
    stage: int = 1
    phase: str = "WHISPERS"
    xp: int = 0
    trust_level: float = 50.0
    archon_pressure: float = 20.0
    enneagram_type: Optional[int] = None  # 1-9, future
    enneagram_wing: Optional[int] = None
    flags: Dict[str, bool] = field(default_factory=dict)
    last_event_type: Optional[str] = None
    last_contact_at: Optional[str] = None
    last_dialogue_id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    
    def __post_init__(self):
        if isinstance(self.flags, str):
            self.flags = json.loads(self.flags) if self.flags else {}
        self.phase = self._calculate_phase()
    
    def _calculate_phase(self) -> str:
        for phase_name, config in PHASES.items():
            if self.stage in config['stages']:
                return phase_name
        return 'MANIFESTATION'
    
    def get_output_modes(self) -> List[str]:
        return PHASES.get(self.phase, PHASES['WHISPERS'])['output_modes']


class NarrativeState:
    """Manages player narrative journey state"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
    
    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_state(self, player_id: int) -> PlayerNarrativeState:
        """Get or create player narrative state"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM narrative_state WHERE player_id = ?", (player_id,))
        row = cursor.fetchone()
        
        if row:
            state = PlayerNarrativeState(
                player_id=row['player_id'], stage=row['stage'], xp=row['xp'],
                trust_level=row['trust_level'], archon_pressure=row['archon_pressure'],
                enneagram_type=row['enneagram_type'], enneagram_wing=row['enneagram_wing'],
                flags=row['flags'], last_event_type=row['last_event_type'],
                last_contact_at=row['last_contact_at'], last_dialogue_id=row['last_dialogue_id'],
                created_at=row['created_at'], updated_at=row['updated_at']
            )
        else:
            now = datetime.now().isoformat()
            cursor.execute("""
                INSERT INTO narrative_state 
                (player_id, stage, xp, trust_level, archon_pressure, flags, created_at, updated_at)
                VALUES (?, 1, 0, 50.0, 20.0, '{}', ?, ?)
            """, (player_id, now, now))
            conn.commit()
            state = PlayerNarrativeState(player_id=player_id, created_at=now, updated_at=now)
        
        conn.close()
        return state
    
    def apply_event(self, player_id: int, event: dict) -> PlayerNarrativeState:
        """Apply event to update player state (XP, trust, stage advancement)"""
        state = self.get_state(player_id)
        event_type = event.get('type', 'interaction')
        
        xp_gain = event.get('xp_override', EVENT_XP.get(event_type, 1))
        new_xp = state.xp + xp_gain
        
        new_stage = state.stage
        for stage, threshold in sorted(STAGE_XP_THRESHOLDS.items(), reverse=True):
            if new_xp >= threshold:
                new_stage = stage
                break
        
        trust_delta = event.get('trust_delta', 0)
        if event_type in ('journal', 'journal_deep', 'companion_interaction'):
            trust_delta += 1
        
        new_trust = max(0, min(100, state.trust_level + trust_delta))
        new_archon = max(0, min(100, state.archon_pressure + event.get('archon_delta', 0)))
        
        flags = state.flags.copy()
        if new_stage > state.stage:
            flags[f'reached_stage_{new_stage}'] = True
            logger.info(f"Player {player_id} advanced to stage {new_stage}!")
        
        now = datetime.now().isoformat()
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE narrative_state SET stage=?, xp=?, trust_level=?, archon_pressure=?,
                flags=?, last_event_type=?, last_contact_at=?, updated_at=?
            WHERE player_id=?
        """, (new_stage, new_xp, new_trust, new_archon, json.dumps(flags), event_type, now, now, player_id))
        conn.commit()
        conn.close()
        
        return self.get_state(player_id)

