#!/usr/bin/env python3
"""
NetPet Web Investigator
Specialized web application security testing
"""

import subprocess
import json
import re
from typing import Dict, List, Optional
from pathlib import Path


class WebInvestigator:
    """Web application security testing suite"""
    
    def __init__(self):
        self.wordlist_dir = Path("/opt/netpet/data/wordlists")
        self.results_dir = Path("/opt/netpet/investigations/web")
        self.results_dir.mkdir(parents=True, exist_ok=True)
    
    def investigate_web(self, target: str, options: Dict = None) -> Dict:
        """
        Comprehensive web investigation
        
        Args:
            target: URL or IP:port
            options: {
                'tech_fingerprint': bool,  # whatweb
                'dir_scan': bool,          # feroxbuster/gobuster
                'vuln_scan': bool,         # nikto
                'ssl_test': bool,          # testssl.sh
                'wordlist': str            # Custom wordlist path
            }
        
        Returns:
            Investigation results dict
        """
        if not options:
            options = {
                'tech_fingerprint': True,
                'dir_scan': False,
                'vuln_scan': False,
                'ssl_test': False
            }
        
        # Normalize target
        if not target.startswith('http'):
            target = f'http://{target}'
        
        results = {
            'target': target,
            'timestamp': None,
            'tech_stack': {},
            'directories': [],
            'vulnerabilities': [],
            'ssl_info': {}
        }
        
        # Tech fingerprinting (fast, always do this)
        if options.get('tech_fingerprint', True):
            results['tech_stack'] = self._whatweb_scan(target)
        
        # Directory scanning (can be slow)
        if options.get('dir_scan'):
            results['directories'] = self._directory_scan(target, options.get('wordlist'))
        
        # Vulnerability scanning (slow)
        if options.get('vuln_scan'):
            results['vulnerabilities'] = self._nikto_scan(target)
        
        # SSL/TLS testing
        if options.get('ssl_test') and target.startswith('https'):
            results['ssl_info'] = self._ssl_test(target)
        
        return results
    
    def _whatweb_scan(self, target: str) -> Dict:
        """Technology fingerprinting with whatweb"""
        try:
            cmd = ['whatweb', '--color=never', '--no-errors', '-a', '3', target]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            # Parse whatweb output
            tech_stack = {
                'server': None,
                'frameworks': [],
                'cms': None,
                'languages': [],
                'javascript': [],
                'raw': result.stdout
            }
            
            # Simple parsing (whatweb output is complex)
            output = result.stdout
            
            # Extract server
            if 'HTTPServer' in output:
                match = re.search(r'HTTPServer\[(.*?)\]', output)
                if match:
                    tech_stack['server'] = match.group(1)
            
            # Extract common frameworks
            frameworks = ['WordPress', 'Drupal', 'Joomla', 'Django', 'Laravel', 'React', 'Vue', 'Angular']
            for fw in frameworks:
                if fw in output:
                    if fw in ['WordPress', 'Drupal', 'Joomla']:
                        tech_stack['cms'] = fw
                    else:
                        tech_stack['frameworks'].append(fw)
            
            return tech_stack
            
        except subprocess.TimeoutExpired:
            return {'error': 'Scan timed out'}
        except Exception as e:
            return {'error': str(e)}
    
    def _directory_scan(self, target: str, wordlist: Optional[str] = None) -> List[Dict]:
        """Directory/content discovery with feroxbuster or gobuster"""
        # Check which tool is available
        import shutil
        
        if shutil.which('feroxbuster'):
            return self._feroxbuster_scan(target, wordlist)
        elif shutil.which('gobuster'):
            return self._gobuster_scan(target, wordlist)
        else:
            return [{'error': 'No directory scanner available (install feroxbuster or gobuster)'}]
    
    def _feroxbuster_scan(self, target: str, wordlist: Optional[str] = None) -> List[Dict]:
        """Fast directory brute force with feroxbuster"""
        if not wordlist:
            # Use common wordlist
            wordlist = '/usr/share/wordlists/dirb/common.txt'
        
        try:
            cmd = [
                'feroxbuster',
                '-u', target,
                '-w', wordlist,
                '-t', '50',  # 50 threads
                '--silent',
                '--json'
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            
            # Parse JSON output
            findings = []
            for line in result.stdout.split('\n'):
                if line.strip():
                    try:
                        data = json.loads(line)
                        if data.get('type') == 'response':
                            findings.append({
                                'url': data.get('url'),
                                'status': data.get('status'),
                                'size': data.get('content_length')
                            })
                    except:
                        pass
            
            return findings[:50]  # Top 50
            
        except subprocess.TimeoutExpired:
            return [{'error': 'Directory scan timed out after 5 minutes'}]
        except Exception as e:
            return [{'error': str(e)}]

    def _gobuster_scan(self, target: str, wordlist: Optional[str] = None) -> List[Dict]:
        """Directory brute force with gobuster"""
        if not wordlist:
            wordlist = '/usr/share/wordlists/dirb/common.txt'

        try:
            cmd = [
                'gobuster', 'dir',
                '-u', target,
                '-w', wordlist,
                '-t', '50',
                '-q'  # Quiet
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

            findings = []
            for line in result.stdout.split('\n'):
                if line.strip() and '(Status:' in line:
                    # Parse: /path (Status: 200) [Size: 1234]
                    parts = line.split()
                    if len(parts) >= 3:
                        findings.append({
                            'url': target.rstrip('/') + parts[0],
                            'status': parts[2].rstrip(')'),
                            'size': None
                        })

            return findings[:50]

        except subprocess.TimeoutExpired:
            return [{'error': 'Directory scan timed out'}]
        except Exception as e:
            return [{'error': str(e)}]

    def _nikto_scan(self, target: str) -> List[Dict]:
        """Web vulnerability scan with nikto"""
        try:
            cmd = ['nikto', '-h', target, '-Format', 'json', '-output', '-']
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

            # Nikto JSON output is complex, parse what we can
            vulns = []
            try:
                data = json.loads(result.stdout)
                if 'vulnerabilities' in data:
                    for v in data['vulnerabilities'][:20]:  # Top 20
                        vulns.append({
                            'id': v.get('id'),
                            'description': v.get('msg'),
                            'severity': 'MEDIUM'  # Nikto doesn't provide severity
                        })
            except:
                # Fallback: parse text output
                for line in result.stdout.split('\n'):
                    if '+' in line and 'OSVDB' in line:
                        vulns.append({
                            'description': line.strip(),
                            'severity': 'MEDIUM'
                        })

            return vulns[:20]

        except subprocess.TimeoutExpired:
            return [{'error': 'Nikto scan timed out after 10 minutes'}]
        except Exception as e:
            return [{'error': str(e)}]

    def _ssl_test(self, target: str) -> Dict:
        """SSL/TLS testing (placeholder - requires testssl.sh)"""
        # testssl.sh is a bash script, not always available
        # For now, return placeholder
        return {
            'available': False,
            'message': 'Install testssl.sh for SSL/TLS testing'
        }

