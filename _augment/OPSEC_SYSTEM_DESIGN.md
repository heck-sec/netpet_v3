# NetPet OPSEC System Design
> Privacy infrastructure for device hiding, traffic routing, and anonymity levels

## Core Principle: Know Thyself, Hide From Others

We must ALWAYS be able to:
1. Identify our own devices (even with randomized MACs)
2. Restore original configurations
3. Track what mode each device is in

---

## 1. MAC Randomization Architecture

### The Problem
- MAC randomization breaks our own device tracking
- Need to correlate "random MAC X" = "my iPhone"
- Must store original MACs for restoration

### Solution: Device Identity Layer

```
┌─────────────────────────────────────────────────┐
│  device_identity (new table)                    │
├─────────────────────────────────────────────────┤
│  device_id        → links to devices table      │
│  original_mac     → factory MAC (never changes) │
│  current_mac      → active MAC (may be random)  │
│  mac_rotation     → off/session/hourly/daily    │
│  last_rotated     → timestamp                   │
│  identity_secret  → unique ID for correlation   │
│  is_ours          → true = NetPet fleet device  │
└─────────────────────────────────────────────────┘
```

### Identity Secret
Each of OUR devices gets a unique "identity secret" - a pattern we inject that lets us recognize our randomized MACs:

**Option A: MAC Prefix Reserve**
- All our random MACs start with `02:NP:xx` (locally administered)
- Scanner knows: "02:NP = one of ours"

**Option B: Hostname Beacon**
- Devices broadcast encrypted hostname hint
- Only we can decode it

**Option C: Timing Pattern**
- Devices ping home base at specific intervals
- Pattern = device signature

### Commands

```
/spoof                    # Show current MAC status of all devices
/spoof <device> on        # Enable randomization for device
/spoof <device> off       # Restore original MAC
/spoof <device> rotate    # Force immediate rotation
/spoof all on             # Enable for entire fleet (careful!)
/spoof status             # Show original vs current MACs
```

### Safety Rules
1. **NEVER randomize gateway/router MACs** - breaks network
2. **Store original MAC before ANY change**
3. **Log all MAC changes** with timestamps
4. **Auto-restore on reboot** option (default: keep random)

---

## 2. Traffic Routing Levels

### The Layers (from least to most private)

| Level | Name | What It Does | Speed | Use Case |
|-------|------|--------------|-------|----------|
| 0 | NAKED | Direct internet | ⚡⚡⚡ | Normal browsing |
| 1 | FILTERED | Pi-hole DNS only | ⚡⚡⚡ | Ad blocking, basic privacy |
| 2 | TUNNELED | VPN (WireGuard) | ⚡⚡ | Hide from ISP |
| 3 | PROXIED | SOCKS proxy | ⚡⚡ | Per-app routing |
| 4 | ONION | Tor network | ⚡ | Anonymous browsing |
| 5 | LAYERED | VPN → Tor | 🐢 | Maximum paranoia |

### Implementation Plan

#### Level 1: FILTERED (Already Done ✅)
- Pi-hole + Unbound on Pi Zero
- Devices use 192.168.1.83 as DNS

#### Level 2: TUNNELED (WireGuard on Potato)
```bash
# /etc/wireguard/wg0.conf on Potato
[Interface]
Address = 10.66.66.1/24
ListenPort = 51820
PrivateKey = <generated>
PostUp = iptables -A FORWARD -i wg0 -j ACCEPT; iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE
PostDown = iptables -D FORWARD -i wg0 -j ACCEPT; iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE

# Peer configs generated per device
```

#### Level 4: ONION (Tor on Potato)
```bash
# /etc/tor/torrc
TransPort 9040
DNSPort 5353
AutomapHostsOnResolve 1

# Traffic redirect rules
iptables -t nat -A PREROUTING -i wg0 -p tcp -j REDIRECT --to-ports 9040
iptables -t nat -A PREROUTING -i wg0 -p udp --dport 53 -j REDIRECT --to-ports 5353
```

### Commands

```
/tunnel                   # Show current routing mode
/tunnel level <0-5>       # Set routing level
/tunnel status            # Show what's active
/tunnel test              # Check IP/DNS leaks
```

---

## 3. OPSEC Stances Integration

Link to existing stance system:

| Stance | MAC Mode | Traffic Level | Scan Behavior |
|--------|----------|---------------|---------------|
| SLEEP | Original | FILTERED (1) | No scans |
| PASSIVE | Original | FILTERED (1) | Listen only |
| AWARE | Original | FILTERED (1) | Normal scans |
| HUNTING | Random | TUNNELED (2) | Aggressive |
| PARANOID | Random | ONION (4) | Stealth only |

---

## 4. Database Changes Required

```sql
-- Track MAC history
CREATE TABLE device_identity (
    id INTEGER PRIMARY KEY,
    device_id INTEGER REFERENCES devices(id),
    original_mac TEXT NOT NULL,
    current_mac TEXT,
    mac_mode TEXT DEFAULT 'original',  -- original/random/custom
    rotation_interval TEXT,             -- off/session/hourly/daily
    last_rotated TIMESTAMP,
    identity_marker TEXT,               -- how we recognize this device
    is_fleet_device BOOLEAN DEFAULT 0,  -- 1 = part of NetPet fleet
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Track routing configurations
CREATE TABLE tunnel_config (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,                 -- wireguard/openvpn/tor/socks
    config_path TEXT,
    is_active BOOLEAN DEFAULT 0,
    exit_ip TEXT,                       -- what IP we appear as
    exit_country TEXT,
    last_tested TIMESTAMP
);
```

---

## 5. Implementation Order

### Phase 1: Foundation (Safe)
1. [ ] Create device_identity table
2. [ ] Register all fleet devices with original MACs
3. [ ] Create `/spoof status` command (read-only)

### Phase 2: MAC Control (Careful)
4. [ ] Implement MAC change function with rollback
5. [ ] Create `/spoof <device> on/off` commands
6. [ ] Add MAC rotation scheduler

### Phase 3: Traffic Routing
7. [ ] Set up WireGuard on Potato
8. [ ] Create `/tunnel` command
9. [ ] Integrate with stances

### Phase 4: Advanced
10. [ ] Tor integration
11. [ ] VPN chaining
12. [ ] Leak testing

---

## Safety Checklist

Before ANY OPSEC change:
- [ ] Original config backed up
- [ ] Rollback command tested
- [ ] Change logged to database
- [ ] User confirmed action
- [ ] Network connectivity verified after change

