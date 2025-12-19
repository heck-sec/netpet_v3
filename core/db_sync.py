#!/usr/bin/env python3
"""
NetPet Database Sync System
Keeps Pi Zero and Le Potato databases synchronized
Le Potato is the master, Pi Zero syncs up
"""

import sqlite3
import json
import requests
from typing import Dict, List, Optional
from datetime import datetime
import sys
import os


class DBSync:
    """
    Manages database synchronization between nodes
    Organized by the 5 User-Facing Portals (Game, Pen Testing, Network Security, OpSec, Grimoire)
    """

    # 🎮 GAME - Full sync for progression
    GAME_SYNC = [
        'stats',              # Player XP, level, alignment
        'cores',              # Collectible items
        'actions',            # Player action log
        'daily_summaries'     # Daily reports
    ]

    # 🛡️ NETWORK SECURITY - Full sync for monitoring
    NETSEC_SYNC = [
        'devices',            # Master device registry
        'device_locations',   # Location tracking
        'device_metadata',    # User classifications
        'alert_history',      # Security alerts
        'network_issues',     # Detected problems
        'presence_devices'    # Expected devices
    ]

    # 🔐 OPSEC - Metadata tracking only (vault separate)
    OPSEC_SYNC = [
        'metadata_events',    # Privacy audit trail
        'alignment_scores'    # 6-value tracking
    ]

    # 📚 GRIMOIRE - Full sync for knowledge
    GRIMOIRE_SYNC = [
        'journal',            # Daily logs
        'journal_entries',    # Detailed entries
        'locations',          # Location definitions
        'settings',           # App settings
        'netpet_nodes',       # Node registry
        'review_queue',       # Items to review
        'user_profiles'       # User accounts
    ]

    # Combine all sync tables
    SYNC_TABLES = (
        GAME_SYNC +
        NETSEC_SYNC +
        OPSEC_SYNC +
        GRIMOIRE_SYNC
    )

    # 🔍 PEN TESTING - Summary only (not full data)
    SYNC_SUMMARY_TABLES = {
        'investigations': [
            'id', 'device_id', 'mac', 'investigation_type', 'status',
            'risk_score', 'recommended_action', 'ai_analysis',
            'started_at', 'completed_at', 'created_at'
        ]
    }

    # Tables that stay local (too large or ephemeral)
    LOCAL_ONLY_TABLES = [
        'sightings',          # Too much volume
        'captures',           # Files too large
        'wifi_scans',         # Detailed scan data
        'ble_scans',          # Detailed scan data
        'wifi_captures',      # Raw capture data
        'ble_captures',       # Raw capture data
        'ai_conversations',   # AI chat history (local cache)
        'ai_context_cache'    # AI context (local cache)
    ]

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db",
                 node_name: str = "pizero",
                 master_url: str = "http://lepotato.local:5055"):
        self.db_path = db_path
        self.node_name = node_name
        self.master_url = master_url
        self.api_key = os.getenv("NETPET_API_KEY", "netpet_ritual_key_2025")
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_last_sync_time(self) -> Optional[str]:
        """Get timestamp of last successful sync"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT last_sync FROM sync_metadata
            WHERE node_name = ?
        """, (self.node_name,))
        
        row = cursor.fetchone()
        conn.close()
        
        return row['last_sync'] if row else None
    
    def update_sync_time(self, sync_time: str):
        """Update last sync timestamp"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO sync_metadata (node_name, last_sync, status)
            VALUES (?, ?, 'success')
        """, (self.node_name, sync_time))
        
        conn.commit()
        conn.close()
    
    def get_local_changes(self, since: Optional[str] = None) -> Dict:
        """
        Get local changes since last sync (respects data separation rules)

        Args:
            since: ISO timestamp to get changes since

        Returns:
            Dictionary of changes by table
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        changes = {}

        # Sync full tables
        for table in self.SYNC_TABLES:
            try:
                # Check if table exists
                cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
                if not cursor.fetchone():
                    continue

                # Get changes based on timestamp
                if since and table == 'devices':
                    cursor.execute(f"SELECT * FROM {table} WHERE last_seen > ?", (since,))
                elif since and table == 'journal':
                    cursor.execute(f"SELECT * FROM {table} WHERE timestamp > ?", (since,))
                elif since and table == 'journal_entries':
                    cursor.execute(f"SELECT * FROM {table} WHERE created_at > ?", (since,))
                else:
                    # Get all rows for tables without reliable timestamps
                    cursor.execute(f"SELECT * FROM {table}")

                changes[table] = [dict(row) for row in cursor.fetchall()]
            except Exception as e:
                print(f"Warning: Could not sync table {table}: {e}")
                changes[table] = []

        # Sync summary tables (filtered columns)
        for table, columns in self.SYNC_SUMMARY_TABLES.items():
            try:
                cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
                if not cursor.fetchone():
                    continue

                col_list = ', '.join(columns)
                if since:
                    cursor.execute(f"SELECT {col_list} FROM {table} WHERE created_at > ?", (since,))
                else:
                    cursor.execute(f"SELECT {col_list} FROM {table}")

                changes[table] = [dict(row) for row in cursor.fetchall()]
            except Exception as e:
                print(f"Warning: Could not sync summary table {table}: {e}")
                changes[table] = []

        # Skip LOCAL_ONLY_TABLES entirely (they stay on the device that captured them)

        conn.close()

        return changes
    
    def push_to_master(self) -> Dict:
        """
        Push local changes to master (Le Potato)
        
        Returns:
            Sync result
        """
        last_sync = self.get_last_sync_time()
        changes = self.get_local_changes(since=last_sync)
        
        # Count total changes
        total_changes = sum(len(v) for v in changes.values())
        
        if total_changes == 0:
            return {
                'status': 'success',
                'message': 'No changes to sync',
                'changes': 0
            }
        
        # Send to master
        try:
            response = requests.post(
                f"{self.master_url}/api/db/sync",
                json={
                    'node': self.node_name,
                    'last_sync': last_sync,
                    'changes': changes,
                    'timestamp': datetime.now().isoformat()
                },
                headers={'X-API-Key': self.api_key},
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                
                # Update sync time
                self.update_sync_time(datetime.now().isoformat())
                
                return {
                    'status': 'success',
                    'message': f'Synced {total_changes} changes',
                    'changes': total_changes,
                    'result': result
                }
            else:
                return {
                    'status': 'error',
                    'message': f'Master returned {response.status_code}',
                    'changes': 0
                }
        
        except requests.exceptions.RequestException as e:
            return {
                'status': 'error',
                'message': f'Connection failed: {str(e)}',
                'changes': 0
            }
    
    def pull_from_master(self) -> Dict:
        """
        Pull changes from master (Le Potato)
        
        Returns:
            Sync result
        """
        last_sync = self.get_last_sync_time()
        
        try:
            response = requests.get(
                f"{self.master_url}/api/db/sync",
                params={
                    'node': self.node_name,
                    'since': last_sync
                },
                headers={'X-API-Key': self.api_key},
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                changes = data.get('changes', {})
                
                # Apply changes locally
                applied = self._apply_changes(changes)
                
                # Update sync time
                self.update_sync_time(datetime.now().isoformat())
                
                return {
                    'status': 'success',
                    'message': f'Applied {applied} changes from master',
                    'changes': applied
                }
            else:
                return {
                    'status': 'error',
                    'message': f'Master returned {response.status_code}',
                    'changes': 0
                }
        
        except requests.exceptions.RequestException as e:
            return {
                'status': 'error',
                'message': f'Connection failed: {str(e)}',
                'changes': 0
            }
    
    def _apply_changes(self, changes: Dict) -> int:
        """Apply changes from master to local database"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        applied = 0
        
        try:
            # Apply device changes
            for device in changes.get('devices', []):
                cursor.execute("""
                    INSERT OR REPLACE INTO devices (
                        mac, ip, hostname, vendor, oui, classification,
                        first_seen, last_seen, times_seen
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    device['mac'], device['ip'], device['hostname'],
                    device['vendor'], device['oui'], device['classification'],
                    device['first_seen'], device['last_seen'], device['times_seen']
                ))
                applied += 1
            
            # Apply scan changes
            for scan in changes.get('scans', []):
                cursor.execute("""
                    INSERT OR IGNORE INTO scans (
                        mac, ip, vendor, hostname, oui, source, timestamp
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    scan['mac'], scan['ip'], scan['vendor'],
                    scan['hostname'], scan['oui'], scan['source'], scan['timestamp']
                ))
                applied += 1
            
            conn.commit()
        
        except Exception as e:
            conn.rollback()
            print(f"Error applying changes: {e}")
        
        finally:
            conn.close()
        
        return applied
    
    def sync_bidirectional(self) -> Dict:
        """
        Perform bidirectional sync (push then pull)
        
        Returns:
            Combined sync result
        """
        push_result = self.push_to_master()
        pull_result = self.pull_from_master()
        
        return {
            'status': 'success' if push_result['status'] == 'success' and pull_result['status'] == 'success' else 'partial',
            'pushed': push_result['changes'],
            'pulled': pull_result['changes'],
            'push_result': push_result,
            'pull_result': pull_result
        }


# =====================================================
#  CLI INTERFACE
# =====================================================
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='NetPet DB Sync')
    parser.add_argument('action', choices=['push', 'pull', 'sync'], help='Sync action')
    parser.add_argument('--node', default='pizero', help='Node name')
    parser.add_argument('--master', default='http://lepotato.local:5055', help='Master URL')
    parser.add_argument('--db', default='/opt/netpet/db/grimoire.db', help='Database path')
    
    args = parser.parse_args()
    
    sync = DBSync(args.db, args.node, args.master)
    
    if args.action == 'push':
        result = sync.push_to_master()
    elif args.action == 'pull':
        result = sync.pull_from_master()
    else:
        result = sync.sync_bidirectional()
    
    print(json.dumps(result, indent=2))
    
    sys.exit(0 if result['status'] == 'success' else 1)

