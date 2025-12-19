"""
NetPet Network Security Module

Detects current network and enforces security policies based on trust level.

Trust Levels:
    home    - Full access, all features enabled
    work    - Limited personal data, work-appropriate
    trusted - Most features, friend's network
    public  - Restricted, coffee shop mode
    hostile - Lockdown, unknown/suspicious network
    unknown - Not yet classified
"""

import subprocess
import sqlite3
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class TrustLevel(Enum):
    HOME = "home"
    WORK = "work"
    TRUSTED = "trusted"
    PUBLIC = "public"
    HOSTILE = "hostile"
    UNKNOWN = "unknown"


@dataclass
class SecurityContext:
    """Current security context based on network"""
    ssid: Optional[str]
    bssid: Optional[str]
    trust_level: TrustLevel
    network_id: Optional[str]
    is_home: bool
    is_work: bool
    
    # Permissions
    can_view_passwords: bool
    can_generate_totp: bool
    can_view_wifi_creds: bool
    can_pentest: bool
    requires_auth: bool
    stealth_mode: bool


class NetworkSecurity:
    """Network security detection and policy enforcement"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
    
    def get_current_ssid(self) -> Tuple[Optional[str], Optional[str]]:
        """Get current WiFi SSID and BSSID"""
        try:
            # Try iwgetid first (most reliable)
            result = subprocess.run(
                ['iwgetid', '-r'],
                capture_output=True, text=True, timeout=5
            )
            ssid = result.stdout.strip() if result.returncode == 0 else None
            
            # Get BSSID
            result_bssid = subprocess.run(
                ['iwgetid', '-a', '-r'],
                capture_output=True, text=True, timeout=5
            )
            bssid = result_bssid.stdout.strip().upper() if result_bssid.returncode == 0 else None
            
            return ssid, bssid
            
        except Exception:
            return None, None
    
    def get_network_trust(self, ssid: str) -> Dict:
        """Look up network trust level from database"""
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT id, trust_level, is_home_network, is_work_network
                FROM networks
                WHERE ssid = ?
            """, (ssid,))
            
            row = cursor.fetchone()
            conn.close()
            
            if row:
                return {
                    'network_id': row['id'],
                    'trust_level': row['trust_level'] or 'unknown',
                    'is_home': bool(row['is_home_network']),
                    'is_work': bool(row['is_work_network'])
                }
            
            return {'network_id': None, 'trust_level': 'unknown', 'is_home': False, 'is_work': False}
            
        except Exception:
            return {'network_id': None, 'trust_level': 'unknown', 'is_home': False, 'is_work': False}
    
    def get_security_context(self) -> SecurityContext:
        """Get current security context based on connected network"""
        ssid, bssid = self.get_current_ssid()
        
        if not ssid:
            # No network - treat as hostile/offline
            return SecurityContext(
                ssid=None, bssid=None,
                trust_level=TrustLevel.HOSTILE,
                network_id=None, is_home=False, is_work=False,
                can_view_passwords=False, can_generate_totp=False,
                can_view_wifi_creds=False, can_pentest=False,
                requires_auth=True, stealth_mode=True
            )
        
        # Look up network trust
        net_info = self.get_network_trust(ssid)
        trust = TrustLevel(net_info['trust_level']) if net_info['trust_level'] in [t.value for t in TrustLevel] else TrustLevel.UNKNOWN
        
        # Apply security policies based on trust level
        return self._apply_policies(ssid, bssid, trust, net_info)
    
    def _apply_policies(self, ssid: str, bssid: str, trust: TrustLevel, net_info: Dict) -> SecurityContext:
        """Apply security policies based on trust level"""
        
        # Default restrictive
        ctx = SecurityContext(
            ssid=ssid, bssid=bssid,
            trust_level=trust,
            network_id=net_info.get('network_id'),
            is_home=net_info.get('is_home', False),
            is_work=net_info.get('is_work', False),
            can_view_passwords=False,
            can_generate_totp=False,
            can_view_wifi_creds=False,
            can_pentest=False,
            requires_auth=True,
            stealth_mode=False
        )
        
        if trust in [TrustLevel.HOME, TrustLevel.TRUSTED]:
            ctx.can_view_passwords = True
            ctx.can_generate_totp = True
            ctx.can_view_wifi_creds = True
            ctx.can_pentest = True
            ctx.requires_auth = False
            
        elif trust == TrustLevel.WORK:
            ctx.can_generate_totp = True  # Need TOTP at work
            ctx.requires_auth = True      # But require auth first
            
        elif trust == TrustLevel.PUBLIC:
            ctx.requires_auth = True
            
        elif trust == TrustLevel.HOSTILE:
            ctx.stealth_mode = True
            ctx.requires_auth = True
        
        return ctx

