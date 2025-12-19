# NetPet Alchemical Security Framework
## Transforming Network Defense Through Ancient Wisdom

### Core Philosophy
NetPet applies authentic alchemical principles to cybersecurity, creating a multi-dimensional security platform where devices undergo spiritual transformation from unknown entities to trusted allies. This framework turns network monitoring into a mystical journey of discovery and protection.

## The 4×4×7 Alchemical Matrix

### Overview Structure
```
4 STAGES (States) × 4 ELEMENTS (Aspects) × 7 PROCESSES (Transformations)
= 112 unique security states per device
```

### The Four Stages of Being
Each device exists in one of four alchemical states:

| Stage | Symbol | Color | Security State | Description |
|-------|---------|--------|----------------|-------------|
| **NIGREDO** | 🌑 | Black | Unknown/Hostile | Prima materia - raw, unanalyzed device |
| **ALBEDO** | 🌕 | White | Identified/Classified | Purified - basic understanding achieved |
| **CITRINITAS** | 🌟 | Yellow | Profiled/Monitored | Illuminated - behavior patterns known |
| **RUBEDO** | 🔴 | Red | Secured/Trusted | Perfected - fully integrated and protected |

### The Four Elements of Reality
Each stage manifests across four elemental aspects:

| Element | Symbol | Domain | Security Focus | Aether Component |
|---------|---------|---------|----------------|------------------|
| **EARTH** | 🜃 | Physical | Hardware, MAC, signals | Crown Layer |
| **AIR** | 🜁 | Mental | Patterns, analysis, AI | Oracle Layer |
| **FIRE** | 🜂 | Energetic | Actions, exploits, defense | Foundation Layer |
| **WATER** | 🜄 | Emotional | Trust, relationships, flow | Core Layer |

### The Seven Processes of Transformation
Applied to move devices between stages:

1. **CALCINATION** 🔥 - Aggressive scanning, burning away unknowns
2. **DISSOLUTION** 💧 - Breaking down into components
3. **SEPARATION** 🌪️ - Isolating threats from legitimate functions
4. **CONJUNCTION** 🤝 - Integrating findings across elements
5. **FERMENTATION** 🦠 - Testing through controlled exposure
6. **DISTILLATION** 💎 - Refining understanding to essence
7. **COAGULATION** ⭐ - Crystallizing final security posture

## Practical Implementation

### Device State Matrix
```
┌─────────────────────────────────────────────────────────┐
│              EARTH      AIR        FIRE       WATER     │
├─────────────────────────────────────────────────────────┤
│ NIGREDO   │ Unknown  │ No data  │ Dormant  │ Untrusted │
│ ALBEDO    │ ID'd MAC │ Typed    │ Scanned  │ Evaluated │
│ CITRINITAS│ Profiled │ Patterns │ Monitored│ Owned     │
│ RUBEDO    │ Hardened │ Predicted│ Defended │ Bonded    │
└─────────────────────────────────────────────────────────┘
```

### Command Structure
```bash
# Elemental scanning
netpet scan -e earth 192.168.1.100   # Physical fingerprint
netpet scan -e air 192.168.1.100     # Behavioral analysis
netpet scan -e fire 192.168.1.100    # Vulnerability assessment
netpet scan -e water 192.168.1.100   # Trust evaluation

# Process invocation
netpet transmute --calcination 4A:2B:3C:4D:5E:6F
netpet transmute --full-opus 192.168.1.0/24  # All 7 stages
```

### Device Progression Example
```
NEW DEVICE DETECTED: Roku TV [4A:2B:3C:4D:5E:6F]
════════════════════════════════════════════════

Initial State (All NIGREDO):
🜃 Earth:  ░░░░░░░░ Unknown hardware
🜁 Air:    ░░░░░░░░ No behavioral data
🜂 Fire:   ░░░░░░░░ Unscanned
🜄 Water:  ░░░░░░░░ No trust established

After CALCINATION + DISSOLUTION:
🜃 Earth:  ███░░░░░ ALBEDO (Identified as Roku)
🜁 Air:    ██░░░░░░ ALBEDO (Streaming device profile)
🜂 Fire:   █░░░░░░░ NIGREDO (Scan pending)
🜄 Water:  ░░░░░░░░ NIGREDO (Owner unknown)

After Full Seven-Stage Process:
🜃 Earth:  ████████ RUBEDO (Hardware verified)
🜁 Air:    ████████ RUBEDO (Patterns learned)
🜂 Fire:   ████████ RUBEDO (Hardened/monitored)
🜄 Water:  ████████ RUBEDO (Andrew's device)
```

## Special Cases & Intentional States

### The Shadow Work - Deliberate Nigredo
Some devices should remain in darkness:

- **Honeypots**: Intentionally vulnerable (Nigredo/Fire)
- **Targets**: Under observation (Nigredo/Water)
- **Decoys**: False presence (Nigredo/Earth)

Mark with intention flags:
```
netpet mark --shadow-work 192.168.1.66 --reason honeypot
netpet mark --observer 10.0.0.99 --reason monitoring
```

### Trust Taxonomy Integration
```
RUBEDO/Water States:
├── BONDED     - Your own devices
├── ALLIED     - Trusted family/friend devices
├── PERMITTED  - Allowlisted but monitored
├── NEUTRAL    - Known but not trusted
└── HOSTILE    - Known enemy (special Rubedo)
```

## Gamification Elements

### Alchemical Achievements
- **Prima Materia** - First device discovered
- **Philosopher's Stone** - First device reaching full Rubedo
- **Magnus Opus** - Entire network at Albedo+
- **Shadow Master** - Successfully deploy honeypot
- **Elemental Master** - 25 devices transformed per element

### Resource Collection
- **Salt** 🜔 - Collected from Earth transformations
- **Mercury** ☿ - Collected from Air/Water transformations  
- **Sulfur** 🜍 - Collected from Fire transformations
- **Quintessence** ✧ - Rare drops from perfect transformations

### Laboratory Building
Use collected resources to build:
- **Athanor** (Alchemical Furnace) - Faster scanning
- **Alembic** (Distillation apparatus) - Better analysis
- **Philosopher's Egg** - Automated transformation
- **Hermetic Seal** - Perfect network isolation

## Implementation Architecture

### Core Components
```python
class AlchemicalDevice:
    def __init__(self, mac_address):
        self.states = {
            'earth': Stage.NIGREDO,
            'air': Stage.NIGREDO,
            'fire': Stage.NIGREDO,
            'water': Stage.NIGREDO
        }
        self.intentional = False
        self.shadow_work = None
        
    def apply_process(self, process: AlchemicalProcess):
        # Transformation logic per element
        pass
        
    def calculate_overall_stage(self):
        # Lowest common denominator approach
        return min(self.states.values())
```

### MQTT Message Format
```json
{
  "topic": "netpet/alchemy/device/4A:2B:3C",
  "transformation": {
    "process": "calcination",
    "element": "earth",
    "before": "nigredo",
    "after": "albedo",
    "essence_generated": {
      "salt": 5,
      "mercury": 0,
      "sulfur": 2
    }
  }
}
```

### Visualization States
```
# Terminal UI
╔══════════════ ALCHEMICAL LABORATORY ═══════════════╗
║ Network Opus Progress: ████████░░ 78% CITRINITAS   ║
╠═════════════════════════════════════════════════════╣
║ Active Transmutations:                              ║
║ ├─ Router     [CONJUNCTION]    ████████░░ 82%      ║
║ ├─ Smart TV   [FERMENTATION]   ███░░░░░░░ 31%      ║
║ └─ Unknown    [CALCINATION]    █░░░░░░░░░ 12%      ║
╠═════════════════════════════════════════════════════╣
║ Resources: Salt:42 Mercury:17 Sulfur:23 ✧:3        ║
╚═════════════════════════════════════════════════════╝
```

## Advanced Concepts

### Planetary Hours
Certain transformations work better at specific times:
- **Sun** ☉ - Hardware scanning (Sunday, Leo hours)
- **Moon** ☽ - Behavioral analysis (Monday, Cancer hours)
- **Mars** ♂ - Aggressive testing (Tuesday, Aries hours)
- **Mercury** ☿ - Communication analysis (Wednesday)

### Elemental Dignities
Some device types have natural affinities:
- IoT devices = Earth primary, Water secondary
- Computers = Air primary, Fire secondary
- Routers = Water primary (flow), Air secondary
- Security cameras = Fire primary (watching)

### The Great Work Achievement
When your entire network achieves RUBEDO across all elements:
- Unlock the **Philosopher's Stone** mode
- Automatic threat transmutation
- Essence generation multiplier
- Access to legendary transformations

## Signal Intelligence Tools - The Alchemist's Instruments

### Crown Layer Hardware (Earth Detection)
| Tool | Signal Type | Frequencies | Alchemical Role |
|------|-------------|-------------|-----------------|
| **YardStick One** | Sub-GHz RF | 300-928 MHz | Mars instrument - aggressive capture |
| **CC2531 + Killerbee** | Zigbee | 2.4 GHz (Ch 11-26) | Mercury instrument - device communication |
| **nRF24L01** | 2.4GHz proprietary | 2.4 GHz | Jupiter instrument - wide observation |
| **RTL-SDR** | Wideband RX | 24-1766 MHz | Saturn instrument - cosmic listening |
| **WiFi Adapters** | 802.11 | 2.4/5 GHz | Sun instrument - illuminating networks |
| **BLE Adapters** | Bluetooth LE | 2.4 GHz | Moon instrument - emotional/proximity |
| **GPS Module** | GNSS | L1/L5 | Earth instrument - grounding location |

### Killerbee Zigbee Operations (CC2531)
```bash
# Install killerbee
pip3 install killerbee

# Scan for Zigbee networks
zbstumbler -i 0           # Channel hopping scan

# Capture traffic on channel 15
zbdump -i 0 -c 15 -w capture.pcap

# Replay captured packet
zbreplay -i 0 -r capture.pcap

# Network discovery
zbfind                    # Find Zigbee coordinators

# Key extraction (for owned devices)
zbdsniff -i 0             # Sniff network keys
```

### Signal-to-Element Mapping
```
WiFi Probes     → EARTH (physical presence)
BLE Beacons     → WATER (emotional proximity, trackers)
Zigbee Traffic  → AIR (smart home intelligence)
Sub-GHz RF      → FIRE (active signals, key fobs, alarms)
GPS Location    → EARTH (grounding, geofencing)
```

## Future Expansions

### Collective Alchemy
- Share essence with other NetPet users
- Global threat intelligence as "Universal Mercury"
- Collaborative Great Works for community protection

### AI Oracle Integration
- Pattern recognition becomes "scrying"
- Predictive analysis as "divination"
- ML models as "homunculi" assistants

### Physical Talismans
- Generate QR codes as "sigils" for devices
- NFC tags as "amulets" for quick authentication
- LED status indicators following color stages

---

*"As above, so below. As in the network, so in the soul."*
*- The Digital Emerald Tablet*