#!/usr/bin/env python3
"""
NetPet Daily Report Generator
Combines lunar context, network stats, journal entries, and system health
"""

import sqlite3
import json
from typing import Dict, Optional
from datetime import datetime, timedelta
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

try:
    from core.lunar_utils import get_lunar_context, format_lunar_context
    from core.journal import Journal
    from core.registry import DeviceRegistry
    MODULES_AVAILABLE = True
except ImportError as e:
    print(f"⚠️  Daily report modules not available: {e}")
    MODULES_AVAILABLE = False


class DailyReportGenerator:
    """Generates comprehensive daily reports"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        
        if MODULES_AVAILABLE:
            self.journal = Journal(db_path)
            self.registry = DeviceRegistry(db_path)
        else:
            self.journal = None
            self.registry = None
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_network_stats(self, days: int = 1) -> Dict:
        """
        Get network statistics for the period
        
        Args:
            days: Number of days to look back
        
        Returns:
            Network statistics
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        start_date = datetime.now() - timedelta(days=days)
        
        # Total devices (devices table is still valid for counts)
        cursor.execute("SELECT COUNT(*) FROM devices")
        total_devices = cursor.fetchone()[0]

        # New devices
        cursor.execute("""
            SELECT COUNT(*) FROM devices
            WHERE first_seen >= ?
        """, (start_date.isoformat(),))
        new_devices = cursor.fetchone()[0]

        # Active devices (seen in last 24h)
        cursor.execute("""
            SELECT COUNT(*) FROM devices
            WHERE last_seen >= ?
        """, ((datetime.now() - timedelta(hours=24)).isoformat(),))
        active_devices = cursor.fetchone()[0]

        # Scans performed
        cursor.execute("""
            SELECT COUNT(*) FROM scans
            WHERE timestamp >= ?
        """, (start_date.isoformat(),))
        scan_count = cursor.fetchone()[0]

        # Alerts sent
        cursor.execute("""
            SELECT COUNT(*) FROM alert_history
            WHERE sent_at >= ?
        """, (start_date.isoformat(),))
        alert_count = cursor.fetchone()[0]

        # Device classifications (NORMALIZED - use device_classifications table)
        cursor.execute("""
            SELECT dc.device_type as classification, COUNT(*) as count
            FROM devices d
            LEFT JOIN device_classifications dc ON d.id = dc.device_id
            GROUP BY dc.device_type
        """)
        classifications = {row['classification'] or 'unknown': row['count'] for row in cursor.fetchall()}
        
        conn.close()
        
        return {
            'total_devices': total_devices,
            'new_devices': new_devices,
            'active_devices': active_devices,
            'scan_count': scan_count,
            'alert_count': alert_count,
            'classifications': classifications
        }
    
    def get_system_health(self) -> Dict:
        """
        Get system health status
        
        Returns:
            System health information
        """
        if not self.registry:
            return {'status': 'unknown', 'nodes': []}
        
        summary = self.registry.get_system_summary()
        
        return {
            'status': 'healthy' if summary['online_nodes'] > 0 else 'degraded',
            'nodes': summary['nodes'],
            'online_nodes': summary['online_nodes'],
            'total_nodes': summary['total_nodes']
        }
    
    def generate_morning_report(self, date: Optional[datetime] = None) -> Dict:
        """
        Generate comprehensive morning report
        
        Args:
            date: Date for report (default: today)
        
        Returns:
            Complete report data
        """
        if date is None:
            date = datetime.now()
        
        # Get lunar context
        lunar_context = get_lunar_context(date) if MODULES_AVAILABLE else None
        
        # Get network stats (last 24h)
        network_stats = self.get_network_stats(days=1)
        
        # Get system health
        system_health = self.get_system_health()
        
        # Get journal summary (yesterday)
        yesterday = date - timedelta(days=1)
        journal_summary = self.journal.get_daily_summary(yesterday) if self.journal else None
        
        return {
            'date': date.date().isoformat(),
            'timestamp': date.isoformat(),
            'lunar_context': lunar_context,
            'network_stats': network_stats,
            'system_health': system_health,
            'journal_summary': journal_summary
        }
    
    def format_morning_report(self, report: Dict) -> str:
        """
        Format morning report for Telegram
        
        Args:
            report: Report data
        
        Returns:
            Formatted HTML message
        """
        text = "🌅 <b>Good Morning! NetPet Daily Report</b>\n"
        text += f"📅 {report['date']}\n\n"
        
        # Lunar context
        if report['lunar_context']:
            text += format_lunar_context(report['lunar_context'])
            text += "\n"
        
        # Network stats
        stats = report['network_stats']
        text += "📊 <b>Network Activity (24h)</b>\n"
        text += f"• Total Devices: {stats['total_devices']}\n"
        text += f"• Active Devices: {stats['active_devices']}\n"
        
        if stats['new_devices'] > 0:
            text += f"• 🆕 New Devices: {stats['new_devices']}\n"
        
        text += f"• Scans Performed: {stats['scan_count']}\n"
        
        if stats['alert_count'] > 0:
            text += f"• 🚨 Alerts Sent: {stats['alert_count']}\n"
        
        text += "\n"
        
        # Device classifications
        if stats['classifications']:
            text += "<b>Device Types:</b>\n"
            for classification, count in sorted(stats['classifications'].items(), key=lambda x: x[1], reverse=True):
                if classification and count > 0:
                    emoji = {
                        'personal': '👤',
                        'infrastructure': '🏢',
                        'netpet': '🤖',
                        'unknown': '❓',
                        'blocked': '🚫'
                    }.get(classification, '•')
                    text += f"{emoji} {classification.title()}: {count}\n"
            text += "\n"
        
        # System health
        health = report['system_health']
        status_emoji = '✅' if health['status'] == 'healthy' else '⚠️'
        text += f"{status_emoji} <b>System Health:</b> {health['status'].title()}\n"
        text += f"• Nodes Online: {health['online_nodes']}/{health['total_nodes']}\n"
        
        for node in health['nodes']:
            node_emoji = '🟢' if node['status'] == 'online' else '🔴'
            text += f"  {node_emoji} {node['name']}: {node['status']}\n"
        
        text += "\n"
        
        # Journal summary
        if report['journal_summary'] and report['journal_summary']['total_entries'] > 0:
            journal = report['journal_summary']
            text += f"📔 <b>Yesterday's Work</b>\n"
            text += f"• Total Entries: {journal['total_entries']}\n"
            
            if journal['by_project']:
                text += "<b>Projects:</b>\n"
                for project, count in journal['by_project'].items():
                    text += f"  • {project}: {count} entries\n"
            
            text += "\n"
        
        text += "Have a productive day! 🚀"
        
        return text
    
    def save_report(self, report: Dict) -> int:
        """
        Save report to database
        
        Args:
            report: Report data
        
        Returns:
            Report ID
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO daily_summaries (
                date, lunar_context, network_stats, system_health,
                journal_summary, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            report['date'],
            json.dumps(report['lunar_context']),
            json.dumps(report['network_stats']),
            json.dumps(report['system_health']),
            json.dumps(report['journal_summary']),
            datetime.now().isoformat()
        ))
        
        report_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return report_id


# =====================================================
#  CLI INTERFACE
# =====================================================
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='NetPet Daily Report Generator')
    parser.add_argument('--db', default='/opt/netpet/db/grimoire.db', help='Database path')
    parser.add_argument('--save', action='store_true', help='Save report to database')
    parser.add_argument('--json', action='store_true', help='Output as JSON')
    
    args = parser.parse_args()
    
    generator = DailyReportGenerator(args.db)
    report = generator.generate_morning_report()
    
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(generator.format_morning_report(report))
    
    if args.save:
        report_id = generator.save_report(report)
        print(f"\n✅ Report saved with ID: {report_id}")

