-- NetPet Behavioral Prediction Engine Tables
-- Migration 003: Create prediction and behavioral baseline tables

-- =====================================================
-- DEVICE PATTERNS: Learn when devices typically appear
-- =====================================================
CREATE TABLE IF NOT EXISTS device_patterns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id INTEGER NOT NULL,
    location_id TEXT,                      -- NULL = any location
    hour_of_day INTEGER NOT NULL,          -- 0-23
    day_of_week INTEGER NOT NULL,          -- 0=Monday, 6=Sunday
    appearance_count INTEGER DEFAULT 1,    -- Times seen in this slot
    avg_signal REAL,                       -- Average RSSI when seen
    last_seen_at TIMESTAMP,
    first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES devices(id),
    UNIQUE(device_id, location_id, hour_of_day, day_of_week)
);

-- Index for fast lookups
CREATE INDEX IF NOT EXISTS idx_device_patterns_lookup 
ON device_patterns(device_id, hour_of_day, day_of_week);

CREATE INDEX IF NOT EXISTS idx_device_patterns_location 
ON device_patterns(location_id, hour_of_day, day_of_week);

-- =====================================================
-- LOCATION BASELINES: Expected device counts per slot
-- =====================================================
CREATE TABLE IF NOT EXISTS location_baselines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    location_id TEXT NOT NULL,             -- profile_locations.id or 'home', 'work'
    hour_of_day INTEGER NOT NULL,          -- 0-23
    day_of_week INTEGER NOT NULL,          -- 0=Monday, 6=Sunday
    expected_device_count INTEGER DEFAULT 0,
    expected_devices TEXT,                 -- JSON array of device_ids
    variance_threshold REAL DEFAULT 0.3,   -- Acceptable variance (30%)
    sample_count INTEGER DEFAULT 0,        -- How many observations
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(location_id, hour_of_day, day_of_week)
);

CREATE INDEX IF NOT EXISTS idx_location_baselines_lookup 
ON location_baselines(location_id, hour_of_day, day_of_week);

-- =====================================================
-- PREDICTIONS: Hourly predictions vs reality
-- =====================================================
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    predicted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    location_id TEXT,
    hour_of_day INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL,
    predicted_devices TEXT,                -- JSON array of device_ids
    predicted_count INTEGER,
    actual_devices TEXT,                   -- JSON array of device_ids (filled after)
    actual_count INTEGER,
    missing_devices TEXT,                  -- JSON: devices expected but not seen
    unexpected_devices TEXT,               -- JSON: devices seen but not expected
    anomaly_score REAL DEFAULT 0,          -- 0-100
    validated_at TIMESTAMP,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_predictions_time 
ON predictions(predicted_at DESC);

CREATE INDEX IF NOT EXISTS idx_predictions_anomaly 
ON predictions(anomaly_score DESC);

-- =====================================================
-- ANOMALY LOG: Record all detected anomalies
-- =====================================================
CREATE TABLE IF NOT EXISTS anomaly_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    device_id INTEGER,                     -- NULL for location-level anomalies
    location_id TEXT,
    anomaly_type TEXT NOT NULL,            -- 'new_device', 'missing', 'unexpected', 'signal_change', 'time_anomaly'
    severity TEXT DEFAULT 'info',          -- 'info', 'low', 'medium', 'high', 'critical'
    score REAL,                            -- 0-100
    description TEXT,
    context TEXT,                          -- JSON with full context
    prediction_id INTEGER,                 -- Link to prediction that triggered this
    acknowledged INTEGER DEFAULT 0,
    acknowledged_by TEXT,
    acknowledged_at TIMESTAMP,
    FOREIGN KEY (device_id) REFERENCES devices(id),
    FOREIGN KEY (prediction_id) REFERENCES predictions(id)
);

CREATE INDEX IF NOT EXISTS idx_anomaly_log_time 
ON anomaly_log(detected_at DESC);

CREATE INDEX IF NOT EXISTS idx_anomaly_log_severity 
ON anomaly_log(severity, detected_at DESC);

CREATE INDEX IF NOT EXISTS idx_anomaly_log_device 
ON anomaly_log(device_id, detected_at DESC);

-- =====================================================
-- LEARNING STATE: Track learning mode per location
-- =====================================================
CREATE TABLE IF NOT EXISTS learning_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    location_id TEXT NOT NULL UNIQUE,
    mode TEXT DEFAULT 'learning',          -- 'learning', 'active', 'paused'
    samples_collected INTEGER DEFAULT 0,
    learning_started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    baseline_ready_at TIMESTAMP,           -- When baseline was established
    min_samples_required INTEGER DEFAULT 168, -- 1 week of hourly samples
    last_sample_at TIMESTAMP,
    config TEXT                            -- JSON for custom settings
);

CREATE INDEX IF NOT EXISTS idx_learning_state_location 
ON learning_state(location_id);

-- =====================================================
-- NETPET STATE: Track current location for scanning
-- =====================================================
CREATE TABLE IF NOT EXISTS netpet_state (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Initialize default state values
INSERT OR IGNORE INTO netpet_state (key, value) VALUES ('current_location_id', 'home');
INSERT OR IGNORE INTO netpet_state (key, value) VALUES ('current_ssid', NULL);
INSERT OR IGNORE INTO netpet_state (key, value) VALUES ('user_is_home', '1');
INSERT OR IGNORE INTO netpet_state (key, value) VALUES ('last_prediction_hour', NULL);

-- Initialize learning state for home
INSERT OR IGNORE INTO learning_state (location_id, mode) VALUES ('home', 'learning');

