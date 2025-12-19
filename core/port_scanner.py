#!/usr/bin/env python3
"""
NetPet Port Scanner
Intelligent port scanning with tool fallback chain
"""

import subprocess
import shutil
import socket
import json
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import re


class PortScanner:
    """Port scanning with intelligent tool selection"""
    
    def __init__(self, db_path: str = "/opt/netpet/db/grimoire.db"):
        self.db_path = db_path
        self.available_tools = self._detect_tools()
    
    def _detect_tools(self) -> Dict[str, bool]:
        """Detect which scanning tools are available"""
        return {
            'rustscan': shutil.which('rustscan') is not None,
            'masscan': shutil.which('masscan') is not None,
            'nmap': shutil.which('nmap') is not None,
        }
    
    def scan_ports(
        self,
        target_ip: str,
        scan_type: str = 'quick',
        port_range: Optional[str] = None,
        udp: bool = False
    ) -> Dict:
        """
        Scan ports on target with intelligent tool selection
        
        Args:
            target_ip: IP address to scan
            scan_type: 'quick' (top 1000), 'full' (all 65535), 'stealth' (SYN)
            port_range: Custom port range (e.g., '80,443,8080' or '1-1000')
            udp: Scan UDP ports instead of TCP
        
        Returns:
            Dict with scan results
        """
        start_time = datetime.now()
        
        # Determine port range
        if port_range:
            ports = port_range
        elif scan_type == 'full':
            ports = '1-65535'
        else:  # quick
            ports = None  # Use tool defaults (top 1000)
        
        # Try tools in order of speed
        result = None
        tool_used = None
        
        if not udp:
            # TCP scanning
            if self.available_tools['rustscan'] and scan_type != 'stealth':
                result = self._scan_rustscan(target_ip, ports)
                tool_used = 'rustscan'
            
            if not result and self.available_tools['masscan'] and scan_type != 'stealth':
                result = self._scan_masscan(target_ip, ports)
                tool_used = 'masscan'
            
            if not result and self.available_tools['nmap']:
                result = self._scan_nmap(target_ip, ports, scan_type)
                tool_used = 'nmap'
            
            if not result:
                # Fallback to basic socket scan
                result = self._scan_socket(target_ip, ports)
                tool_used = 'socket'
        else:
            # UDP scanning (nmap only)
            if self.available_tools['nmap']:
                result = self._scan_nmap_udp(target_ip, ports)
                tool_used = 'nmap'
            else:
                return {
                    'success': False,
                    'error': 'UDP scanning requires nmap'
                }
        
        duration = (datetime.now() - start_time).total_seconds()
        
        return {
            'success': True,
            'target': target_ip,
            'scan_type': scan_type,
            'tool': tool_used,
            'duration': duration,
            'timestamp': datetime.now().isoformat(),
            'open_ports': result.get('open_ports', []),
            'closed_count': result.get('closed_count', 0),
            'filtered_count': result.get('filtered_count', 0),
            'total_scanned': result.get('total_scanned', 0)
        }
    
    def _scan_rustscan(self, target_ip: str, ports: Optional[str]) -> Optional[Dict]:
        """Scan with rustscan (fastest)"""
        try:
            cmd = ['rustscan', '-a', target_ip, '--', '-sV']
            if ports:
                cmd.extend(['-p', ports])
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300
            )
            
            if result.returncode != 0:
                return None
            
            # Parse rustscan output
            open_ports = []
            for line in result.stdout.split('\n'):
                # Look for "Open 192.168.1.1:22"
                match = re.search(r'Open.*:(\d+)', line)
                if match:
                    port = int(match.group(1))
                    open_ports.append({
                        'port': port,
                        'protocol': 'tcp',
                        'state': 'open',
                        'service': self._guess_service(port)
                    })
            
            return {
                'open_ports': open_ports,
                'closed_count': 0,  # rustscan doesn't report closed
                'filtered_count': 0,
                'total_scanned': len(open_ports)
            }
        
        except (subprocess.TimeoutExpired, Exception) as e:
            print(f"rustscan failed: {e}")
            return None
    
    def _scan_masscan(self, target_ip: str, ports: Optional[str]) -> Optional[Dict]:
        """Scan with masscan (fast)"""
        try:
            cmd = ['sudo', 'masscan', target_ip, '--rate', '1000']
            if ports:
                cmd.extend(['-p', ports])
            else:
                cmd.extend(['-p', '1-1000'])  # Default top 1000
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300
            )
            
            if result.returncode != 0:
                return None
            
            # Parse masscan output
            open_ports = []
            for line in result.stdout.split('\n'):
                # Look for "Discovered open port 22/tcp on 192.168.1.1"
                match = re.search(r'open port (\d+)/(tcp|udp)', line)
                if match:
                    port = int(match.group(1))
                    protocol = match.group(2)
                    open_ports.append({
                        'port': port,
                        'protocol': protocol,
                        'state': 'open',
                        'service': self._guess_service(port)
                    })
            
            return {
                'open_ports': open_ports,
                'closed_count': 0,
                'filtered_count': 0,
                'total_scanned': len(open_ports)
            }
        
        except (subprocess.TimeoutExpired, Exception) as e:
            print(f"masscan failed: {e}")
            return None

    def _scan_nmap(self, target_ip: str, ports: Optional[str], scan_type: str) -> Optional[Dict]:
        """Scan with nmap (reliable)"""
        try:
            cmd = ['nmap']

            # Scan type flags
            if scan_type == 'stealth':
                cmd.append('-sS')  # SYN scan
            else:
                cmd.append('-sT')  # TCP connect scan

            # Port range
            if ports:
                cmd.extend(['-p', ports])
            # else: nmap defaults to top 1000

            # Add target
            cmd.append(target_ip)

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode != 0:
                return None

            # Parse nmap output
            return self._parse_nmap_output(result.stdout)

        except (subprocess.TimeoutExpired, Exception) as e:
            print(f"nmap failed: {e}")
            return None

    def _scan_nmap_udp(self, target_ip: str, ports: Optional[str]) -> Optional[Dict]:
        """Scan UDP ports with nmap"""
        try:
            cmd = ['sudo', 'nmap', '-sU']

            if ports:
                cmd.extend(['-p', ports])
            else:
                cmd.extend(['-p', '53,67,68,69,123,161,162,500,514,520'])  # Common UDP

            cmd.append(target_ip)

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode != 0:
                return None

            return self._parse_nmap_output(result.stdout)

        except (subprocess.TimeoutExpired, Exception) as e:
            print(f"nmap UDP scan failed: {e}")
            return None

    def _scan_socket(self, target_ip: str, ports: Optional[str]) -> Dict:
        """Fallback basic socket scan (Python)"""
        # Parse port range
        if ports:
            if '-' in ports:
                start, end = ports.split('-')
                port_list = range(int(start), int(end) + 1)
            elif ',' in ports:
                port_list = [int(p) for p in ports.split(',')]
            else:
                port_list = [int(ports)]
        else:
            # Common ports
            port_list = [21, 22, 23, 25, 53, 80, 110, 143, 443, 445, 3306, 3389, 5432, 8080]

        open_ports = []
        for port in port_list:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            result = sock.connect_ex((target_ip, port))
            sock.close()

            if result == 0:
                open_ports.append({
                    'port': port,
                    'protocol': 'tcp',
                    'state': 'open',
                    'service': self._guess_service(port)
                })

        return {
            'open_ports': open_ports,
            'closed_count': len(port_list) - len(open_ports),
            'filtered_count': 0,
            'total_scanned': len(port_list)
        }

    def _parse_nmap_output(self, output: str) -> Dict:
        """Parse nmap output"""
        open_ports = []
        closed_count = 0
        filtered_count = 0

        for line in output.split('\n'):
            # Look for port lines: "22/tcp   open  ssh"
            match = re.match(r'(\d+)/(tcp|udp)\s+(open|closed|filtered)\s+(\S+)', line)
            if match:
                port = int(match.group(1))
                protocol = match.group(2)
                state = match.group(3)
                service = match.group(4)

                if state == 'open':
                    open_ports.append({
                        'port': port,
                        'protocol': protocol,
                        'state': state,
                        'service': service
                    })
                elif state == 'closed':
                    closed_count += 1
                elif state == 'filtered':
                    filtered_count += 1

        return {
            'open_ports': open_ports,
            'closed_count': closed_count,
            'filtered_count': filtered_count,
            'total_scanned': len(open_ports) + closed_count + filtered_count
        }

    def _guess_service(self, port: int) -> str:
        """Guess service name from port number"""
        common_ports = {
            21: 'ftp', 22: 'ssh', 23: 'telnet', 25: 'smtp',
            53: 'dns', 80: 'http', 110: 'pop3', 143: 'imap',
            443: 'https', 445: 'smb', 3306: 'mysql', 3389: 'rdp',
            5432: 'postgresql', 8080: 'http-proxy', 8443: 'https-alt'
        }
        return common_ports.get(port, 'unknown')

    def scan_services(self, target_ip: str, ports: Optional[List[int]] = None) -> Dict:
        """
        Detect service versions on open ports
        Requires nmap with -sV flag
        """
        if not self.available_tools['nmap']:
            return {
                'success': False,
                'error': 'Service detection requires nmap'
            }

        try:
            cmd = ['nmap', '-sV']

            if ports:
                port_str = ','.join(str(p) for p in ports)
                cmd.extend(['-p', port_str])

            cmd.append(target_ip)

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=600
            )

            if result.returncode != 0:
                return {'success': False, 'error': 'nmap service scan failed'}

            # Parse service versions
            services = []
            for line in result.stdout.split('\n'):
                # Look for: "22/tcp   open  ssh     OpenSSH 8.9p1"
                match = re.match(
                    r'(\d+)/(tcp|udp)\s+open\s+(\S+)\s+(.*)',
                    line
                )
                if match:
                    services.append({
                        'port': int(match.group(1)),
                        'protocol': match.group(2),
                        'service': match.group(3),
                        'version': match.group(4).strip()
                    })

            return {
                'success': True,
                'target': target_ip,
                'services': services,
                'timestamp': datetime.now().isoformat()
            }

        except (subprocess.TimeoutExpired, Exception) as e:
            return {'success': False, 'error': str(e)}

    def scan_os(self, target_ip: str) -> Dict:
        """
        OS fingerprinting
        Requires nmap with -O flag (needs root)
        """
        if not self.available_tools['nmap']:
            return {
                'success': False,
                'error': 'OS detection requires nmap'
            }

        try:
            cmd = ['sudo', 'nmap', '-O', target_ip]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300
            )

            if result.returncode != 0:
                return {'success': False, 'error': 'nmap OS scan failed'}

            # Parse OS detection
            os_matches = []
            in_os_section = False

            for line in result.stdout.split('\n'):
                if 'OS details:' in line:
                    os_matches.append(line.split('OS details:')[1].strip())
                elif 'Running:' in line:
                    os_matches.append(line.split('Running:')[1].strip())
                elif 'OS CPE:' in line:
                    in_os_section = True
                elif in_os_section and line.strip().startswith('|'):
                    os_matches.append(line.strip('| ').strip())

            return {
                'success': True,
                'target': target_ip,
                'os_matches': os_matches,
                'timestamp': datetime.now().isoformat()
            }

        except (subprocess.TimeoutExpired, Exception) as e:
            return {'success': False, 'error': str(e)}

    def scan_vulnerabilities(
        self,
        target_ip: str,
        severity: str = 'critical,high,medium'
    ) -> Dict:
        """
        Scan for vulnerabilities using nuclei

        Args:
            target_ip: IP address to scan
            severity: Comma-separated severity levels

        Returns:
            Dict with vulnerability results
        """
        start_time = datetime.now()

        try:
            # Check if nuclei is available
            if not shutil.which('nuclei'):
                return {
                    'success': False,
                    'error': 'nuclei not installed',
                    'vulnerabilities': [],
                    'duration': '0s'
                }

            # Run nuclei scan
            cmd = [
                'nuclei',
                '-u', f'http://{target_ip}',
                '-severity', severity,
                '-json',
                '-silent'
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )

            vulnerabilities = []
            if result.stdout:
                for line in result.stdout.strip().split('\n'):
                    if line:
                        try:
                            vuln = json.loads(line)
                            vulnerabilities.append({
                                'name': vuln.get('info', {}).get('name', 'Unknown'),
                                'severity': vuln.get('info', {}).get('severity', 'unknown'),
                                'cve': vuln.get('info', {}).get('classification', {}).get('cve-id'),
                                'description': vuln.get('info', {}).get('description', ''),
                                'matched_at': vuln.get('matched-at', '')
                            })
                        except json.JSONDecodeError:
                            continue

            duration = (datetime.now() - start_time).total_seconds()

            return {
                'success': True,
                'target': target_ip,
                'vulnerabilities': vulnerabilities,
                'duration': f"{duration:.1f}s",
                'timestamp': datetime.now().isoformat()
            }

        except (subprocess.TimeoutExpired, Exception) as e:
            duration = (datetime.now() - start_time).total_seconds()
            return {
                'success': False,
                'error': str(e),
                'vulnerabilities': [],
                'duration': f"{duration:.1f}s"
            }

    def scan_range(
        self,
        cidr: str,
        scan_type: str = 'quick'
    ) -> Dict:
        """
        Scan an IP range for active hosts

        Args:
            cidr: CIDR notation (e.g., 192.168.1.0/24)
            scan_type: 'quick' or 'comprehensive'

        Returns:
            Dict with discovered hosts
        """
        start_time = datetime.now()

        try:
            # Use nmap for host discovery
            if scan_type == 'comprehensive':
                cmd = ['nmap', '-sn', '-PE', '-PS22,80,443', '-PA80,443', cidr]
            else:
                cmd = ['nmap', '-sn', cidr]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120
            )

            hosts = []
            current_host = None

            for line in result.stdout.split('\n'):
                # Match "Nmap scan report for <hostname> (<ip>)" or "Nmap scan report for <ip>"
                if 'Nmap scan report for' in line:
                    parts = line.split('Nmap scan report for')[1].strip()
                    if '(' in parts:
                        hostname = parts.split('(')[0].strip()
                        ip = parts.split('(')[1].strip(')')
                    else:
                        hostname = None
                        ip = parts

                    current_host = {'ip': ip, 'hostname': hostname}
                    hosts.append(current_host)

                # Check if host is up
                elif current_host and 'Host is up' in line:
                    current_host['status'] = 'up'

            duration = (datetime.now() - start_time).total_seconds()

            return {
                'success': True,
                'cidr': cidr,
                'hosts': hosts,
                'duration': f"{duration:.1f}s",
                'timestamp': datetime.now().isoformat()
            }

        except (subprocess.TimeoutExpired, Exception) as e:
            duration = (datetime.now() - start_time).total_seconds()
            return {
                'success': False,
                'error': str(e),
                'hosts': [],
                'duration': f"{duration:.1f}s"
            }

