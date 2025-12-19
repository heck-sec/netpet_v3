# NetPet Schema Reference (grimoire.db)

## ⚠️ CRITICAL: READ THIS FIRST

**HOSTNAME IS IN `device_details`, NOT `devices`!**

When querying devices, ALWAYS use this JOIN pattern:
```sql
SELECT d.*, dd.hostname, dd.custom_name, dd.model, dc.device_type, dc.ownership
FROM devices d
LEFT JOIN device_details dd ON d.id = dd.device_id
LEFT JOIN device_classifications dc ON d.id = dc.device_id
```

**Device info is split across 4 tables:**
- `devices` - MAC, IP, vendor, uid, timestamps
- `device_details` - hostname, custom_name, model, notes
- `device_classifications` - device_type, ownership, confidence
- `device_trust` - trust_level, pentest_allowed

---

## CORE TABLES

### devices (main device registry)
- id, mac, ip, vendor, uid, first_seen, last_seen, signal_strength, protocol, scan_count, is_presence_indicator, capabilities, tags, updated_at

### device_classifications
- device_id, device_type, confidence, ownership, relationship, classified_by, classified_at, notes

### device_details  
- device_id, custom_name, hostname, label, notes, model, purpose, oui, location, name_source, updated_at

### device_trust
- device_id, trust_level (0-10), trust_status, risk_level, pentest_allowed, alert_priority, trusted_at, trusted_by

### device_game_stats
- device_id, hp, game_points, last_pentest, achievements (JSON)

---

## PROFILE SYSTEM

### user_profiles
- id, username, telegram_id, display_name, preferences (JSON)
- birth_month, birth_day, birth_year, zodiac_sign
- device_id, security_level (self/friend/foe), timezone, profile_type
- email, phone, avatar_emoji, bio
- opsec_score, trust_score, migration_progress
- totp_secret, totp_enabled, auth_required_level

### profile_devices (profile ↔ device link)
- profile_id, device_id, relationship (owned/borrowed/managed/monitored/target)
- confidence, is_primary, device_role, friendly_name, linked_at, linked_by, notes

### accounts
- id (acc_xxx), profile_id, service, service_category, username, email, phone, account_url
- has_password, has_totp, password_strength, mfa_enabled, mfa_type
- totp_secret, totp_algorithm, totp_digits, totp_period, label
- breach_detected, risk_level, migration_status, importance, tags (JSON), vault_entry_id

### networks
- id (net_xxx), name, network_type (wifi/vpn/mesh/cellular), ssid, bssid, security_type
- vpn_provider, vpn_endpoint, trust_level, is_home_network, is_work_network
- typical_location, wifi_password, vault_entry_id, notes, tags (JSON)

### profile_networks (profile ↔ network link)
- profile_id, network_id, relationship (owner/admin/member/guest/target)
- has_access, access_level, linked_at, last_connected, connection_count

### profile_locations
- id (loc_xxx), profile_id, name, location_type
- latitude, longitude, address, city, country, timezone
- associated_networks (JSON), primary_ssid, trust_level
- visit_count, last_visit, geofence_radius_meters, alert_on_enter/exit

---

## GAMIFICATION

### game_profiles
- profile_id, level, xp, xp_to_next_level
- opsec_points, discovery_points, liberation_points, pentest_points
- daily_streak, longest_streak, opsec_rank, hacker_rank
- accounts_secured, accounts_migrated, devices_discovered, vulnerabilities_found

### game_achievements
- achievement_id, name, description, category
- requirement_type, requirement_value, points, badge_emoji
- unlocked_by, unlocked_at

---

## SCANNING & INVESTIGATIONS

### investigations
- device_id, mac, investigation_type, status, priority
- capture_id, findings (JSON), ai_analysis, risk_score
- recommended_action, assigned_to, started_at, completed_at

### captures (pcap files)
- device_id, mac, capture_type, protocol, started_at, ended_at
- packet_count, file_path, file_size_bytes, interesting_findings (JSON)
- summary, analyzed, triggered_by, node_name

### wifi_scans / ble_scans
- WiFi: mac, ssid, bssid, channel, signal_strength, encryption, vendor
- BLE: mac, name, rssi, tx_power, device_type, manufacturer, services (JSON)

---

## STANCE SYSTEM

### stances
- name, display_name, description, emoji, scan_interval, alert_threshold, ai_behavior

### stance_state
- device_hostname, profile_id, current_stance, previous_stance, auto_mode
- trigger_reason, trigger_timestamp, scans_in_current_stance

---

## AUTH & SESSIONS

### auth_sessions
- profile_id, telegram_id, authenticated_at, expires_at, is_active, auth_method

---

## KEY RELATIONSHIPS

```
user_profiles (1) ←→ (N) profile_devices ←→ (1) devices
user_profiles (1) ←→ (N) profile_networks ←→ (1) networks  
user_profiles (1) ←→ (N) accounts
user_profiles (1) ←→ (N) profile_locations
devices (1) ←→ (1) device_classifications
devices (1) ←→ (1) device_details
devices (1) ←→ (1) device_trust
devices (1) ←→ (1) device_game_stats
```

## TRUST LEVELS
- Networks: trusted, neutral, untrusted, hostile (+ home, work)
- Devices: trusted, suspicious, blocked, unknown
- Ownership: personal, friend, work, enemy, unknown
- Relationship: owned, borrowed, managed, monitored, target

---

## RESEARCH SYSTEM (Bug Bounty / OSINT)

### research_targets
- id, name, domain (UNIQUE), program_name, program_url, platform (hackerone/bugcrowd/direct)
- in_scope (JSON), out_of_scope (JSON), tech_stack (JSON), frameworks (JSON)
- status (active/paused/archived), priority (1-3), findings_count, bounties_earned
- last_scanned, scan_frequency, notes, tags (JSON), created_at, updated_at

### recon_assets
- id, target_id (FK), asset_type (subdomain/ip/endpoint/parameter), value
- status (alive/dead/unknown/interesting), http_status, title, tech_fingerprint (JSON)
- content_length, discovery_method, discovered_at, last_checked
- interesting (flag), tested (flag), notes

### research_findings
- id, target_id (FK), asset_id (FK), title, finding_type (vuln/info/recon/miscconfig)
- severity (critical/high/medium/low/info), cvss_score, cve_id, cwe_id
- description, reproduction_steps, evidence (JSON), poc_code
- status (new/verified/reported/accepted/paid/duplicate/invalid)
- reported_at, report_url, bounty_amount, paid_at, notes, tags (JSON)

### research_watches
- id, target_id (FK), url (UNIQUE), watch_type (content/headers/status/hash)
- check_interval, last_checked, last_changed, last_hash, last_status, last_content
- alert_on_change, alert_sent, notes, created_at

### cve_tracking
- id, cve_id (UNIQUE), title, severity, cvss_score
- affected_products (JSON), detection_patterns (JSON), nuclei_template
- targets_checked, targets_vulnerable, last_checked
- reference_urls (JSON), notes, created_at, updated_at

---

## BEHAVIORAL PREDICTION SYSTEM

### device_patterns (device appearance patterns)
- id, device_id, location_id (nullable), hour_of_day (0-23), day_of_week (0=Mon, 6=Sun)
- appearance_count, avg_signal, last_seen_at, first_seen_at
- UNIQUE(device_id, location_id, hour_of_day, day_of_week)

### location_baselines (expected devices per time slot)
- id, location_id, hour_of_day, day_of_week
- expected_device_count, expected_devices (JSON array of device_ids)
- variance_threshold (default 0.3), sample_count, last_updated
- UNIQUE(location_id, hour_of_day, day_of_week)

### predictions (hourly predictions vs reality)
- id, predicted_at, location_id, hour_of_day, day_of_week
- predicted_devices (JSON), predicted_count
- actual_devices (JSON), actual_count
- missing_devices (JSON), unexpected_devices (JSON)
- anomaly_score (0-100), validated_at, notes

### anomaly_log (detected anomalies)
- id, detected_at, device_id (nullable), location_id, prediction_id
- anomaly_type (new_device/missing/unexpected/signal_change/time_anomaly)
- severity (info/low/medium/high/critical), score (0-100)
- description, context (JSON)
- acknowledged, acknowledged_by, acknowledged_at

### learning_state (learning mode per location)
- id, location_id (UNIQUE), mode (learning/active/paused)
- samples_collected, learning_started_at, baseline_ready_at
- min_samples_required (default 168 = 1 week hourly)
- last_sample_at, config (JSON)

### netpet_state (key-value state storage)
- key (PRIMARY KEY), value, updated_at
- Keys: current_location_id, current_ssid, user_is_home, last_prediction_hour

