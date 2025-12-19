#!/usr/bin/env python3
"""
NetPet Stance Hooks - Actually execute security changes when stance changes
Each stance level controls: DNS routing, MAC behavior, scan intensity, alerts
"""
import subprocess
import sqlite3
import logging
from typing import Dict, Optional
from pathlib import Path

logger = logging.getLogger('netpet.stance_hooks')
DB_PATH = Path("/opt/netpet/db/grimoire.db")

# Stance configurations - what each stance ACTUALLY does
STANCE_CONFIGS = {
    'dormant': {
        'scan_interval': 1800,      # 30 min
        'dns_mode': 'normal',        # Pi-hole only
        'mac_randomize': False,
        'alert_level': 'silent',
        'vpn_required': False,
        'log_level': 'minimal',
        'new_device_action': 'log',  # Just log, don't alert
    },
    'ambient': {
        'scan_interval': 600,        # 10 min
        'dns_mode': 'normal',
        'mac_randomize': False,
        'alert_level': 'subtle',
        'vpn_required': False,
        'log_level': 'normal',
        'new_device_action': 'notify',
    },
    'attentive': {
        'scan_interval': 300,        # 5 min
        'dns_mode': 'strict',        # Extra blocklists
        'mac_randomize': False,
        'alert_level': 'normal',
        'vpn_required': False,
        'log_level': 'verbose',
        'new_device_action': 'alert',
    },
    'vigilant': {
        'scan_interval': 120,        # 2 min
        'dns_mode': 'strict',
        'mac_randomize': True,       # Start randomizing
        'alert_level': 'urgent',
        'vpn_required': True,        # Recommend VPN
        'log_level': 'debug',
        'new_device_action': 'investigate',
    },
    'guardian': {
        'scan_interval': 60,         # 1 min
        'dns_mode': 'lockdown',      # Block non-essential
        'mac_randomize': True,
        'alert_level': 'alarm',
        'vpn_required': True,
        'log_level': 'debug',
        'new_device_action': 'block',  # Auto-block new devices
    },
    'paranoid': {  # Hidden 6th stance
        'scan_interval': 30,         # 30 sec
        'dns_mode': 'tor',           # Route through Tor
        'mac_randomize': True,
        'alert_level': 'alarm',
        'vpn_required': True,
        'log_level': 'debug',
        'new_device_action': 'block',
        'kill_switch': True,         # Drop all if VPN fails
    }
}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def apply_stance(stance_name: str, notify_fn=None) -> Dict:
    """Apply all hooks for a stance change"""
    config = STANCE_CONFIGS.get(stance_name)
    if not config:
        return {'error': f'Unknown stance: {stance_name}'}
    
    results = {'stance': stance_name, 'actions': []}
    
    # 1. Update scan interval in scanner service
    results['actions'].append(set_scan_interval(config['scan_interval']))
    
    # 2. Update DNS mode
    results['actions'].append(set_dns_mode(config['dns_mode']))
    
    # 3. Update alert thresholds
    results['actions'].append(set_alert_level(config['alert_level']))
    
    # 4. Store new device action policy
    results['actions'].append(set_new_device_policy(config['new_device_action']))
    
    # 5. MAC randomization (just flag for now, actual spoof is separate)
    if config.get('mac_randomize'):
        results['actions'].append({'action': 'mac_randomize', 'status': 'enabled'})
    
    # 6. VPN recommendation
    if config.get('vpn_required'):
        results['actions'].append({'action': 'vpn_required', 'status': 'recommended'})
    
    # Notify if callback provided
    if notify_fn:
        emoji = {'dormant': '🟢', 'ambient': '🔵', 'attentive': '🟡', 
                 'vigilant': '🟠', 'guardian': '🔴', 'paranoid': '💀'}.get(stance_name, '⚪')
        notify_fn(f"{emoji} Stance changed to {stance_name.upper()}\n"
                  f"- Scan interval: {config['scan_interval']}s\n"
                  f"- DNS mode: {config['dns_mode']}\n"
                  f"- Alert level: {config['alert_level']}\n"
                  f"- New devices: {config['new_device_action']}")
    
    return results

def set_scan_interval(seconds: int) -> Dict:
    """Update scan interval in settings"""
    try:
        conn = get_db()
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('scan_interval', ?)", (str(seconds),))
        conn.commit()
        conn.close()
        return {'action': 'scan_interval', 'value': seconds, 'status': 'ok'}
    except Exception as e:
        return {'action': 'scan_interval', 'status': 'error', 'error': str(e)}

def set_dns_mode(mode: str) -> Dict:
    """Update DNS mode - normal/strict/lockdown/tor"""
    try:
        conn = get_db()
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('dns_mode', ?)", (mode,))
        conn.commit()
        conn.close()
        # TODO: Actually update Pi-hole blocklists or DNS routing
        return {'action': 'dns_mode', 'value': mode, 'status': 'ok'}
    except Exception as e:
        return {'action': 'dns_mode', 'status': 'error', 'error': str(e)}

def set_alert_level(level: str) -> Dict:
    """Update alert level threshold"""
    try:
        conn = get_db()
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('alert_level', ?)", (level,))
        conn.commit()
        conn.close()
        return {'action': 'alert_level', 'value': level, 'status': 'ok'}
    except Exception as e:
        return {'action': 'alert_level', 'status': 'error', 'error': str(e)}

def set_new_device_policy(policy: str) -> Dict:
    """Update how to handle new devices: log/notify/alert/investigate/block"""
    try:
        conn = get_db()
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('new_device_policy', ?)", (policy,))
        conn.commit()
        conn.close()
        return {'action': 'new_device_policy', 'value': policy, 'status': 'ok'}
    except Exception as e:
        return {'action': 'new_device_policy', 'status': 'error', 'error': str(e)}

