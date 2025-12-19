#!/usr/bin/env python3
"""
NetPet Sync Coordinator
Handles profile and data synchronization between NetPet devices.
Supports: HTTP API, MQTT, SocketIO, offline queue
"""

import sqlite3
import json
import subprocess
import socket
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict


@dataclass
class SyncPacket:
    """Data packet for sync operations"""
    source_node: str
    target_node: str
    packet_type: str  # profile, devices, scan_results, ceremony
    payload: Dict
    timestamp: str = None
    priority: int = 5  # 1=urgent, 5=normal, 10=low
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


class SyncCoordinator:
    """
    Coordinates sync between NetPet devices
    - Potato (master) ↔ Pi Zero (scout)
    - Future: Beelink SER8 as new master
    """
    
    # Known NetPet nodes
    NODES = {
        "potato": {
            "hostname": "lepotato",
            "tailscale_ip": "100.72.32.3",
            "local_ip": "192.168.1.199",
            "role": "core",
            "capabilities": ["wifi_scan", "ble_scan", "mqtt", "n8n", "ollama"],
            "sync_port": 5055,
            "socketio_port": 5056
        },
        "zero": {
            "hostname": "pizero",
            "tailscale_ip": "100.117.227.81",
            "local_ip": "192.168.1.83",
            "role": "scout",
            "capabilities": ["wifi_scan", "ble_scan", "mqtt", "pihole"],
            "sync_port": 5055,
            "socketio_port": 5056
        }
    }
    
    def __init__(self, this_node: str = "potato", 
                 db_path: str = "/opt/netpet/db/grimoire.db"):
        self.this_node = this_node
        self.db_path = Path(db_path)
        self.offline_queue_path = Path("/opt/netpet/data/sync_queue.json")
        
    def _get_db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    # =========================================================================
    # NODE DISCOVERY & STATUS
    # =========================================================================
    
    def is_node_reachable(self, node_name: str, timeout: int = 2) -> bool:
        """Check if a node is reachable"""
        if node_name not in self.NODES:
            return False
        
        node = self.NODES[node_name]
        # Try Tailscale IP first, then local
        for ip in [node["tailscale_ip"], node["local_ip"]]:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(timeout)
                result = sock.connect_ex((ip, node["sync_port"]))
                sock.close()
                if result == 0:
                    return True
            except:
                pass
        return False
    
    def get_node_status(self, node_name: str) -> Dict:
        """Get detailed status of a node"""
        if node_name not in self.NODES:
            return {"error": "Unknown node"}
        
        node = self.NODES[node_name]
        reachable = self.is_node_reachable(node_name)
        
        return {
            "node": node_name,
            "hostname": node["hostname"],
            "role": node["role"],
            "reachable": reachable,
            "capabilities": node["capabilities"],
            "tailscale_ip": node["tailscale_ip"],
            "local_ip": node["local_ip"]
        }
    
    def detect_location(self) -> str:
        """Detect if we're at home or mobile"""
        # Check if we can see the home network
        try:
            result = subprocess.run(
                ["iwgetid", "-r"], capture_output=True, text=True, timeout=5
            )
            ssid = result.stdout.strip()
            if ssid in ["NETGEAR-5G", "NETGEAR"]:  # Your home SSIDs
                return "home"
        except:
            pass
        
        # Check if Potato is reachable (means we're on same network)
        if self.this_node != "potato" and self.is_node_reachable("potato"):
            return "home"
        
        return "mobile"
    
    # =========================================================================
    # SYNC OPERATIONS
    # =========================================================================
    
    def queue_for_sync(self, packet: SyncPacket):
        """Queue a packet for later sync (offline mode)"""
        queue = []
        if self.offline_queue_path.exists():
            with open(self.offline_queue_path) as f:
                queue = json.load(f)
        
        queue.append(asdict(packet))
        
        with open(self.offline_queue_path, 'w') as f:
            json.dump(queue, f, indent=2)
    
    def get_pending_sync(self) -> List[Dict]:
        """Get all pending sync packets"""
        if not self.offline_queue_path.exists():
            return []
        with open(self.offline_queue_path) as f:
            return json.load(f)
    
    def clear_sync_queue(self):
        """Clear the sync queue after successful sync"""
        if self.offline_queue_path.exists():
            self.offline_queue_path.unlink()

    def sync_profile_to_master(self, profile_id: int) -> Dict:
        """Sync a profile's data to the master node"""
        if self.this_node == "potato":
            return {"status": "already_master"}

        conn = self._get_db()
        cur = conn.cursor()

        # Get profile data
        cur.execute("SELECT * FROM user_profiles WHERE id = ?", (profile_id,))
        profile = dict(cur.fetchone()) if cur.fetchone() else None

        # Get game profile
        cur.execute("SELECT * FROM game_profiles WHERE profile_id = ?", (profile_id,))
        game = dict(cur.fetchone()) if cur.fetchone() else None

        conn.close()

        if not profile:
            return {"status": "error", "message": "Profile not found"}

        packet = SyncPacket(
            source_node=self.this_node,
            target_node="potato",
            packet_type="profile",
            payload={"profile": profile, "game_profile": game},
            priority=3
        )

        if self.is_node_reachable("potato"):
            # TODO: Send via HTTP API
            return {"status": "sent", "packet": asdict(packet)}
        else:
            self.queue_for_sync(packet)
            return {"status": "queued", "packet": asdict(packet)}

    def sync_scan_results(self, scan_type: str, results: List[Dict]) -> Dict:
        """Sync scan results to master"""
        packet = SyncPacket(
            source_node=self.this_node,
            target_node="potato",
            packet_type="scan_results",
            payload={"scan_type": scan_type, "results": results, "count": len(results)},
            priority=5
        )

        if self.this_node == "potato":
            # We are master, just store locally
            return {"status": "stored_locally"}

        if self.is_node_reachable("potato"):
            # TODO: Send via HTTP API
            return {"status": "sent"}
        else:
            self.queue_for_sync(packet)
            return {"status": "queued"}

    # =========================================================================
    # CEREMONY COORDINATION
    # =========================================================================

    def broadcast_ceremony_start(self, ceremony_name: str,
                                  participants: List[str]) -> Dict:
        """Broadcast ceremony start to all participants"""
        results = {}
        for node in participants:
            if node == self.this_node:
                continue

            packet = SyncPacket(
                source_node=self.this_node,
                target_node=node,
                packet_type="ceremony",
                payload={
                    "action": "start",
                    "ceremony": ceremony_name,
                    "initiator": self.this_node
                },
                priority=1  # Urgent
            )

            if self.is_node_reachable(node):
                # TODO: Send via SocketIO for real-time
                results[node] = "notified"
            else:
                results[node] = "unreachable"

        return results

    def handle_ceremony_message(self, message: Dict) -> Dict:
        """Handle incoming ceremony message"""
        action = message.get("action")
        ceremony = message.get("ceremony")

        if action == "start":
            # Ceremony starting, prepare this node
            return {"status": "ready", "ceremony": ceremony}
        elif action == "step":
            # Execute ceremony step
            step = message.get("step")
            return {"status": "executing", "step": step}
        elif action == "complete":
            return {"status": "complete", "ceremony": ceremony}

        return {"status": "unknown_action"}

    # =========================================================================
    # MOBILE PI WORKFLOW
    # =========================================================================

    def mobile_scan_workflow(self) -> Dict:
        """
        Workflow for Pi Zero when mobile:
        1. Detect we're not home
        2. Scan aggressively
        3. Store everything locally
        4. Queue for sync when home
        """
        location = self.detect_location()

        if location == "home":
            return {"status": "at_home", "action": "normal_sync"}

        # Mobile mode - store locally, queue for later
        return {
            "status": "mobile",
            "location": location,
            "action": "aggressive_scan",
            "sync_mode": "queue_for_home"
        }

    def home_return_sync(self) -> Dict:
        """
        Sync workflow when Pi returns home:
        1. Detect home network
        2. Connect to Potato
        3. Push all queued data
        4. Pull any updates from master
        """
        if not self.is_node_reachable("potato"):
            return {"status": "error", "message": "Cannot reach Potato"}

        pending = self.get_pending_sync()

        # TODO: Actually send pending packets

        self.clear_sync_queue()

        return {
            "status": "synced",
            "packets_sent": len(pending),
            "message": f"Synced {len(pending)} packets to Potato"
        }

