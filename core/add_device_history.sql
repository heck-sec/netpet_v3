-- Device History Tracking
-- Stores temporal patterns and confidence evolution

CREATE TABLE IF NOT EXISTS device_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    mac TEXT NOT NULL,
    
    -- Classification data
    device_type TEXT,
    confidence REAL,
    
    -- Signal sources
    dhcp_os TEXT,
    dhcp_confidence REAL,
    nmap_os TEXT,
    p0f_os TEXT,
    vendor TEXT,
    hostname TEXT,
    
    -- Ports and services
    open_ports TEXT,  -- JSON array
    services TEXT,    -- JSON array
    
    -- Confidence breakdown
    evidence_signals TEXT,  -- JSON array of matched signals
    conflicts TEXT,         -- JSON array of conflicts
    
    -- Temporal data
    recorded_at TEXT NOT NULL,
    last_confirmed TEXT,
    
    FOREIGN KEY (device_id) REFERENCES devices(device_id)
);

CREATE INDEX IF NOT EXISTS idx_device_history_device_id ON device_history(device_id);
CREATE INDEX IF NOT EXISTS idx_device_history_mac ON device_history(mac);
CREATE INDEX IF NOT EXISTS idx_device_history_recorded_at ON device_history(recorded_at);

-- Device State Machine
-- Tracks device progression: unknown → identified → verified → trusted

CREATE TABLE IF NOT EXISTS device_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL UNIQUE,
    mac TEXT NOT NULL,
    
    -- Current state
    state TEXT NOT NULL DEFAULT 'unknown',  -- unknown, identified, verified, trusted
    confidence REAL DEFAULT 0.0,
    
    -- State transitions
    state_history TEXT,  -- JSON array of state changes
    
    -- Timestamps
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    last_state_change TEXT,
    
    -- Gamification
    verification_points INTEGER DEFAULT 0,
    
    FOREIGN KEY (device_id) REFERENCES devices(device_id)
);

CREATE INDEX IF NOT EXISTS idx_device_states_device_id ON device_states(device_id);
CREATE INDEX IF NOT EXISTS idx_device_states_state ON device_states(state);

-- Signal Conflicts Log
-- Tracks when signals disagree (DHCP says Windows, nmap says Linux)

CREATE TABLE IF NOT EXISTS signal_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    mac TEXT NOT NULL,
    
    -- Conflict details
    signal1_type TEXT NOT NULL,  -- dhcp, nmap, p0f, etc
    signal1_value TEXT NOT NULL,
    signal2_type TEXT NOT NULL,
    signal2_value TEXT NOT NULL,
    
    -- Resolution
    resolved BOOLEAN DEFAULT 0,
    resolution_method TEXT,  -- user_override, ai_decision, time_decay
    correct_value TEXT,
    
    -- Timestamps
    detected_at TEXT NOT NULL,
    resolved_at TEXT,
    
    FOREIGN KEY (device_id) REFERENCES devices(device_id)
);

CREATE INDEX IF NOT EXISTS idx_signal_conflicts_device_id ON signal_conflicts(device_id);
CREATE INDEX IF NOT EXISTS idx_signal_conflicts_resolved ON signal_conflicts(resolved);

-- Confidence Evolution
-- Tracks how confidence changes over time

CREATE TABLE IF NOT EXISTS confidence_evolution (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    mac TEXT NOT NULL,
    
    -- Confidence data
    confidence REAL NOT NULL,
    device_type TEXT,
    
    -- What changed
    trigger_event TEXT,  -- dhcp_capture, nmap_scan, user_classification, decay
    evidence_count INTEGER,
    
    -- Timestamp
    recorded_at TEXT NOT NULL,
    
    FOREIGN KEY (device_id) REFERENCES devices(device_id)
);

CREATE INDEX IF NOT EXISTS idx_confidence_evolution_device_id ON confidence_evolution(device_id);
CREATE INDEX IF NOT EXISTS idx_confidence_evolution_recorded_at ON confidence_evolution(recorded_at);

