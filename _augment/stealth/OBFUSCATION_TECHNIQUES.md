Why Docker Containers Are Visible


bash
# Default Docker networks are obvious:
172.17.0.0/16  # docker0 bridge
172.18.0.0/16  # docker_gwbridge
172.19.0.0/16  # custom bridges

# Plus they show up with:
- Predictable MAC addresses (02:42:xx:xx:xx:xx)
- Docker daemon ports (2375, 2376)
- Container hostnames like "e4d5f6g7h8i9"
Stealth Alternatives & Techniques
1. Use Host Networking (Less Isolated but Stealthier)


bash
# Container appears as the host
docker run --network host netpet-scanner

# Or in docker-compose.yml:
services:
  scanner:
    network_mode: "host"
2. Custom Bridge Networks with Deceptive IPs


bash
# Create network that looks like home IoT devices
docker network create --driver bridge \
  --subnet=192.168.1.0/24 \
  --ip-range=192.168.1.128/25 \
  --gateway=192.168.1.1 \
  home_devices

# Assign specific IPs that blend in
docker run --network home_devices --ip 192.168.1.150 netpet
3. MAC Address Spoofing


bash
# Set custom MAC that matches real device vendors
docker run --mac-address="00:11:32:4F:21:8C" netpet  # Synology NAS MAC
docker run --mac-address="B8:27:EB:XX:XX:XX" netpet  # Raspberry Pi MAC
4. Better Alternative: SystemD Services + Virtual Environments


bash
# Python venv instead of containers
python3 -m venv /opt/netpet/env
source /opt/netpet/env/bin/activate

# SystemD service
cat > /etc/systemd/system/netpet-scanner.service << EOF
[Unit]
Description=NetPet Scanner
After=network.target

[Service]
Type=simple
User=netpet
WorkingDirectory=/opt/netpet
ExecStart=/opt/netpet/env/bin/python scanner.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
5. Network Namespace Isolation (Docker-like without Docker)


python
#!/usr/bin/env python3
import os
import subprocess

def create_stealth_namespace():
    # Create network namespace
    subprocess.run(['ip', 'netns', 'add', 'netpet'])
    
    # Create veth pair
    subprocess.run(['ip', 'link', 'add', 'veth0', 'type', 'veth', 'peer', 'name', 'veth1'])
    
    # Move one end to namespace
    subprocess.run(['ip', 'link', 'set', 'veth1', 'netns', 'netpet'])
    
    # Configure IPs that look like IoT devices
    subprocess.run(['ip', 'addr', 'add', '192.168.1.247/24', 'dev', 'veth0'])
    subprocess.run(['ip', 'netns', 'exec', 'netpet', 'ip', 'addr', 'add', '192.168.1.248/24', 'dev', 'veth1'])
6. Camouflage Techniques


python
class DeviceCamouflage:
    """Make NetPet look like common IoT devices"""
    
    DEVICE_PROFILES = {
        'roku': {
            'mac_prefix': 'DC:3A:5E',
            'hostname': 'Roku-',
            'ports': [8060, 9080],
            'mdns': '_roku._tcp'
        },
        'nest': {
            'mac_prefix': '18:B4:30',
            'hostname': 'Nest-',
            'ports': [11095],
            'mdns': '_nest._tcp'
        },
        'ring': {
            'mac_prefix': '0C:74:C2',
            'hostname': 'Ring-',
            'ports': [8201],
            'mdns': '_ring._tcp'
        }
    }
    
    def mimic_device(self, device_type):
        profile = self.DEVICE_PROFILES[device_type]
        
        # Change hostname
        os.system(f"hostnamectl set-hostname {profile['hostname']}{random.randint(1000,9999)}")
        
        # Set MAC address
        mac = self.generate_mac(profile['mac_prefix'])
        os.system(f"ip link set dev eth0 address {mac}")
        
        # Open decoy ports
        for port in profile['ports']:
            self.create_decoy_service(port)
7. Traffic Obfuscation


python
# Use common ports for NetPet communication
STEALTH_PORTS = {
    'dns': 53,      # Looks like DNS
    'ntp': 123,     # Looks like time sync
    'https': 443,   # Encrypted web traffic
    'mdns': 5353,   # Multicast DNS
}

# Tunnel MQTT through websockets
class StealthMQTT:
    def __init__(self):
        self.client = mqtt.Client(transport="websockets")
        self.client.ws_set_options(path="/", headers={
            "User-Agent": "Mozilla/5.0 (Smart TV; Linux) AppleWebKit/537.36"
        })
8. Advanced OpSec for NetPet


bash
# 1. Randomize scan timing
SCAN_INTERVAL=$((RANDOM % 3600 + 1800))  # 30-90 minutes

# 2. Spoof device characteristics
arp -s 192.168.1.1 00:11:22:33:44:55  # Fake ARP entries

# 3. Use Tor for external connections
torify python3 netpet-updater.py

# 4. Implement "living off the land"
# Use existing system tools instead of custom binaries
alias netpet-scan='python3 -c "import socket; exec(open(\"/dev/shm/.scan\").read())"'
9. Detection Avoidance Checklist


python
class OpSecValidator:
    def check_stealth(self):
        checks = {
            'docker_signatures': self.check_docker_sigs(),
            'default_hostnames': self.check_hostname(),
            'obvious_ports': self.check_ports(),
            'mac_addresses': self.check_mac_vendor(),
            'network_ranges': self.check_ip_range(),
            'process_names': self.check_process_names()
        }
        return all(checks.values())
    
    def check_docker_sigs(self):
        # Ensure no 172.17.x.x addresses
        output = subprocess.check_output(['ip', 'addr']).decode()
        return '172.17.' not in output
Best Practices for NetPet Stealth
1. Blend In: Make NetPet look like common IoT devices
2. Vary Behavior: Randomize scan times and patterns
3. Use Existing Protocols: Piggyback on DNS, HTTPS, NTP
4. Minimize Footprint: No unnecessary services or ports
5. Dynamic Identity: Change characteristics periodically
