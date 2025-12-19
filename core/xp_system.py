#!/usr/bin/env python3
"""
NetPet XP & Achievement System

Gamified security - earn XP for protecting yourself, hunting threats, and improving OPSEC.
"""

import sqlite3
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

DB_PATH = '/opt/netpet/db/grimoire.db'

# XP rewards for actions
XP_REWARDS = {
    # Security wins
    'spyware_found': 500,
    'vulnerability_found': 1000,
    'tracker_found': 200,
    'unknown_device_classified': 50,
    'network_mapped': 200,

    # OPSEC wins
    'account_closed': 100,
    'subscription_cancelled': 25,
    'password_changed': 15,
    'mfa_enabled': 50,

    # Daily actions
    'daily_scan': 10,
    'device_investigated': 25,
    'manual_classification': 50,

    # Streaks
    'perfect_opsec_day': 50,
    'perfect_opsec_week': 500,

    # Captures
    'rf_signal_captured': 5,
    'packet_captured_1mb': 10,
    'ble_device_found': 5,
}

# Achievement definitions
ACHIEVEMENTS = {
    # Privacy Tier
    'ghost_protocol': {
        'name': 'Ghost Protocol',
        'description': 'Remain undetected for 24 hours',
        'icon': '👻',
        'tier': 'privacy',
        'xp_reward': 500,
    },
    'digital_minimalist': {
        'name': 'Digital Minimalist',
        'description': 'Close 10 unused accounts',
        'icon': '🧹',
        'tier': 'privacy',
        'xp_reward': 300,
        'requirement': {'accounts_closed': 10},
    },
    'subscription_slayer': {
        'name': 'Subscription Slayer',
        'description': 'Cancel 5 subscriptions',
        'icon': '💸',
        'tier': 'privacy',
        'xp_reward': 200,
        'requirement': {'subscriptions_cancelled': 5},
    },
    'vpn_warrior': {
        'name': 'VPN Warrior',
        'description': '30 days always-on VPN',
        'icon': '🛡️',
        'tier': 'privacy',
        'xp_reward': 1000,
    },

    # Hunter Tier
    'tracker_hunter': {
        'name': 'Tracker Hunter',
        'description': 'Find 10 tracking devices',
        'icon': '🎯',
        'tier': 'hunter',
        'xp_reward': 500,
        'requirement': {'trackers_found': 10},
    },
    'spyware_slayer': {
        'name': 'Spyware Slayer',
        'description': 'Remove 5 spyware instances',
        'icon': '🗡️',
        'tier': 'hunter',
        'xp_reward': 750,
        'requirement': {'spyware_removed': 5},
    },
    'network_guardian': {
        'name': 'Network Guardian',
        'description': 'Protect network 7 days straight',
        'icon': '🏰',
        'tier': 'hunter',
        'xp_reward': 500,
    },
    'signal_scout': {
        'name': 'Signal Scout',
        'description': 'Capture 100 RF signals',
        'icon': '📡',
        'tier': 'hunter',
        'xp_reward': 300,
        'requirement': {'rf_signals_captured': 100},
    },

    # Hacker Tier
    'port_master': {
        'name': 'Port Master',
        'description': 'Scan 1000 ports',
        'icon': '🔓',
        'tier': 'hacker',
        'xp_reward': 400,
        'requirement': {'ports_scanned': 1000},
    },
    'packet_prophet': {
        'name': 'Packet Prophet',
        'description': 'Capture 1GB traffic',
        'icon': '📦',
        'tier': 'hacker',
        'xp_reward': 500,
    },
    'zero_day': {
        'name': 'Zero Day',
        'description': 'Find a real vulnerability',
        'icon': '💀',
        'tier': 'hacker',
        'xp_reward': 2000,
    },
    'full_compromise': {
        'name': 'Full Compromise',
        'description': 'Complete attack chain (own devices only!)',
        'icon': '👑',
        'tier': 'hacker',
        'xp_reward': 1500,
    },
}

# Level thresholds
LEVELS = [
    (0, 'Noob', '🐣'),
    (500, 'Script Kiddie', '📜'),
    (2000, 'Hacker', '💻'),
    (5000, 'Elite', '⚡'),
    (10000, 'L33t', '🔥'),
    (25000, 'Shadow', '🌑'),
    (50000, 'Ghost', '👻'),
]


class XPManager:
    """Manage XP, levels, and achievements"""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._ensure_tables()

    def _get_db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_tables(self):
        """Create XP tables if needed"""
        conn = self._get_db()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS user_xp (
                user_id TEXT PRIMARY KEY DEFAULT 'default',
                total_xp INTEGER DEFAULT 0,
                lifetime_xp INTEGER DEFAULT 0,
                current_streak INTEGER DEFAULT 0,
                longest_streak INTEGER DEFAULT 0,
                last_active DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS xp_history (
                id INTEGER PRIMARY KEY,
                user_id TEXT DEFAULT 'default',
                action TEXT NOT NULL,
                xp_earned INTEGER NOT NULL,
                details TEXT,
                earned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS achievements_earned (
                id INTEGER PRIMARY KEY,
                user_id TEXT DEFAULT 'default',
                achievement_key TEXT NOT NULL,
                earned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, achievement_key)
            );

            CREATE TABLE IF NOT EXISTS xp_counters (
                user_id TEXT DEFAULT 'default',
                counter_key TEXT NOT NULL,
                count INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, counter_key)
            );

            INSERT OR IGNORE INTO user_xp (user_id) VALUES ('default');
        """)
        conn.commit()
        conn.close()

    def award_xp(self, action: str, multiplier: float = 1.0, details: str = None) -> Dict:
        """Award XP for an action"""
        base_xp = XP_REWARDS.get(action, 0)
        if base_xp == 0:
            return {'success': False, 'reason': f'Unknown action: {action}'}

        xp = int(base_xp * multiplier)

        conn = self._get_db()
        cur = conn.cursor()

        # Update totals
        cur.execute("""
            UPDATE user_xp SET
                total_xp = total_xp + ?,
                lifetime_xp = lifetime_xp + ?,
                last_active = date('now')
            WHERE user_id = 'default'
        """, (xp, xp))

        # Log history
        cur.execute("""
            INSERT INTO xp_history (action, xp_earned, details)
            VALUES (?, ?, ?)
        """, (action, xp, details))

        # Get new total
        cur.execute("SELECT total_xp FROM user_xp WHERE user_id = 'default'")
        new_total = cur.fetchone()[0]

        conn.commit()
        conn.close()

        # Check for level up
        old_level, _, _ = get_level(new_total - xp)
        new_level, level_name, level_icon = get_level(new_total)
        leveled_up = new_level > old_level

        # Increment counter and check achievements
        self._increment_counter(action)
        new_achievements = self._check_achievements()

        return {
            'success': True,
            'xp_earned': xp,
            'total_xp': new_total,
            'level': new_level,
            'level_name': level_name,
            'level_icon': level_icon,
            'leveled_up': leveled_up,
            'new_achievements': new_achievements,
        }

    def _increment_counter(self, action: str):
        """Increment action counter for achievement tracking"""
        # Map actions to counter keys
        counter_map = {
            'tracker_found': 'trackers_found',
            'spyware_found': 'spyware_removed',
            'account_closed': 'accounts_closed',
            'subscription_cancelled': 'subscriptions_cancelled',
            'rf_signal_captured': 'rf_signals_captured',
        }

        counter_key = counter_map.get(action)
        if not counter_key:
            return

        conn = self._get_db()
        conn.execute("""
            INSERT INTO xp_counters (counter_key, count) VALUES (?, 1)
            ON CONFLICT(user_id, counter_key) DO UPDATE SET count = count + 1
        """, (counter_key,))
        conn.commit()
        conn.close()

    def _check_achievements(self) -> List[Dict]:
        """Check if any new achievements unlocked"""
        conn = self._get_db()
        cur = conn.cursor()

        # Get already earned
        cur.execute("SELECT achievement_key FROM achievements_earned WHERE user_id = 'default'")
        earned = {row[0] for row in cur.fetchall()}

        # Get counters
        cur.execute("SELECT counter_key, count FROM xp_counters WHERE user_id = 'default'")
        counters = {row[0]: row[1] for row in cur.fetchall()}

        new_achievements = []

        for key, ach in ACHIEVEMENTS.items():
            if key in earned:
                continue

            req = ach.get('requirement', {})
            if not req:
                continue  # Manual unlock

            # Check if all requirements met
            met = all(counters.get(k, 0) >= v for k, v in req.items())
            if met:
                # Award achievement
                cur.execute("""
                    INSERT INTO achievements_earned (achievement_key) VALUES (?)
                """, (key,))

                # Award bonus XP
                bonus_xp = ach.get('xp_reward', 0)
                if bonus_xp:
                    cur.execute("""
                        UPDATE user_xp SET total_xp = total_xp + ?, lifetime_xp = lifetime_xp + ?
                        WHERE user_id = 'default'
                    """, (bonus_xp, bonus_xp))

                new_achievements.append({
                    'key': key,
                    'name': ach['name'],
                    'icon': ach['icon'],
                    'xp_reward': bonus_xp,
                })

        conn.commit()
        conn.close()
        return new_achievements

    def get_stats(self) -> Dict:
        """Get user XP stats"""
        conn = self._get_db()
        cur = conn.cursor()

        cur.execute("SELECT * FROM user_xp WHERE user_id = 'default'")
        row = cur.fetchone()

        if not row:
            return {'total_xp': 0, 'level': 1, 'level_name': 'Noob'}

        xp = row['total_xp']
        level_num, level_name, level_icon = get_level(xp)
        next_level_xp = get_next_level_xp(xp)

        # Get achievements
        cur.execute("SELECT achievement_key FROM achievements_earned WHERE user_id = 'default'")
        earned_keys = [row[0] for row in cur.fetchall()]

        conn.close()

        return {
            'total_xp': xp,
            'lifetime_xp': row['lifetime_xp'],
            'level': level_num,
            'level_name': level_name,
            'level_icon': level_icon,
            'next_level_xp': next_level_xp,
            'current_streak': row['current_streak'],
            'achievements_earned': len(earned_keys),
            'achievements_total': len(ACHIEVEMENTS),
        }

    def get_achievements(self) -> List[Dict]:
        """Get all achievements with earned status"""
        conn = self._get_db()
        cur = conn.cursor()

        cur.execute("""
            SELECT achievement_key, earned_at FROM achievements_earned
            WHERE user_id = 'default'
        """)
        earned = {row[0]: row[1] for row in cur.fetchall()}
        conn.close()

        result = []
        for key, ach in ACHIEVEMENTS.items():
            result.append({
                'key': key,
                'name': ach['name'],
                'description': ach['description'],
                'icon': ach['icon'],
                'tier': ach['tier'],
                'xp_reward': ach.get('xp_reward', 0),
                'earned': key in earned,
                'earned_at': earned.get(key),
            })
        return result


# Singleton
_xp_manager = None

def get_xp_manager() -> XPManager:
    global _xp_manager
    if _xp_manager is None:
        _xp_manager = XPManager()
    return _xp_manager


# Convenience functions
def award_xp(action: str, multiplier: float = 1.0, details: str = None) -> Dict:
    return get_xp_manager().award_xp(action, multiplier, details)

def get_stats() -> Dict:
    return get_xp_manager().get_stats()

def get_achievements() -> List[Dict]:
    return get_xp_manager().get_achievements()


def get_level(xp: int) -> Tuple[int, str, str]:
    """Get level number, name, and icon for XP amount"""
    level_num = 1
    level_name = 'Noob'
    level_icon = '🐣'

    for threshold, name, icon in LEVELS:
        if xp >= threshold:
            level_num = LEVELS.index((threshold, name, icon)) + 1
            level_name = name
            level_icon = icon

    return level_num, level_name, level_icon


def get_next_level_xp(xp: int) -> Optional[int]:
    """Get XP needed for next level"""
    for threshold, _, _ in LEVELS:
        if xp < threshold:
            return threshold
    return None  # Max level

