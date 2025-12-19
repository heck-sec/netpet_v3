-- NetPet Device Scanning System - Schema Migration v0.2
-- This migration extends the existing grimoire.db schema WITHOUT destroying existing data
-- Run this on BOTH Pi Zero and Le Potato

-- =====================================================
--  EXTEND EXISTING DEVICES TABLE
-- =====================================================
-- Add new columns to existing devices table if they don't exist
-- SQLite doesn't have IF NOT EXISTS for columns, so we use a safe approach

-- First, check if we need to migrate by creating a backup
CREATE TABLE IF NOT EXISTS devices_backup AS SELECT * FROM devices;

-- Add new columns (will fail silently if they already exist - that's OK)
ALTER TABLE devices ADD COLUMN classification TEXT DEFAULT 'unknown';
ALTER TABLE devices ADD COLUMN label TEXT;
ALTER TABLE devices ADD COLUMN note TEXT;
ALTER TABLE devices ADD COLUMN confidence REAL DEFAULT 0.0;
ALTER TABLE devices ADD COLUMN oui TEXT;
ALTER TABLE devices ADD COLUMN location TEXT DEFAULT 'unknown';
ALTER TABLE devices ADD COLUMN scan_count INTEGER DEFAULT 0;

-- Update existing NULL values
UPDATE devices SET classification = 'unknown' WHERE classification IS NULL;
UPDATE devices SET confidence = 0.0 WHERE confidence IS NULL;
UPDATE devices SET location = 'unknown' WHERE location IS NULL;
UPDATE devices SET scan_count = 0 WHERE scan_count IS NULL;

-- =====================================================
--  SIGHTINGS TABLE - Every scan event
-- =====================================================
CREATE TABLE IF NOT EXISTS sightings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  device_id INTEGER,
  mac TEXT NOT NULL,
  seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  rssi INTEGER,
  ssid TEXT,
  channel INTEGER,
  interface TEXT,
  raw_json TEXT,
  source TEXT,
  processed INTEGER DEFAULT 0,
  FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sightings_mac ON sightings(mac);
CREATE INDEX IF NOT EXISTS idx_sightings_seen_at ON sightings(seen_at);
CREATE INDEX IF NOT EXISTS idx_sightings_source ON sightings(source);
CREATE INDEX IF NOT EXISTS idx_sightings_processed ON sightings(processed);

-- =====================================================
--  REVIEW QUEUE - Work items for human/AI review
-- =====================================================
CREATE TABLE IF NOT EXISTS review_queue (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  device_id INTEGER,
  mac TEXT NOT NULL,
  enqueued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  priority INTEGER DEFAULT 100,
  status TEXT DEFAULT 'pending',
  assigned_to TEXT,
  last_update TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_queue_status ON review_queue(status);
CREATE INDEX IF NOT EXISTS idx_queue_priority ON review_queue(priority);
CREATE INDEX IF NOT EXISTS idx_queue_mac ON review_queue(mac);

-- =====================================================
--  ACTIONS - Audit log of all actions taken
-- =====================================================
CREATE TABLE IF NOT EXISTS actions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  device_id INTEGER,
  mac TEXT,
  action TEXT NOT NULL,
  actor TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  payload TEXT,
  FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_actions_mac ON actions(mac);
CREATE INDEX IF NOT EXISTS idx_actions_created_at ON actions(created_at);
CREATE INDEX IF NOT EXISTS idx_actions_action ON actions(action);

-- =====================================================
--  HEARTBEATS - Track device online status
-- =====================================================
CREATE TABLE IF NOT EXISTS heartbeats (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  device_name TEXT UNIQUE NOT NULL,
  last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  ip_address TEXT,
  status TEXT DEFAULT 'online'
);

CREATE INDEX IF NOT EXISTS idx_heartbeats_device ON heartbeats(device_name);
CREATE INDEX IF NOT EXISTS idx_heartbeats_last_seen ON heartbeats(last_seen);

-- =====================================================
--  SETTINGS - System configuration
-- =====================================================
CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Insert default settings
INSERT OR IGNORE INTO settings (key, value) VALUES ('mode', 'scout');
INSERT OR IGNORE INTO settings (key, value) VALUES ('auto_enforce', 'false');
INSERT OR IGNORE INTO settings (key, value) VALUES ('scan_interval_seconds', '300');
INSERT OR IGNORE INTO settings (key, value) VALUES ('heartbeat_timeout_seconds', '180');
INSERT OR IGNORE INTO settings (key, value) VALUES ('home_network_ssid', 'skynet');
INSERT OR IGNORE INTO settings (key, value) VALUES ('schema_version', '0.2');

-- =====================================================
--  LOCATIONS - Network location tracking
-- =====================================================
CREATE TABLE IF NOT EXISTS locations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT UNIQUE NOT NULL,
  ssid TEXT,
  description TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Insert default locations
INSERT OR IGNORE INTO locations (name, ssid, description) VALUES ('home', 'skynet', 'Home network');
INSERT OR IGNORE INTO locations (name, description) VALUES ('work', 'Work location');
INSERT OR IGNORE INTO locations (name, description) VALUES ('unknown', 'Unknown location');

-- =====================================================
--  SYNC METADATA - Track database sync status
-- =====================================================
CREATE TABLE IF NOT EXISTS sync_metadata (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  device_name TEXT NOT NULL,
  last_sync TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  sync_direction TEXT,
  records_synced INTEGER DEFAULT 0,
  status TEXT DEFAULT 'success'
);

CREATE INDEX IF NOT EXISTS idx_sync_device ON sync_metadata(device_name);
CREATE INDEX IF NOT EXISTS idx_sync_last_sync ON sync_metadata(last_sync);

-- =====================================================
--  VIEWS - Convenient queries
-- =====================================================

-- View: Unknown devices that need review
CREATE VIEW IF NOT EXISTS v_unknown_devices AS
SELECT 
  d.id,
  d.mac,
  d.ip,
  d.vendor,
  d.hostname,
  d.first_seen,
  d.last_seen,
  d.scan_count,
  COUNT(s.id) as sighting_count,
  MAX(s.rssi) as max_rssi
FROM devices d
LEFT JOIN sightings s ON d.id = s.device_id
WHERE d.classification = 'unknown'
GROUP BY d.id
ORDER BY d.last_seen DESC;

-- View: Recent activity (last 24 hours)
CREATE VIEW IF NOT EXISTS v_recent_activity AS
SELECT 
  d.mac,
  d.vendor,
  d.hostname,
  d.classification,
  s.seen_at,
  s.rssi,
  s.source
FROM devices d
JOIN sightings s ON d.id = s.device_id
WHERE s.seen_at > datetime('now', '-24 hours')
ORDER BY s.seen_at DESC;

-- View: Pending review queue
CREATE VIEW IF NOT EXISTS v_pending_reviews AS
SELECT 
  q.id as queue_id,
  q.mac,
  q.priority,
  q.enqueued_at,
  d.vendor,
  d.hostname,
  d.ip,
  d.last_seen,
  COUNT(s.id) as sighting_count
FROM review_queue q
JOIN devices d ON q.device_id = d.id
LEFT JOIN sightings s ON d.id = s.device_id
WHERE q.status = 'pending'
GROUP BY q.id
ORDER BY q.priority ASC, q.enqueued_at ASC;

-- =====================================================
--  TRIGGERS - Automatic updates
-- =====================================================

-- Trigger: Update last_update on review_queue changes
CREATE TRIGGER IF NOT EXISTS trg_queue_update
AFTER UPDATE ON review_queue
FOR EACH ROW
BEGIN
  UPDATE review_queue SET last_update = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- Trigger: Increment scan_count on new sighting
CREATE TRIGGER IF NOT EXISTS trg_increment_scan_count
AFTER INSERT ON sightings
FOR EACH ROW
BEGIN
  UPDATE devices SET scan_count = scan_count + 1 WHERE id = NEW.device_id;
END;

-- Trigger: Update settings timestamp
CREATE TRIGGER IF NOT EXISTS trg_settings_update
AFTER UPDATE ON settings
FOR EACH ROW
BEGIN
  UPDATE settings SET updated_at = CURRENT_TIMESTAMP WHERE key = NEW.key;
END;

-- =====================================================
--  MIGRATION COMPLETE
-- =====================================================
-- Log the migration
INSERT INTO journal (title, content, type, context) 
VALUES (
  'Schema Migration v0.2',
  'Device scanning system tables created: sightings, review_queue, actions, heartbeats, settings, locations, sync_metadata',
  'system',
  'migration'
);

-- Update schema version
UPDATE settings SET value = '0.2' WHERE key = 'schema_version';

SELECT 'Migration complete! Schema version 0.2 installed.' as status;

