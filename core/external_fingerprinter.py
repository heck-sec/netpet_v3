#!/usr/bin/env python3
"""
NetPet External Fingerprinting Module
Integrates external tools for device classification and OS detection
Phase II: Nmap, p0f, Nuclei, Fingerbank, Shodan
"""

import subprocess
import json
import re
import shutil
import os
import time
from typing import Dict, List, Optional, Tuple
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# Tool cache configuration
TOOL_CACHE_FILE = '/opt/netpet/data/.tool_cache.json'
TOOL_CACHE_TTL = 3600  # 1 hour


class ExternalFingerprinter:
    """Integrates external fingerprinting tools for enhanced device classification"""

    def __init__(self):
        self.available_tools = self._check_available_tools()
        logger.info(f"External tools available: {', '.join(self.available_tools)}")

    def _load_tool_cache(self) -> Optional[List[str]]:
        """Load cached tool availability"""
        try:
            if not os.path.exists(TOOL_CACHE_FILE):
                return None

            with open(TOOL_CACHE_FILE, 'r') as f:
                cache = json.load(f)

            # Check if cache is still valid
            if time.time() - cache.get('timestamp', 0) < TOOL_CACHE_TTL:
                return cache.get('tools', [])

            return None
        except Exception as e:
            logger.warning(f"Failed to load tool cache: {e}")
            return None

    def _save_tool_cache(self, tools: List[str]):
        """Save tool availability to cache"""
        try:
            os.makedirs(os.path.dirname(TOOL_CACHE_FILE), exist_ok=True)
            cache = {
                'timestamp': time.time(),
                'tools': tools
            }
            with open(TOOL_CACHE_FILE, 'w') as f:
                json.dump(cache, f)
        except Exception as e:
            logger.warning(f"Failed to save tool cache: {e}")

    def _check_available_tools(self) -> List[str]:
        """Check which external tools are installed (with caching)"""
        # Try to load from cache first
        cached_tools = self._load_tool_cache()
        if cached_tools is not None:
            logger.debug("Loaded tools from cache")
            return cached_tools

        # Cache miss - detect tools
        logger.debug("Detecting available tools...")
        tools = ['nmap', 'masscan', 'rustscan', 'nuclei', 'p0f', 'feroxbuster',
                 'whatweb', 'nikto', 'gobuster', 'hydra', 'hashcat']
        available = [tool for tool in tools if shutil.which(tool)]

        # Save to cache
        self._save_tool_cache(available)

        return available
    
    def fingerprint_device(self, ip: str, mac: str = None, advanced: bool = False) -> Dict:
        """
        Comprehensive device fingerprinting using all available tools
        Returns classification data with confidence scores
        """
        results = {
            'ip': ip,
            'mac': mac,
            'fingerprints': {},
            'classification': None,
            'confidence': 0.0,
            'os_detection': None,
            'services': [],
            'vulnerabilities': []
        }
        
        # Priority 1: Nmap OS/Service Detection
        if 'nmap' in self.available_tools:
            nmap_data = self._nmap_fingerprint(ip, advanced)
            if nmap_data:
                results['fingerprints']['nmap'] = nmap_data
                results['os_detection'] = nmap_data.get('os')
                results['services'] = nmap_data.get('services', [])
                
                # Extract classification from nmap
                classification = self._classify_from_nmap(nmap_data)
                if classification:
                    results['classification'] = classification['type']
                    results['confidence'] = classification['confidence']
        
        # Priority 2: p0f Passive Fingerprinting (if available)
        if 'p0f' in self.available_tools and not advanced:
            p0f_data = self._p0f_fingerprint(ip)
            if p0f_data:
                results['fingerprints']['p0f'] = p0f_data
                # p0f can provide OS without active scanning
                if not results['os_detection']:
                    results['os_detection'] = p0f_data.get('os')
        
        # Priority 3: Nuclei Vulnerability Scanning (advanced mode only)
        if 'nuclei' in self.available_tools and advanced:
            vulns = self._nuclei_scan(ip)
            if vulns:
                results['vulnerabilities'] = vulns
                results['fingerprints']['nuclei'] = {'vuln_count': len(vulns)}
        
        return results
    
    def _nmap_fingerprint(self, ip: str, advanced: bool = False) -> Optional[Dict]:
        """
        Run nmap OS and service detection
        Basic: -sV (service detection)
        Advanced: -O -sV -sC (OS + service + scripts)
        """
        try:
            if advanced:
                # Advanced: OS detection + service version + default scripts
                # -Pn: Skip ping, assume host is up (for routers that block ICMP)
                # -T5: Insane timing (fastest, may miss some services)
                cmd = ['nmap', '-Pn', '-O', '-sV', '-sC', '--osscan-guess', '-T5', '--version-intensity', '5', ip]
            else:
                # Basic: Just service version detection
                # -Pn: Skip ping, assume host is up
                # -T5: Insane timing for speed
                # --version-intensity 5: Medium intensity (balance speed vs accuracy)
                cmd = ['nmap', '-Pn', '-sV', '-T5', '--version-intensity', '5', ip]

            logger.info(f"[ExternalFP] Starting nmap scan for {ip}")
            logger.debug(f"[ExternalFP] Command: {' '.join(cmd)}")

            # CRITICAL FIX: Use DEVNULL for stdin to prevent terminal breaking
            # Timeout: 180s (3 min) for slow devices like Meshtastic
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=180,
                stdin=subprocess.DEVNULL
            )

            logger.info(f"[ExternalFP] Nmap completed for {ip} (returncode: {result.returncode})")

            if result.returncode != 0:
                logger.warning(f"[ExternalFP] Nmap failed for {ip}: {result.stderr[:200]}")
                return None

            # Log raw output for debugging
            logger.debug(f"[ExternalFP] Nmap output length: {len(result.stdout)} chars")

            parsed = self._parse_nmap_output(result.stdout)
            logger.info(f"[ExternalFP] Parsed {len(parsed.get('services', []))} services from nmap output")

            return parsed

        except subprocess.TimeoutExpired:
            logger.error(f"[ExternalFP] Nmap timeout for {ip} after 180s")
            return None
        except Exception as e:
            logger.error(f"[ExternalFP] Nmap error for {ip}: {e}")
            import traceback
            logger.debug(f"[ExternalFP] Traceback: {traceback.format_exc()}")
            return None
    
    def _parse_nmap_output(self, output: str) -> Dict:
        """Parse nmap output into structured data"""
        data = {
            'os': None,
            'os_accuracy': 0,
            'services': [],
            'open_ports': [],
            'device_type': None
        }

        lines = output.split('\n')
        logger.debug(f"[ExternalFP] Parsing {len(lines)} lines of nmap output")

        for i, line in enumerate(lines):
            # Parse OS detection
            if 'OS details:' in line or 'Running:' in line:
                os_match = re.search(r'(?:OS details:|Running:)\s*(.+)', line)
                if os_match:
                    data['os'] = os_match.group(1).strip()
                    logger.debug(f"[ExternalFP] Found OS: {data['os']}")

            # Parse OS accuracy
            if 'Aggressive OS guesses:' in line and i + 1 < len(lines):
                accuracy_match = re.search(r'\((\d+)%\)', lines[i + 1])
                if accuracy_match:
                    data['os_accuracy'] = int(accuracy_match.group(1))

            # Parse open ports and services
            # Format: "80/tcp  open  http" or "443/tcp open  ssl/https"
            if '/tcp' in line or '/udp' in line:
                logger.debug(f"[ExternalFP] Checking line: {line.strip()}")
                # More flexible regex to handle variable whitespace
                port_match = re.match(r'(\d+)/(tcp|udp)\s+(\w+)\s+(.*)', line)
                if port_match:
                    port, proto, state, service_info = port_match.groups()
                    logger.debug(f"[ExternalFP] Matched: port={port}, proto={proto}, state={state}, service_info='{service_info}'")
                    if state == 'open':
                        data['open_ports'].append(f"{port}/{proto}")

                        # Parse service name and version
                        service_parts = service_info.strip().split(None, 1)  # Split on first whitespace
                        service_name = service_parts[0] if service_parts else 'unknown'
                        service_version = service_parts[1] if len(service_parts) > 1 else None

                        logger.info(f"[ExternalFP] Found service: {port}/{proto} = {service_name} {service_version or ''}")

                        data['services'].append({
                            'port': int(port),
                            'protocol': proto,
                            'service': service_name,
                            'version': service_version
                        })
                else:
                    logger.debug(f"[ExternalFP] No match for line: {line.strip()}")

            # Parse device type
            if 'Device type:' in line:
                device_match = re.search(r'Device type:\s*(.+)', line)
                if device_match:
                    data['device_type'] = device_match.group(1).strip()

        logger.info(f"[ExternalFP] Parse complete: {len(data['services'])} services, {len(data['open_ports'])} open ports")
        return data

    def _classify_from_nmap(self, nmap_data: Dict) -> Optional[Dict]:
        """
        Extract device classification from nmap fingerprint data
        Returns device type and confidence score
        """
        os = (nmap_data.get('os') or '').lower()
        device_type = (nmap_data.get('device_type') or '').lower()
        services = nmap_data.get('services', [])

        # High confidence classifications
        if 'linux' in os and any('router' in s.get('service', '').lower() for s in services):
            return {'type': 'network', 'subtype': 'router', 'confidence': 0.9}

        if 'windows' in os:
            if 'server' in os:
                return {'type': 'server', 'os': 'windows', 'confidence': 0.95}
            return {'type': 'computer', 'os': 'windows', 'confidence': 0.9}

        if 'linux' in os:
            # Check if it's IoT or server
            if device_type and 'embedded' in device_type:
                return {'type': 'iot', 'os': 'linux', 'confidence': 0.85}
            return {'type': 'computer', 'os': 'linux', 'confidence': 0.85}

        if 'ios' in os or 'iphone' in os or 'ipad' in os:
            return {'type': 'mobile', 'os': 'ios', 'confidence': 0.95}

        if 'android' in os:
            return {'type': 'mobile', 'os': 'android', 'confidence': 0.95}

        if 'macos' in os or 'mac os' in os:
            return {'type': 'computer', 'os': 'macos', 'confidence': 0.9}

        # Device type based classification
        if device_type:
            if 'router' in device_type or 'switch' in device_type:
                return {'type': 'network', 'confidence': 0.8}
            if 'phone' in device_type:
                return {'type': 'mobile', 'confidence': 0.8}
            if 'printer' in device_type:
                return {'type': 'printer', 'confidence': 0.9}

        return None

    def _p0f_fingerprint(self, ip: str) -> Optional[Dict]:
        """
        Run p0f passive OS fingerprinting
        Captures packets and analyzes with p0f
        """
        try:
            import tempfile

            # Create temporary pcap file
            with tempfile.NamedTemporaryFile(suffix='.pcap', delete=False) as tmp:
                pcap_file = tmp.name

            logger.info(f"[p0f] Capturing packets from {ip} for 10s...")

            # Capture packets from target IP for 10 seconds
            capture_cmd = [
                'timeout', '10',
                'tcpdump', '-i', 'any', '-w', pcap_file,
                f'host {ip}', '-c', '50'  # Capture up to 50 packets
            ]

            subprocess.run(capture_cmd, capture_output=True, timeout=15)

            # Analyze with p0f
            p0f_cmd = ['p0f', '-r', pcap_file, '-o', '/dev/stdout']
            result = subprocess.run(p0f_cmd, capture_output=True, text=True, timeout=10)

            # Clean up
            Path(pcap_file).unlink(missing_ok=True)

            if result.returncode != 0:
                logger.warning(f"p0f analysis failed for {ip}")
                return None

            # Parse p0f output
            os_info = None
            for line in result.stdout.split('\n'):
                if 'os =' in line.lower():
                    os_info = line.split('=')[1].strip()
                    break

            if os_info:
                logger.info(f"[p0f] Detected OS: {os_info}")
                return {'os': os_info, 'method': 'passive'}

            return None

        except Exception as e:
            logger.error(f"p0f fingerprinting error for {ip}: {e}")
            return None

    def _nuclei_scan(self, ip: str) -> List[Dict]:
        """
        Run nuclei vulnerability scan
        Returns list of detected vulnerabilities
        """
        try:
            cmd = [
                'nuclei',
                '-target', f'http://{ip}',
                '-json',
                '-silent',
                '-timeout', '30'
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

            if result.returncode != 0:
                logger.warning(f"Nuclei scan failed for {ip}")
                return []

            # Parse JSON output
            vulnerabilities = []
            for line in result.stdout.strip().split('\n'):
                if line:
                    try:
                        vuln = json.loads(line)
                        vulnerabilities.append({
                            'template': vuln.get('template-id'),
                            'name': vuln.get('info', {}).get('name'),
                            'severity': vuln.get('info', {}).get('severity'),
                            'matched_at': vuln.get('matched-at')
                        })
                    except json.JSONDecodeError:
                        continue

            return vulnerabilities

        except subprocess.TimeoutExpired:
            logger.error(f"Nuclei timeout for {ip}")
            return []
        except Exception as e:
            logger.error(f"Nuclei error for {ip}: {e}")
            return []

    def _ettercap_fingerprint(self, ip: str, mac: str = None) -> Optional[Dict]:
        """
        Use ettercap for passive fingerprinting and packet analysis
        Returns device info extracted from network traffic
        """
        try:
            import tempfile

            logger.info(f"[ettercap] Analyzing traffic from {ip}...")

            # Create temporary file for ettercap output
            with tempfile.NamedTemporaryFile(mode='w', suffix='.log', delete=False) as tmp:
                log_file = tmp.name

            # Run ettercap in text-only mode for passive analysis
            # -T = text mode, -q = quiet, -i = interface, -L = log file
            cmd = [
                'timeout', '15',
                'ettercap', '-T', '-q',
                '-i', 'any',
                '-L', log_file.replace('.log', ''),  # ettercap adds .log automatically
                f'//{ip}//'
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)

            # Parse ettercap log
            info = {}
            log_path = Path(log_file)

            if log_path.exists():
                with open(log_file, 'r') as f:
                    content = f.read()

                    # Extract useful info from ettercap output
                    if 'HTTP' in content:
                        info['http_detected'] = True
                    if 'SSL' in content or 'TLS' in content:
                        info['ssl_detected'] = True

                    # Look for user-agent strings
                    for line in content.split('\n'):
                        if 'User-Agent:' in line:
                            info['user_agent'] = line.split('User-Agent:')[1].strip()
                            break

                # Clean up
                log_path.unlink(missing_ok=True)

            if info:
                logger.info(f"[ettercap] Extracted info: {info}")
                return info

            return None

        except Exception as e:
            logger.error(f"ettercap fingerprinting error for {ip}: {e}")
            return None

    def get_tool_status(self) -> Dict[str, bool]:
        """Return status of all external tools"""
        all_tools = ['nmap', 'masscan', 'rustscan', 'nuclei', 'p0f', 'ettercap',
                     'tcpdump', 'tshark', 'feroxbuster', 'whatweb', 'nikto',
                     'gobuster', 'hydra', 'hashcat', 'aircrack-ng', 'bettercap']

        return {tool: tool in self.available_tools for tool in all_tools}

