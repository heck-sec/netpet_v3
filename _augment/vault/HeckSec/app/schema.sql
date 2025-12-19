-- =====================================================
--  HeckSec v3.0 Database Schema Additions
--  Extends v2 schema with TOTP, files, sharing, and new entry types
--  Run this after base schema.sql
-- =====================================================

-- =====================================================
--  ENTRY TYPE TRACKING
--  Add entry_type to vault_events for better categorization
-- =====================================================

-- Add entry_type column if it doesn't exist
ALTER TABLE vault_events ADD COLUMN entry_type TEXT DEFAULT 'password';

CREATE INDEX IF NOT EXISTS idx_vault_events_type ON vault_events(entry_type);

-- =====================================================
--  TOTP METADATA
--  Store TOTP-specific configuration and backup codes
-- =====================================================

CREATE TABLE IF NOT EXISTS totp_metadata (
  entry_id TEXT PRIMARY KEY,
  algorithm TEXT DEFAULT 'SHA1',          -- SHA1, SHA256, SHA512
  digits INTEGER DEFAULT 6,               -- Usually 6 or 8
  period INTEGER DEFAULT 30,              -- Time step in seconds
  backup_codes TEXT,                      -- JSON array of backup codes
  issuer TEXT,                            -- Service name (GitHub, Google, etc.)
  account_name TEXT,                      -- Account identifier
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_used TIMESTAMP,
  use_count INTEGER DEFAULT 0,
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_totp_issuer ON totp_metadata(issuer);
CREATE INDEX IF NOT EXISTS idx_totp_last_used ON totp_metadata(last_used);

-- =====================================================
--  FILE METADATA
--  Track encrypted file storage and thumbnails
-- =====================================================

CREATE TABLE IF NOT EXISTS file_metadata (
  entry_id TEXT PRIMARY KEY,
  file_name TEXT NOT NULL,
  file_type TEXT NOT NULL,                -- MIME type: image/png, application/pdf, etc.
  file_size INTEGER NOT NULL,             -- Original file size in bytes
  storage_type TEXT NOT NULL,             -- 'inline' (<200KB) or 'external' (>200KB)
  file_ref TEXT,                          -- Reference to .enc file if external (e.g., 'hs_123.enc')
  thumbnail_size INTEGER,                 -- Thumbnail size in bytes (always inline)
  has_thumbnail BOOLEAN DEFAULT 0,        -- Whether thumbnail was generated
  encryption_iv TEXT,                     -- IV used for file encryption (JSON array)
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  accessed_at TIMESTAMP,
  access_count INTEGER DEFAULT 0,
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_file_type ON file_metadata(file_type);
CREATE INDEX IF NOT EXISTS idx_file_storage ON file_metadata(storage_type);
CREATE INDEX IF NOT EXISTS idx_file_accessed ON file_metadata(accessed_at);

-- =====================================================
--  SHARING SESSIONS
--  Track secret sharing across devices and methods
-- =====================================================

CREATE TABLE IF NOT EXISTS sharing_sessions (
  id TEXT PRIMARY KEY,                    -- UUID
  entry_id TEXT NOT NULL,
  share_method TEXT NOT NULL,             -- 'p2p', 'qr', 'link', 'clipboard'
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  expires_at TIMESTAMP,                   -- When the share link/session expires
  accessed_at TIMESTAMP,                  -- When recipient accessed the secret
  recipient_device_id TEXT,               -- Device that received the secret
  recipient_ip TEXT,                      -- IP address of recipient (for audit)
  status TEXT DEFAULT 'pending',          -- 'pending', 'accessed', 'expired', 'revoked'
  access_count INTEGER DEFAULT 0,         -- How many times accessed (for one-time links)
  max_access INTEGER DEFAULT 1,           -- Maximum allowed accesses
  metadata JSON,                          -- Additional sharing context
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE,
  FOREIGN KEY (recipient_device_id) REFERENCES devices(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_sharing_entry ON sharing_sessions(entry_id);
CREATE INDEX IF NOT EXISTS idx_sharing_method ON sharing_sessions(share_method);
CREATE INDEX IF NOT EXISTS idx_sharing_status ON sharing_sessions(status);
CREATE INDEX IF NOT EXISTS idx_sharing_expires ON sharing_sessions(expires_at);

-- =====================================================
--  API KEY METADATA
--  Track API keys with expiry and rate limits
-- =====================================================

CREATE TABLE IF NOT EXISTS api_key_metadata (
  entry_id TEXT PRIMARY KEY,
  service_name TEXT NOT NULL,             -- GitHub, OpenAI, Stripe, etc.
  key_type TEXT,                          -- 'api_key', 'access_token', 'secret_key'
  rate_limit TEXT,                        -- Human-readable rate limit (e.g., '5000/hour')
  expires_at TIMESTAMP,                   -- When the key expires
  scopes TEXT,                            -- JSON array of permissions/scopes
  environment TEXT,                       -- 'production', 'development', 'staging'
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_used TIMESTAMP,
  use_count INTEGER DEFAULT 0,
  is_active BOOLEAN DEFAULT 1,            -- Whether key is still valid
  rotation_reminder TIMESTAMP,            -- When to remind user to rotate
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_api_service ON api_key_metadata(service_name);
CREATE INDEX IF NOT EXISTS idx_api_expires ON api_key_metadata(expires_at);
CREATE INDEX IF NOT EXISTS idx_api_active ON api_key_metadata(is_active);

-- =====================================================
--  SSH KEY METADATA
--  Track SSH key pairs and their usage
-- =====================================================

CREATE TABLE IF NOT EXISTS ssh_key_metadata (
  entry_id TEXT PRIMARY KEY,
  key_type TEXT NOT NULL,                 -- 'rsa', 'ed25519', 'ecdsa'
  key_size INTEGER,                       -- 2048, 4096, etc.
  fingerprint TEXT,                       -- SSH key fingerprint
  public_key TEXT,                        -- Public key (not encrypted, safe to store)
  comment TEXT,                           -- Key comment/label
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_used TIMESTAMP,
  use_count INTEGER DEFAULT 0,
  associated_hosts TEXT,                  -- JSON array of hostnames
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_ssh_type ON ssh_key_metadata(key_type);
CREATE INDEX IF NOT EXISTS idx_ssh_fingerprint ON ssh_key_metadata(fingerprint);

-- =====================================================
--  RECOVERY PHRASE METADATA
--  Track BIP39 seed phrases and crypto wallets
-- =====================================================

CREATE TABLE IF NOT EXISTS recovery_phrase_metadata (
  entry_id TEXT PRIMARY KEY,
  phrase_length INTEGER NOT NULL,         -- 12, 15, 18, 21, or 24 words
  wallet_type TEXT,                       -- 'metamask', 'ledger', 'trezor', 'custom'
  blockchain TEXT,                        -- 'ethereum', 'bitcoin', 'solana', etc.
  derivation_path TEXT,                   -- BIP44 derivation path
  addresses TEXT,                         -- JSON array of associated addresses
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_verified TIMESTAMP,                -- When user last verified the phrase
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_recovery_wallet ON recovery_phrase_metadata(wallet_type);
CREATE INDEX IF NOT EXISTS idx_recovery_blockchain ON recovery_phrase_metadata(blockchain);

-- =====================================================
--  SECURE NOTE METADATA
--  Track encrypted notes with markdown support
-- =====================================================

CREATE TABLE IF NOT EXISTS secure_note_metadata (
  entry_id TEXT PRIMARY KEY,
  note_type TEXT DEFAULT 'general',       -- 'general', 'code', 'document', 'journal'
  word_count INTEGER,
  has_markdown BOOLEAN DEFAULT 0,
  tags TEXT,                              -- JSON array of tags
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_edited TIMESTAMP,
  edit_count INTEGER DEFAULT 0,
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_note_type ON secure_note_metadata(note_type);
CREATE INDEX IF NOT EXISTS idx_note_edited ON secure_note_metadata(last_edited);

-- =====================================================
--  CREDIT CARD METADATA
--  Track payment card details (encrypted)
-- =====================================================

CREATE TABLE IF NOT EXISTS credit_card_metadata (
  entry_id TEXT PRIMARY KEY,
  card_type TEXT,                         -- 'visa', 'mastercard', 'amex', etc.
  last_four TEXT,                         -- Last 4 digits (safe to store)
  expiry_month INTEGER,
  expiry_year INTEGER,
  cardholder_name TEXT,
  billing_address TEXT,                   -- JSON object
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  last_used TIMESTAMP,
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_card_type ON credit_card_metadata(card_type);
CREATE INDEX IF NOT EXISTS idx_card_expiry ON credit_card_metadata(expiry_year, expiry_month);

-- =====================================================
--  IDENTITY METADATA
--  Track personal documents (passport, license, etc.)
-- =====================================================

CREATE TABLE IF NOT EXISTS identity_metadata (
  entry_id TEXT PRIMARY KEY,
  document_type TEXT NOT NULL,            -- 'passport', 'drivers_license', 'id_card', etc.
  document_number TEXT,                   -- Encrypted separately
  issuing_country TEXT,
  issuing_authority TEXT,
  issue_date DATE,
  expiry_date DATE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_identity_type ON identity_metadata(document_type);
CREATE INDEX IF NOT EXISTS idx_identity_expiry ON identity_metadata(expiry_date);

-- =====================================================
--  P2P NETWORK PEERS
--  Track nearby devices for local network sharing
-- =====================================================

CREATE TABLE IF NOT EXISTS p2p_peers (
  id TEXT PRIMARY KEY,                    -- UUID
  device_id TEXT,                         -- Reference to devices table
  peer_name TEXT NOT NULL,
  peer_ip TEXT NOT NULL,
  peer_port INTEGER,
  public_key TEXT,                        -- For encrypted P2P communication
  last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  is_trusted BOOLEAN DEFAULT 0,           -- Whether user has approved this peer
  connection_count INTEGER DEFAULT 0,
  FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_p2p_device ON p2p_peers(device_id);
CREATE INDEX IF NOT EXISTS idx_p2p_trusted ON p2p_peers(is_trusted);
CREATE INDEX IF NOT EXISTS idx_p2p_last_seen ON p2p_peers(last_seen);

-- =====================================================
--  VIEWS FOR v3 FEATURES
-- =====================================================

-- Entry type summary
CREATE VIEW IF NOT EXISTS entry_type_summary AS
SELECT 
  entry_type,
  COUNT(*) as count,
  MAX(timestamp) as last_activity
FROM vault_events
GROUP BY entry_type;

-- Expiring items (API keys, credit cards, identities)
CREATE VIEW IF NOT EXISTS expiring_items AS
SELECT 
  'api_key' as item_type,
  ve.entry_id,
  ve.entry_label,
  ak.expires_at,
  CAST((julianday(ak.expires_at) - julianday('now')) AS INTEGER) as days_until_expiry
FROM vault_events ve
JOIN api_key_metadata ak ON ve.entry_id = ak.entry_id
WHERE ak.expires_at IS NOT NULL AND ak.is_active = 1
UNION ALL
SELECT 
  'credit_card' as item_type,
  ve.entry_id,
  ve.entry_label,
  date(cc.expiry_year || '-' || printf('%02d', cc.expiry_month) || '-01') as expires_at,
  CAST((julianday(date(cc.expiry_year || '-' || printf('%02d', cc.expiry_month) || '-01')) - julianday('now')) AS INTEGER) as days_until_expiry
FROM vault_events ve
JOIN credit_card_metadata cc ON ve.entry_id = cc.entry_id
UNION ALL
SELECT 
  'identity' as item_type,
  ve.entry_id,
  ve.entry_label,
  im.expiry_date as expires_at,
  CAST((julianday(im.expiry_date) - julianday('now')) AS INTEGER) as days_until_expiry
FROM vault_events ve
JOIN identity_metadata im ON ve.entry_id = im.entry_id
WHERE im.expiry_date IS NOT NULL
ORDER BY days_until_expiry ASC;

-- Sharing activity
CREATE VIEW IF NOT EXISTS sharing_activity AS
SELECT 
  ss.id,
  ss.share_method,
  ve.entry_label,
  ss.created_at,
  ss.accessed_at,
  ss.status,
  d.hostname as recipient_hostname
FROM sharing_sessions ss
JOIN vault_events ve ON ss.entry_id = ve.entry_id
LEFT JOIN devices d ON ss.recipient_device_id = d.id
ORDER BY ss.created_at DESC;

-- =====================================================
--  TRIGGERS FOR v3
-- =====================================================

-- Auto-expire sharing sessions
CREATE TRIGGER IF NOT EXISTS trg_expire_sharing_sessions
AFTER INSERT ON sharing_sessions
FOR EACH ROW
WHEN NEW.expires_at IS NOT NULL
BEGIN
  UPDATE sharing_sessions 
  SET status = 'expired' 
  WHERE id = NEW.id 
    AND datetime('now') > datetime(expires_at)
    AND status = 'pending';
END;

-- Track file access
CREATE TRIGGER IF NOT EXISTS trg_track_file_access
AFTER UPDATE ON vault_events
FOR EACH ROW
WHEN NEW.event_type = 'accessed' 
  AND EXISTS (SELECT 1 FROM file_metadata WHERE entry_id = NEW.entry_id)
BEGIN
  UPDATE file_metadata 
  SET accessed_at = CURRENT_TIMESTAMP,
      access_count = access_count + 1
  WHERE entry_id = NEW.entry_id;
END;

-- Track TOTP usage
CREATE TRIGGER IF NOT EXISTS trg_track_totp_usage
AFTER UPDATE ON vault_events
FOR EACH ROW
WHEN NEW.event_type = 'accessed' 
  AND EXISTS (SELECT 1 FROM totp_metadata WHERE entry_id = NEW.entry_id)
BEGIN
  UPDATE totp_metadata 
  SET last_used = CURRENT_TIMESTAMP,
      use_count = use_count + 1
  WHERE entry_id = NEW.entry_id;
END;

-- =====================================================
--  SETTINGS FOR v3
-- =====================================================

INSERT OR IGNORE INTO settings (key, value, description) VALUES
  ('schema_version', '3.0', 'HeckSec database schema version'),
  ('totp_enabled', '1', 'Enable TOTP authenticator features'),
  ('file_storage_enabled', '1', 'Enable encrypted file storage'),
  ('sharing_enabled', '1', 'Enable secret sharing features'),
  ('p2p_enabled', '0', 'Enable local network P2P sharing (requires user approval)'),
  ('max_file_size_mb', '50', 'Maximum file size for storage (MB)'),
  ('thumbnail_max_size_kb', '50', 'Maximum thumbnail size (KB)'),
  ('share_link_expiry_hours', '24', 'Default expiry time for share links (hours)'),
  ('clipboard_auto_clear_seconds', '20', 'Auto-clear clipboard after copy (seconds)'),
  ('auto_lock_minutes', '10', 'Auto-lock vault after inactivity (minutes)');

-- =====================================================
--  LINEAR INTEGRATION (v3.6)
-- =====================================================

CREATE TABLE IF NOT EXISTS linear_projects (
  entry_id TEXT PRIMARY KEY,
  team_id TEXT NOT NULL,
  team_name TEXT NOT NULL,
  team_key TEXT NOT NULL,
  workspace_name TEXT,
  auto_sync BOOLEAN DEFAULT 1,
  sync_interval INTEGER DEFAULT 300,
  last_synced TIMESTAMP,
  stats TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (entry_id) REFERENCES vault_events(entry_id)
);

CREATE TABLE IF NOT EXISTS linear_issues (
  id TEXT PRIMARY KEY,
  project_entry_id TEXT NOT NULL,
  issue_id TEXT NOT NULL,
  identifier TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT,
  state_id TEXT,
  state_name TEXT,
  state_type TEXT,
  priority INTEGER DEFAULT 0,
  estimate INTEGER,
  assignee_id TEXT,
  assignee_name TEXT,
  creator_id TEXT,
  creator_name TEXT,
  labels TEXT,
  project_id TEXT,
  project_name TEXT,
  cycle_id TEXT,
  cycle_name TEXT,
  cycle_number INTEGER,
  url TEXT,
  created_at TIMESTAMP,
  updated_at TIMESTAMP,
  completed_at TIMESTAMP,
  canceled_at TIMESTAMP,
  due_date DATE,
  FOREIGN KEY (project_entry_id) REFERENCES linear_projects(entry_id)
);

CREATE INDEX IF NOT EXISTS idx_linear_issues_project ON linear_issues(project_entry_id);
CREATE INDEX IF NOT EXISTS idx_linear_issues_state ON linear_issues(state_type);
CREATE INDEX IF NOT EXISTS idx_linear_issues_assignee ON linear_issues(assignee_id);

-- =====================================================
--  KANBAN BOARD SYSTEM (v3.6)
-- =====================================================

CREATE TABLE IF NOT EXISTS kanban_boards (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT,
  linked_project_type TEXT,  -- 'linear', 'github', 'local'
  linked_project_id TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS kanban_columns (
  id TEXT PRIMARY KEY,
  board_id TEXT NOT NULL,
  name TEXT NOT NULL,
  color TEXT DEFAULT '#95a2b3',
  position INTEGER NOT NULL,
  wip_limit INTEGER,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (board_id) REFERENCES kanban_boards(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS kanban_cards (
  id TEXT PRIMARY KEY,
  column_id TEXT NOT NULL,
  title TEXT NOT NULL,
  description TEXT,
  position INTEGER NOT NULL,
  linked_entry_id TEXT,
  linked_entry_type TEXT DEFAULT 'local',  -- 'local', 'linear', 'github', 'vault'
  assignee TEXT,
  labels TEXT,
  due_date DATE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (column_id) REFERENCES kanban_columns(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_kanban_columns_board ON kanban_columns(board_id);
CREATE INDEX IF NOT EXISTS idx_kanban_cards_column ON kanban_cards(column_id);
CREATE INDEX IF NOT EXISTS idx_kanban_cards_linked ON kanban_cards(linked_entry_id);

-- =====================================================
--  VIEWS FOR LINEAR AND KANBAN
-- =====================================================

CREATE VIEW IF NOT EXISTS linear_issue_summary AS
SELECT
  lp.entry_id,
  lp.team_name,
  COUNT(li.id) as total_issues,
  SUM(CASE WHEN li.state_type = 'backlog' THEN 1 ELSE 0 END) as backlog_count,
  SUM(CASE WHEN li.state_type = 'unstarted' THEN 1 ELSE 0 END) as todo_count,
  SUM(CASE WHEN li.state_type = 'started' THEN 1 ELSE 0 END) as in_progress_count,
  SUM(CASE WHEN li.state_type = 'completed' THEN 1 ELSE 0 END) as done_count,
  SUM(CASE WHEN li.state_type = 'canceled' THEN 1 ELSE 0 END) as canceled_count,
  SUM(li.estimate) as total_estimate
FROM linear_projects lp
LEFT JOIN linear_issues li ON lp.entry_id = li.project_entry_id
GROUP BY lp.entry_id;

CREATE VIEW IF NOT EXISTS kanban_board_summary AS
SELECT
  kb.id,
  kb.name,
  kb.linked_project_type,
  COUNT(DISTINCT kc.id) as column_count,
  COUNT(kcard.id) as card_count,
  kb.updated_at
FROM kanban_boards kb
LEFT JOIN kanban_columns kc ON kb.id = kc.board_id
LEFT JOIN kanban_cards kcard ON kc.id = kcard.column_id
GROUP BY kb.id;

-- =====================================================
--  TRIGGERS FOR LINEAR AND KANBAN
-- =====================================================

CREATE TRIGGER IF NOT EXISTS trg_update_linear_project_stats
AFTER INSERT ON linear_issues
BEGIN
  UPDATE linear_projects
  SET stats = json_object(
    'total_issues', (SELECT COUNT(*) FROM linear_issues WHERE project_entry_id = NEW.project_entry_id),
    'backlog', (SELECT COUNT(*) FROM linear_issues WHERE project_entry_id = NEW.project_entry_id AND state_type = 'backlog'),
    'in_progress', (SELECT COUNT(*) FROM linear_issues WHERE project_entry_id = NEW.project_entry_id AND state_type = 'started'),
    'done', (SELECT COUNT(*) FROM linear_issues WHERE project_entry_id = NEW.project_entry_id AND state_type = 'completed')
  )
  WHERE entry_id = NEW.project_entry_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_update_kanban_board_timestamp
AFTER UPDATE ON kanban_cards
BEGIN
  UPDATE kanban_boards
  SET updated_at = CURRENT_TIMESTAMP
  WHERE id = (SELECT board_id FROM kanban_columns WHERE id = NEW.column_id);
END;

-- =====================================================
--  SETTINGS FOR v3.6
-- =====================================================

INSERT OR IGNORE INTO settings (key, value, description) VALUES
  ('linear_enabled', '1', 'Enable Linear integration'),
  ('kanban_enabled', '1', 'Enable Kanban board system'),
  ('linear_sync_interval', '300', 'Linear auto-sync interval (seconds)'),
  ('kanban_auto_save', '1', 'Auto-save Kanban board changes');

-- =====================================================
--  PROJECT INTELLIGENCE SYSTEM (v3.7)
-- =====================================================

-- Projects table
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT,
  status TEXT DEFAULT 'active',  -- 'active', 'archived', 'completed'
  tags TEXT,  -- JSON array
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Project context (human and AI summaries)
CREATE TABLE IF NOT EXISTS project_context (
  project_id TEXT PRIMARY KEY,
  human_summary TEXT,
  ai_summary TEXT,
  last_ai_generated TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- Database schemas
CREATE TABLE IF NOT EXISTS schemas (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT,
  mermaid_code TEXT NOT NULL,
  source_type TEXT,  -- 'supabase', 'postgresql', 'manual'
  source_data TEXT,  -- Original JSON or SQL
  tags TEXT,  -- JSON array
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Schema tables (for statistics)
CREATE TABLE IF NOT EXISTS schema_tables (
  id TEXT PRIMARY KEY,
  schema_id TEXT NOT NULL,
  table_name TEXT NOT NULL,
  column_count INTEGER DEFAULT 0,
  FOREIGN KEY (schema_id) REFERENCES schemas(id) ON DELETE CASCADE
);

-- Universal tagging system
CREATE TABLE IF NOT EXISTS entity_tags (
  entity_id TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  tag TEXT NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (entity_id, tag)
);

CREATE INDEX IF NOT EXISTS idx_entity_tags_tag ON entity_tags(tag);
CREATE INDEX IF NOT EXISTS idx_entity_tags_entity ON entity_tags(entity_id);
CREATE INDEX IF NOT EXISTS idx_entity_tags_type ON entity_tags(entity_type);

-- Tag index (for fast lookups)
CREATE TABLE IF NOT EXISTS tag_index (
  tag TEXT PRIMARY KEY,
  entity_count INTEGER DEFAULT 0,
  last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- =====================================================
--  VIEWS FOR PROJECT INTELLIGENCE
-- =====================================================

CREATE VIEW IF NOT EXISTS project_stats AS
SELECT
  p.id,
  p.name,
  p.status,
  COUNT(DISTINCT s.id) as schema_count,
  COUNT(DISTINCT ve.entry_id) as entry_count,
  COUNT(DISTINCT kb.id) as board_count,
  p.updated_at
FROM projects p
LEFT JOIN schemas s ON s.tags LIKE '%' || p.id || '%'
LEFT JOIN vault_events ve ON ve.entry_label LIKE '%' || p.name || '%'
LEFT JOIN kanban_boards kb ON kb.linked_project_id = p.id
GROUP BY p.id;

CREATE VIEW IF NOT EXISTS tag_usage AS
SELECT
  tag,
  COUNT(DISTINCT entity_id) as usage_count,
  COUNT(DISTINCT entity_type) as type_count,
  MAX(created_at) as last_used
FROM entity_tags
GROUP BY tag
ORDER BY usage_count DESC;

-- =====================================================
--  TRIGGERS FOR PROJECT INTELLIGENCE
-- =====================================================

CREATE TRIGGER IF NOT EXISTS trg_update_project_timestamp
AFTER UPDATE ON projects
BEGIN
  UPDATE projects
  SET updated_at = CURRENT_TIMESTAMP
  WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_update_schema_timestamp
AFTER UPDATE ON schemas
BEGIN
  UPDATE schemas
  SET updated_at = CURRENT_TIMESTAMP
  WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_update_tag_index
AFTER INSERT ON entity_tags
BEGIN
  INSERT OR REPLACE INTO tag_index (tag, entity_count, last_used)
  VALUES (
    NEW.tag,
    (SELECT COUNT(DISTINCT entity_id) FROM entity_tags WHERE tag = NEW.tag),
    CURRENT_TIMESTAMP
  );
END;

CREATE TRIGGER IF NOT EXISTS trg_cleanup_tag_index
AFTER DELETE ON entity_tags
BEGIN
  UPDATE tag_index
  SET entity_count = (SELECT COUNT(DISTINCT entity_id) FROM entity_tags WHERE tag = OLD.tag)
  WHERE tag = OLD.tag;

  DELETE FROM tag_index WHERE entity_count = 0;
END;

-- =====================================================
--  SETTINGS FOR v3.7
-- =====================================================

INSERT OR IGNORE INTO settings (key, value, description) VALUES
  ('project_intelligence_enabled', '1', 'Enable Project Intelligence dashboard'),
  ('mermaid_enabled', '1', 'Enable Mermaid schema visualization'),
  ('tagging_enabled', '1', 'Enable universal tagging system'),
  ('ai_summaries_enabled', '0', 'Enable AI-generated project summaries (requires API key)');

-- =====================================================
--  INITIALIZATION COMPLETE
-- =====================================================

SELECT 'HeckSec v3.7 schema additions applied successfully' as status;

