#!/usr/bin/env python3
"""
NetPet Network Intelligence
Actionable insights instead of generic stats
"""

import sqlite3
import subprocess
import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class NetworkIntel:
    """Provides actionable network intelligence"""

    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path

    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_new_devices(self, hours: int = 24) -> List[Dict]:
        """Devices first seen in last N hours"""
        conn = self.get_connection()
        cursor = conn.cursor()
        since = (datetime.now() - timedelta(hours=hours)).isoformat()

        cursor.execute("""
            SELECT d.uid, d.mac, d.vendor, d.ip,
                   dd.hostname, dd.custom_name, dd.purpose,
                   dc.device_type, d.first_seen
            FROM devices d
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            WHERE d.first_seen >= ?
            ORDER BY d.first_seen DESC
        """, (since,))

        devices = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return devices

    def get_disappeared_devices(self, expected_hours: int = 12, missing_hours: int = 24) -> List[Dict]:
        """Devices usually seen but now missing"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Devices that were active regularly but not seen in missing_hours
        missing_since = (datetime.now() - timedelta(hours=missing_hours)).isoformat()
        expected_since = (datetime.now() - timedelta(hours=expected_hours * 7)).isoformat()  # Week lookback

        cursor.execute("""
            SELECT d.uid, d.mac, d.vendor, d.ip,
                   dd.hostname, dd.custom_name, dd.purpose,
                   dc.device_type, d.last_seen,
                   dt.trust_level
            FROM devices d
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            WHERE d.last_seen < ?
              AND d.last_seen > ?
              AND dt.trust_level IN ('personal', 'friend', 'allowlist')
            ORDER BY d.last_seen DESC
        """, (missing_since, expected_since))

        devices = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return devices

    def get_overnight_activity(self) -> List[Dict]:
        """Unusual activity between midnight and 6am"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Get today's midnight
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        morning = today.replace(hour=6)

        cursor.execute("""
            SELECT d.uid, d.mac, d.vendor,
                   dd.hostname, dd.custom_name,
                   dc.device_type, d.last_seen,
                   dt.trust_level
            FROM devices d
            LEFT JOIN device_details dd ON d.id = dd.device_id
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            LEFT JOIN device_trust dt ON d.id = dt.device_id
            WHERE d.last_seen BETWEEN ? AND ?
              AND (dt.trust_level IS NULL OR dt.trust_level NOT IN ('personal', 'friend'))
            ORDER BY d.last_seen DESC
        """, (today.isoformat(), morning.isoformat()))

        devices = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return devices

    def get_service_health(self) -> Dict:
        """Check critical services"""
        services = {
            'telegram_bot': 'netpet-telegram',
            'stance_scanner': 'netpet_stance_scanner',
            'dhcp_monitor': 'dhcp_monitor',
            'n8n': 'n8n'
        }

        results = {}
        for name, service in services.items():
            try:
                result = subprocess.run(
                    ['systemctl', 'is-active', service],
                    capture_output=True, text=True, timeout=5
                )
                results[name] = result.stdout.strip() == 'active'
            except:
                results[name] = None  # Unknown

        return results

    def get_recent_alerts(self, hours: int = 24) -> List[Dict]:
        """Get alerts from last N hours"""
        conn = self.get_connection()
        cursor = conn.cursor()
        since = (datetime.now() - timedelta(hours=hours)).isoformat()

        cursor.execute("""
            SELECT alert_type, message, sent_at
            FROM alert_history
            WHERE sent_at >= ?
            ORDER BY sent_at DESC
            LIMIT 10
        """, (since,))

        alerts = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return alerts

    def get_morning_intel(self) -> Dict:
        """Get actionable morning intelligence"""
        try:
            from core.dns_health import get_dns_health
            dns = get_dns_health()
        except Exception:
            dns = {}

        return {
            'new_devices': self.get_new_devices(24),
            'disappeared_devices': self.get_disappeared_devices(),
            'overnight_activity': self.get_overnight_activity(),
            'services': self.get_service_health(),
            'alerts': self.get_recent_alerts(24),
            'dns': dns,
            'generated_at': datetime.now().isoformat()
        }

    def format_morning_intel(self, intel: Dict = None) -> str:
        """Format intel for AI/display"""
        if intel is None:
            intel = self.get_morning_intel()

        msg = ""

        def get_name(d):
            """Get best available name for device"""
            return d.get('custom_name') or d.get('hostname') or d.get('vendor') or d.get('mac', '?')[:8]

        # New devices (most important!)
        new_devs = intel.get('new_devices', [])
        if new_devs:
            msg += f"🆕 NEW DEVICES ({len(new_devs)}):\n"
            for d in new_devs[:5]:
                name = get_name(d)
                dtype = d.get('device_type') or 'unknown'
                msg += f"  • {name} ({dtype})\n"
            if len(new_devs) > 5:
                msg += f"  ... and {len(new_devs) - 5} more\n"
            msg += "\n"

        # Disappeared trusted devices
        missing = intel.get('disappeared_devices', [])
        if missing:
            msg += f"⚠️ MISSING TRUSTED DEVICES ({len(missing)}):\n"
            for d in missing[:3]:
                name = get_name(d)
                last = d.get('last_seen', '?')
                last_str = last[:10] if last and len(last) >= 10 else last
                msg += f"  • {name} (last: {last_str})\n"
            msg += "\n"

        # Overnight strangers
        overnight = intel.get('overnight_activity', [])
        if overnight:
            msg += f"🌙 OVERNIGHT ACTIVITY ({len(overnight)} unknown devices):\n"
            for d in overnight[:3]:
                name = get_name(d)
                last = d.get('last_seen', '?')
                time_str = last[11:16] if last and len(last) >= 16 else '?'
                msg += f"  • {name} at {time_str}\n"
            msg += "\n"

        # Service health
        services = intel.get('services', {})
        down_services = [k for k, v in services.items() if v is False]
        if down_services:
            msg += f"🔴 SERVICES DOWN: {', '.join(down_services)}\n\n"

        # DNS status
        dns = intel.get('dns', {})
        if dns.get('fallback_active'):
            msg += f"⚠️ DNS: Pi-hole DOWN, using {dns.get('active_dns')}\n\n"

        # Alerts
        alerts = intel.get('alerts', [])
        if alerts:
            msg += f"🚨 ALERTS ({len(alerts)}):\n"
            for a in alerts[:3]:
                msg += f"  • {a.get('alert_type', '?')}: {a.get('message', '?')[:40]}\n"
            msg += "\n"

        # If nothing notable, say so
        if not msg:
            msg = "✅ All quiet. No new devices, no alerts, services healthy.\n"

        return msg


def format_intel_for_ai(intel: Dict) -> str:
    """Format intel as structured text for AI consumption"""
    def get_name(d):
        return d.get('custom_name') or d.get('hostname') or d.get('vendor') or 'unknown'

    lines = ["=== NETWORK INTELLIGENCE REPORT ===", f"Generated: {intel.get('generated_at', 'now')}", ""]

    # New devices
    new_devs = intel.get('new_devices', [])
    lines.append(f"NEW DEVICES (last 24h): {len(new_devs)}")
    for d in new_devs:
        name = get_name(d)
        lines.append(f"  - {name} | {d.get('device_type', 'unknown')} | MAC: {d.get('mac', '?')}")
    lines.append("")

    # Missing devices
    missing = intel.get('disappeared_devices', [])
    lines.append(f"MISSING TRUSTED DEVICES: {len(missing)}")
    for d in missing:
        name = get_name(d)
        lines.append(f"  - {name} | last seen: {d.get('last_seen', '?')}")
    lines.append("")

    # Overnight activity
    overnight = intel.get('overnight_activity', [])
    lines.append(f"OVERNIGHT STRANGERS (midnight-6am): {len(overnight)}")
    for d in overnight:
        name = get_name(d)
        lines.append(f"  - {name} at {d.get('last_seen', '?')}")
    lines.append("")

    # Services
    services = intel.get('services', {})
    lines.append("SERVICE STATUS:")
    for svc, status in services.items():
        icon = "✅" if status else ("❌" if status is False else "❓")
        lines.append(f"  {icon} {svc}")
    lines.append("")

    # DNS
    dns = intel.get('dns', {})
    lines.append(f"DNS: {'Pi-hole OFFLINE - using ' + str(dns.get('active_dns')) if dns.get('fallback_active') else 'Pi-hole OK'}")

    return "\n".join(lines)

