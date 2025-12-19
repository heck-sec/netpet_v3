#!/usr/bin/env python3
"""
NetPet OSINT Investigator
Open Source Intelligence gathering
"""

import os
import requests
import json
import sqlite3
from typing import Dict, List, Optional

DB_PATH = '/opt/netpet/db/grimoire.db'


def _get_config_value(key: str) -> Optional[str]:
    """Get a config value from system_config table"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT value FROM system_config WHERE key = ?", (key.upper(),))
        row = cur.fetchone()
        conn.close()
        return row[0] if row else None
    except:
        return None


class OSINTInvestigator:
    """OSINT and external intelligence gathering"""

    def __init__(self):
        # Try database config first, then environment variable
        self.shodan_api_key = _get_config_value('SHODAN_API_KEY') or os.getenv('SHODAN_API_KEY')
        self.shodan_available = self.shodan_api_key is not None
    
    def investigate_ip(self, ip: str) -> Dict:
        """
        Gather OSINT on an IP address
        
        Args:
            ip: Target IP address
        
        Returns:
            OSINT results dict
        """
        results = {
            'ip': ip,
            'shodan': {},
            'geolocation': {},
            'reputation': {}
        }
        
        # Shodan lookup
        if self.shodan_available:
            results['shodan'] = self._shodan_lookup(ip)
        else:
            results['shodan'] = {
                'available': False,
                'message': 'Use /config set SHODAN_API_KEY <key>'
            }
        
        # GeoIP lookup (using local database if available)
        results['geolocation'] = self._geoip_lookup(ip)
        
        return results
    
    def _shodan_lookup(self, ip: str) -> Dict:
        """
        Lookup IP on Shodan
        
        Returns:
            Shodan data including open ports, services, vulnerabilities
        """
        if not self.shodan_api_key:
            return {'error': 'No Shodan API key configured'}
        
        try:
            url = f'https://api.shodan.io/shodan/host/{ip}'
            params = {'key': self.shodan_api_key}
            
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 404:
                return {
                    'found': False,
                    'message': 'IP not found in Shodan database'
                }
            
            if response.status_code != 200:
                return {
                    'error': f'Shodan API error: {response.status_code}'
                }
            
            data = response.json()
            
            # Extract useful information
            result = {
                'found': True,
                'ip': data.get('ip_str'),
                'org': data.get('org'),
                'isp': data.get('isp'),
                'asn': data.get('asn'),
                'country': data.get('country_name'),
                'city': data.get('city'),
                'hostnames': data.get('hostnames', []),
                'domains': data.get('domains', []),
                'ports': data.get('ports', []),
                'vulns': data.get('vulns', []),
                'tags': data.get('tags', []),
                'services': []
            }
            
            # Parse services
            for service in data.get('data', [])[:10]:  # Top 10 services
                result['services'].append({
                    'port': service.get('port'),
                    'transport': service.get('transport'),
                    'product': service.get('product'),
                    'version': service.get('version'),
                    'banner': service.get('data', '')[:200]  # First 200 chars
                })
            
            return result
            
        except requests.Timeout:
            return {'error': 'Shodan API timeout'}
        except Exception as e:
            return {'error': f'Shodan lookup failed: {str(e)}'}
    
    def _geoip_lookup(self, ip: str) -> Dict:
        """
        GeoIP lookup using local MaxMind database
        """
        try:
            import geoip2.database
            
            # Try to use local GeoLite2 database
            db_path = '/opt/netpet/data/geoip/GeoLite2-City.mmdb'
            
            if not os.path.exists(db_path):
                return {
                    'available': False,
                    'message': 'GeoIP database not found'
                }
            
            with geoip2.database.Reader(db_path) as reader:
                response = reader.city(ip)
                
                return {
                    'country': response.country.name,
                    'country_code': response.country.iso_code,
                    'city': response.city.name,
                    'postal_code': response.postal.code,
                    'latitude': response.location.latitude,
                    'longitude': response.location.longitude,
                    'timezone': response.location.time_zone
                }
                
        except ImportError:
            return {
                'available': False,
                'message': 'Install geoip2: pip3 install geoip2'
            }
        except Exception as e:
            return {'error': str(e)}
    
    def check_reputation(self, ip: str) -> Dict:
        """
        Check IP reputation (placeholder for future integration)
        Could integrate with:
        - AbuseIPDB
        - VirusTotal
        - AlienVault OTX
        """
        return {
            'available': False,
            'message': 'IP reputation checking not yet implemented'
        }

