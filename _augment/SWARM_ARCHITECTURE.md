# NetPet Swarm Architecture

## Circular Buddy System (Army Ants)

Each device monitors exactly ONE peer in a ring topology:
```
2 devices:  Potato ↔ Pi Zero (bidirectional since only 2)
3 devices:  A → B → C → A
4 devices:  A → B → C → D → A
N devices:  Each watches the next, last watches first
```

## Benefits
- **Minimal traffic**: Each device only pings/checks ONE peer
- **Full coverage**: If anyone drops, their buddy notices
- **Self-healing**: Buddy can SSH in and restart services
- **Scalable**: Just add device to ring, update 2 configs

## Implementation

### Database Table: `swarm_peers`
```sql
CREATE TABLE swarm_peers (
    device_id TEXT PRIMARY KEY,     -- This device's ID (hostname)
    buddy_device TEXT,              -- Who I monitor (next in ring)
    buddy_ip_local TEXT,            -- Their local IP
    buddy_ip_tailscale TEXT,        -- Their Tailscale IP
    buddy_ssh_user TEXT DEFAULT 'root',
    buddy_ssh_port INTEGER DEFAULT 22,
    last_buddy_check TIMESTAMP,
    buddy_status TEXT               -- 'online', 'unreachable', 'services_down'
);
```

### Ring Registration Flow
1. New device boots → registers with master (Potato)
2. Master assigns it a position in the ring
3. Previous last device gets config updated (now watches new device)
4. New device watches first device (completes ring)

### Health Check Flow
1. Every 30 min, check buddy:
   - Ping (3 attempts)
   - If reachable, SSH and check core services
   - If services down, attempt restart
2. If buddy unreachable after 3 checks, alert swarm
3. Other devices can volunteer to take over monitoring temporarily

## Device Recommendations

### For Indoor/Always-On
- **Libre Renegade Elite**: RK3399, 4GB RAM, good for heavier tasks
- **ODROID-N2+**: Amlogic S922X, 4GB, excellent performance/watt
- **ODROID-C4**: Amlogic S905X3, 4GB, cheaper but capable

### For Outdoor/Camera
- **Seeed XIAO ESP32S3 Sense**: Camera + WiFi/BLE, ultra low power
- **Seeed reTerminal DM**: Industrial, weatherproof display
- **Custom**: ESP32-CAM in weatherproof enclosure

### For Mobile/Portable
- **Pi Zero 2 W**: Tiny, WiFi, battery-friendly
- **LilyGo T-Display S3**: Screen + ESP32, pocketable

## Camera Integration (XIAO)

### Door Cam Flow
```
Motion/Person detected
    ↓
XIAO captures image
    ↓
POST to Potato API: /api/camera/motion
    ↓
Potato correlates with network activity
    - New device on WiFi? → High alert, save face
    - Known device (your phone)? → "Welcome home!"
    - No device? → Suspicious, escalate
    ↓
AI analysis (if enabled)
    ↓
Telegram notification with context
```

### Home/Away Detection
- Camera sees you leave → mark "away" after 5 min
- Camera sees you return → mark "home" immediately  
- Correlate with phone presence on WiFi
- Adjust stance automatically (away = more vigilant)

## Companion Personality Evolution

See COMPANION_EVOLUTION.md for psychology research on:
- Language acquisition stages
- Personality emergence through interaction
- Learning from user writing patterns
- Emotional intelligence development

