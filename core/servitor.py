#!/usr/bin/env python3
"""
NetPet Servitor System - Bounded Long-Running Agents

Servitors are autonomous agents that perform specific tasks over time.
They can be created, assigned duties, and dismissed.

Game Mechanics:
- Servitors have names, purposes, and lifespans
- They accumulate experience and can level up
- They can be assigned to: monitoring, scanning, investigation, protection
- They report findings and can be queried for status
- They can be "fed" (given resources) to extend lifespan

Database Schema (grimoire.db):
CREATE TABLE servitors (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    purpose TEXT NOT NULL,
    duty TEXT,  -- current assignment
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP,  -- NULL = permanent
    experience INTEGER DEFAULT 0,
    level INTEGER DEFAULT 1,
    status TEXT DEFAULT 'active',  -- active, dormant, dismissed
    config JSON,  -- duty-specific configuration
    last_report TIMESTAMP,
    findings JSON  -- accumulated findings
);
"""

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

DB_PATH = Path("/opt/netpet/db/grimoire.db")

@dataclass
class Servitor:
    id: int
    name: str
    purpose: str
    duty: Optional[str] = None
    created_at: str = None
    expires_at: Optional[str] = None
    experience: int = 0
    level: int = 1
    status: str = 'active'
    config: Dict = None
    last_report: Optional[str] = None
    findings: List = None

# Duty types and their behaviors
DUTIES = {
    'monitor': {
        'description': 'Watch a specific device or network for changes',
        'xp_per_hour': 1,
        'required_config': ['target_uid']
    },
    'scan': {
        'description': 'Periodically scan for new devices or signals',
        'xp_per_hour': 2,
        'required_config': ['protocol', 'interval_minutes']
    },
    'investigate': {
        'description': 'Deep investigation of a target',
        'xp_per_hour': 5,
        'required_config': ['target_uid', 'depth']
    },
    'protect': {
        'description': 'Guard against specific threats',
        'xp_per_hour': 3,
        'required_config': ['threat_type']
    },
    'harvest': {
        'description': 'Collect data from a source over time',
        'xp_per_hour': 2,
        'required_config': ['source', 'data_type']
    }
}

def init_db():
    """Initialize servitor table if not exists"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS servitors (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            purpose TEXT NOT NULL,
            duty TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP,
            experience INTEGER DEFAULT 0,
            level INTEGER DEFAULT 1,
            status TEXT DEFAULT 'active',
            config TEXT,
            last_report TIMESTAMP,
            findings TEXT
        )
    """)
    conn.commit()
    conn.close()

def create_servitor(name: str, purpose: str, lifespan_days: int = None) -> Servitor:
    """Create a new servitor"""
    init_db()
    conn = sqlite3.connect(DB_PATH)
    expires = None
    if lifespan_days:
        expires = (datetime.now() + timedelta(days=lifespan_days)).isoformat()
    
    cursor = conn.execute("""
        INSERT INTO servitors (name, purpose, expires_at, config, findings)
        VALUES (?, ?, ?, '{}', '[]')
    """, (name, purpose, expires))
    
    servitor_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    return Servitor(id=servitor_id, name=name, purpose=purpose, expires_at=expires)

def assign_duty(servitor_id: int, duty: str, config: Dict) -> bool:
    """Assign a duty to a servitor"""
    if duty not in DUTIES:
        return False
    
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        UPDATE servitors SET duty = ?, config = ?, status = 'active'
        WHERE id = ?
    """, (duty, json.dumps(config), servitor_id))
    conn.commit()
    conn.close()
    return True

def list_servitors(status: str = None) -> List[Servitor]:
    """List all servitors, optionally filtered by status"""
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    query = "SELECT * FROM servitors"
    params = []
    if status:
        query += " WHERE status = ?"
        params.append(status)
    
    rows = conn.execute(query, params).fetchall()
    conn.close()
    
    return [Servitor(**dict(row)) for row in rows]

def dismiss_servitor(servitor_id: int):
    """Dismiss (deactivate) a servitor"""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE servitors SET status = 'dismissed' WHERE id = ?", (servitor_id,))
    conn.commit()
    conn.close()

def get_servitor(servitor_id: int) -> Optional[Servitor]:
    """Get a specific servitor"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM servitors WHERE id = ?", (servitor_id,)).fetchone()
    conn.close()
    return Servitor(**dict(row)) if row else None

if __name__ == "__main__":
    # Demo
    init_db()
    print("🔮 Servitor System Ready")
    print(f"Available duties: {list(DUTIES.keys())}")

