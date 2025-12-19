# NetPet Location Awareness Architecture

## The Vision
NetPet should ALWAYS know:
1. **Where IT is** (home, work, mobile)
2. **Where devices were DISCOVERED**
3. **Where devices have been SEEN** (multi-location tracking)
4. **When YOU leave/arrive** (presence detection)

## Smart Location Detection (Not Constant GPS Polling)

### Triggers for Location Check
1. **Network Change** - SSID changes (primary trigger)
2. **IP Change** - New DHCP lease or subnet
3. **GPS Periodic** - Every 15 min when mobile, 1hr when stationary
4. **Manual** - `/location set <name>` or `/location here`

### Location Inference Hierarchy
```
1. SSID Match → Known location (skynet = home)
2. GPS Match → Within geofence of known location
3. IP Pattern → 192.168.1.x = home subnet
4. Unknown → Prompt "New location detected - name it?"
```

## Database Schema Additions

### devices table - add location fields
```sql
ALTER TABLE devices ADD COLUMN discovered_location_id TEXT;  -- Where first seen
ALTER TABLE devices ADD COLUMN discovered_ssid TEXT;         -- Network when discovered
ALTER TABLE devices ADD COLUMN discovered_at TIMESTAMP;      -- When first discovered
```

### device_location_history - track device across locations
```sql
CREATE TABLE device_location_history (
    id INTEGER PRIMARY KEY,
    device_id INTEGER,
    location_id TEXT,
    ssid TEXT,
    first_seen_at TIMESTAMP,
    last_seen_at TIMESTAMP,
    signal_count INTEGER DEFAULT 1,
    FOREIGN KEY (device_id) REFERENCES devices(id),
    FOREIGN KEY (location_id) REFERENCES profile_locations(id)
);
```

### netpet_state - where is NetPet right now?
```sql
CREATE TABLE netpet_state (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- Keys: current_location_id, current_ssid, current_gps_lat, current_gps_lon,
--       user_is_home (boolean), last_gps_check, last_network_check
```

## Location Flow

### On Boot / Network Change
```
1. Check current SSID → lookup in networks table
2. If is_home_network=1 → Set current_location='home'
3. If known location → Set current_location=that
4. If unknown SSID → Check GPS → Create new location OR mark "roaming"
```

### On Device Discovery
```
1. Get current_location from netpet_state
2. Set device.discovered_location_id = current_location
3. Set device.discovered_ssid = current_ssid
4. Log to device_location_history
```

### On Returning Home
```
1. Detect SSID=skynet (home network)
2. Set netpet_state.current_location = 'home'
3. Query: "SELECT * FROM devices WHERE discovered_location_id != 'home'"
4. Show: "📍 You brought back 7 devices from 'work'"
```

## AI Integration

### Context sent to Oracle:
- Current location name + type (home/work/mobile)
- How long at this location
- Devices seen HERE vs discovered ELSEWHERE
- Network trust level

### Learning Loop:
```
User classifies device → Save location context
Later: Same device type at same location → Higher confidence
Pattern: "iOS devices at work = colleagues' phones"
```

## Commands

```
/location              → Show current location + status
/location set <name>   → Manually set location
/location add <name>   → Create new location at current GPS/SSID
/location list         → All known locations
/location devices      → Devices discovered at current location
/location brought      → Devices from OTHER locations seen here
/network               → Current network + location link
```

