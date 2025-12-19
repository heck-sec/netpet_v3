#!/usr/bin/env python3
"""
NetPet Game Engine
Handles XP, levels, achievements, and gamification for OPSEC liberation.

Terminology:
- Spell: A command (immediate action)
- Ritual: A service/daemon (continuous process)
- Ceremony: Multi-device synchronized operation
- Daemon: Background helper spirit (Greek daimon - not evil!)
- Grimoire: The database (book of magical knowledge)
"""

import sqlite3
import json
import subprocess
from pathlib import Path
from typing import Dict, Optional, List, Tuple
from datetime import datetime, date
from dataclasses import dataclass, asdict


@dataclass
class SpellCast:
    """Record of a spell (command) being cast"""
    spell_name: str
    profile_id: int
    device_node: str
    xp_earned: int
    element: str  # air, fire, water, earth, void
    timestamp: str = None
    result: str = "success"

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


@dataclass
class CeremonySession:
    """A multi-device synchronized operation"""
    ceremony_name: str
    participants: List[str]
    initiated_by: str
    started_at: str
    status: str  # preparing, active, complete, failed
    current_step: int = 0
    total_steps: int = 0


class GameEngine:
    """Manages gamification: XP, levels, ranks, achievements"""

    # XP requirements per level (exponential curve)
    LEVEL_XP = [0, 100, 250, 500, 1000, 2000, 3500, 5500, 8000, 11000, 15000]
    
    # XP rewards for actions
    XP_REWARDS = {
        'account_created': 10,
        'account_secured': 25,      # Added MFA
        'account_migrated': 50,     # Migrated off corporate
        'account_deleted': 30,      # Deleted corporate account
        'device_discovered': 5,
        'device_classified': 10,
        'vulnerability_found': 20,
        'vulnerability_fixed': 35,
        'breach_prevented': 100,
        'daily_login': 5,
        'streak_7_days': 50,
        'streak_30_days': 200,
    }

    # Rank thresholds
    OPSEC_RANKS = [
        (0, 'novice', '🌱'),
        (100, 'apprentice', '📚'),
        (500, 'adept', '🔧'),
        (2000, 'expert', '⚡'),
        (10000, 'master', '👑'),
    ]
    
    HACKER_RANKS = [
        (0, 'script_kiddie', '👶'),
        (50, 'hacker', '💻'),
        (200, 'cracker', '🔓'),
        (1000, 'wizard', '🧙'),
        (5000, 'legend', '🌟'),
    ]

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path

    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    # =========================================================================
    # GAME PROFILE MANAGEMENT
    # =========================================================================

    def get_or_create_game_profile(self, profile_id: int) -> Dict:
        """Get or create game profile for a user profile"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM game_profiles WHERE profile_id = ?", (profile_id,))
        row = cursor.fetchone()
        
        if not row:
            cursor.execute("""
                INSERT INTO game_profiles (profile_id, created_at, updated_at)
                VALUES (?, ?, ?)
            """, (profile_id, datetime.now().isoformat(), datetime.now().isoformat()))
            conn.commit()
            cursor.execute("SELECT * FROM game_profiles WHERE profile_id = ?", (profile_id,))
            row = cursor.fetchone()
        
        conn.close()
        
        profile = dict(row)
        # Parse JSON fields
        for field in ['unlocked_features', 'unlocked_themes', 'unlocked_personas']:
            if profile.get(field):
                profile[field] = json.loads(profile[field])
            else:
                profile[field] = []
        
        return profile

    def get_level_from_xp(self, xp: int) -> Tuple[int, int, int]:
        """Get level info from XP. Returns (level, xp_in_level, xp_to_next)"""
        level = 1
        for i, threshold in enumerate(self.LEVEL_XP):
            if xp >= threshold:
                level = i + 1
            else:
                break
        
        if level >= len(self.LEVEL_XP):
            return level, 0, 0  # Max level
        
        current_threshold = self.LEVEL_XP[level - 1]
        next_threshold = self.LEVEL_XP[level] if level < len(self.LEVEL_XP) else self.LEVEL_XP[-1]
        
        xp_in_level = xp - current_threshold
        xp_to_next = next_threshold - current_threshold
        
        return level, xp_in_level, xp_to_next

    # =========================================================================
    # XP AND PROGRESSION
    # =========================================================================

    def award_xp(self, profile_id: int, action: str, 
                 custom_amount: Optional[int] = None) -> Tuple[int, bool]:
        """
        Award XP for an action. Returns (xp_awarded, leveled_up)
        """
        xp_amount = custom_amount or self.XP_REWARDS.get(action, 10)
        
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Get current state
        game_profile = self.get_or_create_game_profile(profile_id)
        old_level = game_profile['level']
        new_xp = game_profile['xp'] + xp_amount
        
        # Calculate new level
        new_level, xp_in_level, xp_to_next = self.get_level_from_xp(new_xp)
        leveled_up = new_level > old_level
        
        # Update profile
        cursor.execute("""
            UPDATE game_profiles 
            SET xp = ?, level = ?, xp_to_next_level = ?, updated_at = ?
            WHERE profile_id = ?
        """, (new_xp, new_level, xp_to_next, datetime.now().isoformat(), profile_id))
        
        conn.commit()
        conn.close()
        
        return xp_amount, leveled_up

    def add_points(self, profile_id: int, point_type: str, amount: int) -> bool:
        """Add points of a specific type"""
        valid_types = ['opsec_points', 'discovery_points', 
                      'liberation_points', 'pentest_points']
        if point_type not in valid_types:
            return False
        
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(f"""
            UPDATE game_profiles 
            SET {point_type} = {point_type} + ?, updated_at = ?
            WHERE profile_id = ?
        """, (amount, datetime.now().isoformat(), profile_id))
        success = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return success

    # =========================================================================
    # STREAKS
    # =========================================================================

    def check_daily_streak(self, profile_id: int) -> Tuple[int, int, bool]:
        """
        Check and update daily streak. Returns (streak, xp_earned, is_new_record)
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT daily_streak, longest_streak, last_activity_date
            FROM game_profiles WHERE profile_id = ?
        """, (profile_id,))
        row = cursor.fetchone()

        if not row:
            self.get_or_create_game_profile(profile_id)
            return 1, self.XP_REWARDS['daily_login'], False

        today = date.today().isoformat()
        last_date = row['last_activity_date']
        current_streak = row['daily_streak'] or 0
        longest_streak = row['longest_streak'] or 0

        xp_earned = 0
        is_new_record = False

        if last_date == today:
            # Already logged in today
            return current_streak, 0, False

        yesterday = date.fromordinal(date.today().toordinal() - 1).isoformat()

        if last_date == yesterday:
            # Continue streak
            current_streak += 1
            xp_earned = self.XP_REWARDS['daily_login']

            # Bonus XP for streak milestones
            if current_streak == 7:
                xp_earned += self.XP_REWARDS['streak_7_days']
            elif current_streak == 30:
                xp_earned += self.XP_REWARDS['streak_30_days']

            if current_streak > longest_streak:
                longest_streak = current_streak
                is_new_record = True
        else:
            # Streak broken, start new
            current_streak = 1
            xp_earned = self.XP_REWARDS['daily_login']

        # Update database
        cursor.execute("""
            UPDATE game_profiles
            SET daily_streak = ?, longest_streak = ?, last_activity_date = ?,
                updated_at = ?
            WHERE profile_id = ?
        """, (current_streak, longest_streak, today,
              datetime.now().isoformat(), profile_id))

        conn.commit()
        conn.close()

        # Award XP
        if xp_earned > 0:
            self.award_xp(profile_id, 'daily_login', xp_earned)

        return current_streak, xp_earned, is_new_record

    # =========================================================================
    # RANKS
    # =========================================================================

    def get_rank(self, points: int, rank_type: str = 'opsec') -> Tuple[str, str]:
        """Get rank name and emoji for point amount"""
        ranks = self.OPSEC_RANKS if rank_type == 'opsec' else self.HACKER_RANKS

        current_rank = ranks[0]
        for threshold, name, emoji in ranks:
            if points >= threshold:
                current_rank = (name, emoji)

        return current_rank

    def update_ranks(self, profile_id: int) -> Dict:
        """Update all ranks based on points"""
        game_profile = self.get_or_create_game_profile(profile_id)

        opsec_rank, _ = self.get_rank(game_profile['opsec_points'], 'opsec')
        hacker_rank, _ = self.get_rank(game_profile['pentest_points'], 'hacker')

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE game_profiles
            SET opsec_rank = ?, hacker_rank = ?, updated_at = ?
            WHERE profile_id = ?
        """, (opsec_rank, hacker_rank, datetime.now().isoformat(), profile_id))
        conn.commit()
        conn.close()

        return {'opsec_rank': opsec_rank, 'hacker_rank': hacker_rank}

    # =========================================================================
    # STAT TRACKING
    # =========================================================================

    def increment_stat(self, profile_id: int, stat_name: str, amount: int = 1) -> bool:
        """Increment a stat counter"""
        valid_stats = ['accounts_secured', 'accounts_migrated', 'devices_discovered',
                      'vulnerabilities_found', 'breaches_prevented']
        if stat_name not in valid_stats:
            return False

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(f"""
            UPDATE game_profiles
            SET {stat_name} = {stat_name} + ?, updated_at = ?
            WHERE profile_id = ?
        """, (amount, datetime.now().isoformat(), profile_id))
        success = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return success

    # =========================================================================
    # FORMATTING
    # =========================================================================

    def format_game_profile(self, game_profile: Dict) -> str:
        """Format game profile for Telegram display"""
        level = game_profile.get('level', 1)
        xp = game_profile.get('xp', 0)
        xp_to_next = game_profile.get('xp_to_next_level', 100)

        # Progress bar
        if xp_to_next > 0:
            _, xp_in_level, xp_needed = self.get_level_from_xp(xp)
            progress = int((xp_in_level / xp_needed) * 10) if xp_needed > 0 else 10
        else:
            progress = 10
        bar = '█' * progress + '░' * (10 - progress)

        text = f"🎮 <b>Level {level}</b>\n"
        text += f"[{bar}] {xp} XP\n\n"

        # Ranks
        opsec_rank = game_profile.get('opsec_rank', 'novice')
        hacker_rank = game_profile.get('hacker_rank', 'script_kiddie')
        _, opsec_emoji = self.get_rank(game_profile.get('opsec_points', 0), 'opsec')
        _, hacker_emoji = self.get_rank(game_profile.get('pentest_points', 0), 'hacker')

        text += f"{opsec_emoji} OPSEC: <b>{opsec_rank.replace('_', ' ').title()}</b>\n"
        text += f"{hacker_emoji} Hacker: <b>{hacker_rank.replace('_', ' ').title()}</b>\n\n"

        # Points
        text += f"🛡️ OPSEC: {game_profile.get('opsec_points', 0)}\n"
        text += f"🔍 Discovery: {game_profile.get('discovery_points', 0)}\n"
        text += f"🦅 Liberation: {game_profile.get('liberation_points', 0)}\n"
        text += f"💉 Pentest: {game_profile.get('pentest_points', 0)}\n\n"

        # Streak
        streak = game_profile.get('daily_streak', 0)
        longest = game_profile.get('longest_streak', 0)
        if streak > 0:
            text += f"🔥 Streak: {streak} days (Best: {longest})\n\n"

        # Stats
        text += "<b>Stats:</b>\n"
        text += f"🔐 Accounts Secured: {game_profile.get('accounts_secured', 0)}\n"
        text += f"🦅 Accounts Migrated: {game_profile.get('accounts_migrated', 0)}\n"
        text += f"📡 Devices Discovered: {game_profile.get('devices_discovered', 0)}\n"
        text += f"🐛 Vulns Found: {game_profile.get('vulnerabilities_found', 0)}\n"

        return text

    # =========================================================================
    # SPELLS (Commands)
    # =========================================================================

    # Spell XP rewards by category
    SPELL_XP = {
        # Reconnaissance (Air)
        "/scan": (5, "air"),
        "/devices": (2, "air"),
        "/investigate": (15, "air"),
        "/wifi scan": (5, "air"),
        "/ble scan": (5, "air"),
        "/zigbee scan": (10, "air"),
        "/zwave scan": (10, "air"),
        # Divination (Water)
        "/gps": (3, "water"),
        "/astro": (5, "water"),
        "/morning": (10, "water"),
        "/evening": (10, "water"),
        # Protection (Fire)
        "/stance": (5, "fire"),
        "/trust": (8, "fire"),
        "/block": (10, "fire"),
        # Transmutation (Earth)
        "/classify": (10, "earth"),
        "/name": (5, "earth"),
        "/link": (15, "earth"),
    }

    def record_spell(self, spell_name: str, profile_id: int,
                     device_node: str = "potato", result: str = "success") -> SpellCast:
        """Record a spell (command) cast and award XP"""
        xp, element = self.SPELL_XP.get(spell_name, (1, "void"))

        cast = SpellCast(
            spell_name=spell_name,
            profile_id=profile_id,
            device_node=device_node,
            xp_earned=xp,
            element=element,
            result=result
        )

        if result == "success":
            # Award XP
            self.award_xp(profile_id, 'spell_cast', xp)

            # Award element-specific points
            point_map = {
                "air": "discovery_points",
                "fire": "opsec_points",
                "earth": "opsec_points",
                "water": "discovery_points"
            }
            if element in point_map:
                self.add_points(profile_id, point_map[element], xp)

        return cast

    # =========================================================================
    # RITUALS (Daemons/Services)
    # =========================================================================

    KNOWN_RITUALS = {
        "telegram": {"daemon": "netpet-telegram", "purpose": "Command listener"},
        "monitor": {"daemon": "netpet-monitor", "purpose": "Continuous scanning"},
        "stance": {"daemon": "netpet-stance", "purpose": "Stance-based scanning"},
    }

    def get_ritual_status(self, ritual_name: str) -> Optional[Dict]:
        """Get status of a ritual (daemon/service)"""
        if ritual_name not in self.KNOWN_RITUALS:
            return None

        daemon = self.KNOWN_RITUALS[ritual_name]["daemon"]
        try:
            result = subprocess.run(
                ["systemctl", "is-active", daemon],
                capture_output=True, text=True, timeout=5
            )
            status = result.stdout.strip()
            return {
                "ritual_name": ritual_name,
                "daemon": daemon,
                "status": status,
                "purpose": self.KNOWN_RITUALS[ritual_name]["purpose"]
            }
        except Exception:
            return None

    def list_active_rituals(self) -> List[Dict]:
        """List all running rituals"""
        rituals = []
        for name in self.KNOWN_RITUALS:
            status = self.get_ritual_status(name)
            if status and status["status"] == "active":
                rituals.append(status)
        return rituals

    # =========================================================================
    # CEREMONIES (Multi-device sync)
    # =========================================================================

    def start_ceremony(self, ceremony_name: str, initiator: str,
                       participants: List[str]) -> CeremonySession:
        """Start a ceremony (multi-device operation)"""
        session = CeremonySession(
            ceremony_name=ceremony_name,
            participants=participants,
            initiated_by=initiator,
            started_at=datetime.now().isoformat(),
            status="preparing"
        )
        # TODO: Store in DB and broadcast to participants via MQTT/SocketIO
        return session

