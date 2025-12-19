#!/usr/bin/env python3
"""
NetPet Database API
Lightweight Flask API for n8n-lite to interact with grimoire.db
Runs on Le Potato at http://lepotato.local:5055
"""

import os
import sys
import sqlite3
import json
import subprocess
import re
import threading
import time
from datetime import datetime
from typing import List, Dict, Optional
from flask import Flask, request, jsonify
from functools import wraps
from queue import SimpleQueue

# Add parent directory to path for core modules
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

try:
    from core.scanner_manager import ScannerManager
    SCANNER_AVAILABLE = True
except ImportError:
    SCANNER_AVAILABLE = False
    print("⚠️  ScannerManager not available - scan triggering will be limited")

try:
    from core.alert_handler import AlertHandler
    ALERT_HANDLER_AVAILABLE = True
except ImportError:
    ALERT_HANDLER_AVAILABLE = False
    print("⚠️  AlertHandler not available - intelligent alerting disabled")

try:
    from core.oui_manager import OUIManager
    OUI_MANAGER = OUIManager()
    OUI_AVAILABLE = True
    print("✅ OUI Manager loaded with vendor lookup")
except ImportError:
    OUI_AVAILABLE = False
    OUI_MANAGER = None
    print("⚠️  OUI Manager not available - vendor lookup disabled")

# =====================================================
#  CONFIGURATION
# =====================================================
DB_PATH = "/opt/netpet/db/grimoire.db"
API_PORT = 5055
API_HOST = "0.0.0.0"
API_KEY = os.getenv("NETPET_API_KEY", "netpet_ritual_key_2025")

TUNNEL_FILE = "/var/tmp/n8n_tunnel_url.txt"
N8N_CONTAINER = os.getenv("N8N_CONTAINER", "foundation")

app = Flask(__name__)
_QUEUE = SimpleQueue()

# =====================================================
#  AUTHENTICATION
# =====================================================
def require_api_key(f):
    """Decorator to require API key"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = request.headers.get("X-API-Key") or request.args.get("api_key")
        if api_key != API_KEY:
            return jsonify({"error": "Invalid API key"}), 401
        return f(*args, **kwargs)
    return decorated_function

# =====================================================
#  DATABASE HELPERS
# =====================================================
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def dict_from_row(row):
    return dict(zip(row.keys(), row))

# =====================================================
#  N8N TUNNEL DISCOVERY + RELAY HELPERS
# =====================================================
def discover_n8n_tunnel() -> Optional[str]:
    """
    Parse docker logs for current n8n tunnel + webhook path.
    Returns the full URL (e.g. https://soft-emu-82.hooks.n8n.cloud/webhook-test/netpet_heartbeat)
    """
    try:
        cmd = ["docker", "logs", N8N_CONTAINER, "--tail", "400"]
        logs = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=8)
        tunnel = None
        webhook = None

        for line in logs.splitlines():
            if "hooks.n8n.cloud" in line:
                m = re.search(r"https://[\w\-]+\.hooks\.n8n\.cloud/?", line)
                if m:
                    url = m.group(0).rstrip("/")
                    if not url.endswith(".clou"):
                        tunnel = url
            if "webhook" in line and ("http" not in line):
                # catch lines that show the webhook subpath
                m2 = re.search(r"/webhook[^\s\"']+", line)
                if m2:
                    webhook = m2.group(0).rstrip("/")

        if tunnel and webhook:
            return f"{tunnel}{webhook}"
        return tunnel
    except Exception:
        return None

def tunnel_watcher_daemon(interval: int = 60):
    """Background thread to keep /var/tmp/n8n_tunnel_url.txt updated."""
    while True:
        try:
            url = discover_n8n_tunnel()
            if url:
                with open(TUNNEL_FILE, "w") as f:
                    f.write(url)
        except Exception:
            pass
        time.sleep(interval)

threading.Thread(target=tunnel_watcher_daemon, daemon=True).start()

def get_current_tunnel() -> Optional[str]:
    try:
        with open(TUNNEL_FILE, "r") as f:
            return f.read().strip() or None
    except FileNotFoundError:
        return None

def enqueue_for_relay(path: str, payload: dict):
    _QUEUE.put((path, payload))

def relay_worker_once():
    if _QUEUE.empty():
        return
    tunnel = get_current_tunnel()
    if not tunnel:
        return
    import requests
    try:
        path, payload = _QUEUE.get_nowait()
    except Exception:
        return
    url = f"{tunnel.rstrip('/')}/{path.lstrip('/')}"
    try:
        r = requests.post(url, json=payload, timeout=10)
        if not (200 <= r.status_code < 300):
            _QUEUE.put((path, payload))
    except Exception:
        _QUEUE.put((path, payload))

def send_to_n8n(path: str, payload: dict) -> bool:
    """
    Send JSON payload to current n8n tunnel path (e.g. 'webhook/netpet_heartbeat').
    Returns True on success, False otherwise (and enqueues).
    """
    tunnel = get_current_tunnel()
    import requests
    if not tunnel:
        enqueue_for_relay(path, payload)
        return False
    url = f"{tunnel.rstrip('/')}/{path.lstrip('/')}"
    try:
        r = requests.post(url, json=payload, timeout=8)
        if 200 <= r.status_code < 300:
            return True
        enqueue_for_relay(path, payload)
        return False
    except Exception:
        enqueue_for_relay(path, payload)
        return False

def queued_flusher(interval: int = 30):
    while True:
        try:
            relay_worker_once()
        except Exception:
            pass
        time.sleep(interval)

threading.Thread(target=queued_flusher, daemon=True).start()

@app.route("/api/test/relay", methods=["POST"])
def _test_relay():
    payload = request.get_json() or {"ping": True, "ts": datetime.utcnow().isoformat()}
    ok = send_to_n8n("webhook/netpet_heartbeat", payload)
    return jsonify({"relayed": ok, "tunnel": get_current_tunnel(), "queued": _QUEUE.qsize()})

# =====================================================
#  HEARTBEAT ENDPOINT
# =====================================================
@app.route("/api/heartbeat", methods=["POST"])
@require_api_key
def heartbeat():
    """
    Receive heartbeat from Pi Zero or other nodes.
    Updates heartbeats table and forwards to n8n.
    """
    try:
        data = request.get_json()
        device_name = data.get("device", "unknown")
        ip_address = data.get("ip", "unknown")
        status = data.get("status", "online")
        timestamp = data.get("timestamp", datetime.utcnow().isoformat())

        conn = get_db()
        cursor = conn.cursor()

        # Upsert heartbeat
        cursor.execute(
            """
            INSERT INTO heartbeats (device_name, last_seen, ip_address, status)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(device_name) DO UPDATE SET
                last_seen = ?,
                ip_address = ?,
                status = ?
            """,
            (device_name, timestamp, ip_address, status, timestamp, ip_address, status),
        )

        conn.commit()
        conn.close()

        # Forward to n8n
        send_to_n8n("webhook/netpet_heartbeat", data)

        return jsonify({"status": "ok", "device": device_name, "timestamp": timestamp})

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =====================================================
#  SCAN INGESTION ENDPOINTS
# =====================================================
@app.route("/api/scan/ingest", methods=["POST"])
@require_api_key
def ingest_scan():
    """
    Ingest scan data from Pi Zero or Le Potato scanner.
    """
    try:
        data = request.get_json()
        source = data.get("source", "unknown")
        timestamp = data.get("timestamp", datetime.utcnow().isoformat())
        scans = data.get("scans", [])

        conn = get_db()
        cursor = conn.cursor()

        inserted = 0
        device_ids = []

        new_devices = []

        for scan in scans:
            mac = scan.get("mac", "").upper()
            ip = scan.get("ip", "")
            vendor = scan.get("vendor", "Unknown")
            hostname = scan.get("hostname", "unknown")
            oui = scan.get("oui", mac[:8] if len(mac) >= 8 else "")

            if not mac:
                continue

            # Check if device is new (devices table still has first_seen)
            cursor.execute("SELECT id, first_seen FROM devices WHERE UPPER(mac) = UPPER(?)", (mac,))
            existing = cursor.fetchone()

            is_new = False
            if existing:
                first_seen_str = existing[1].replace("Z", "+00:00") if existing[1] else None; first_seen = datetime.fromisoformat(first_seen_str).replace(tzinfo=None) if first_seen_str else datetime.now()
                is_new = (datetime.now().replace(tzinfo=None) - first_seen.replace(tzinfo=None)).total_seconds() < 300  # 5 min
            else:
                is_new = True

            # Store scan data as JSON
            scan_data = json.dumps({"ip": ip, "vendor": vendor, "hostname": hostname, "oui": oui})
            cursor.execute(
                """
                INSERT INTO sightings (mac, source, seen_at, data, protocol)
                VALUES (?, ?, ?, ?, ?)
                """,
                (mac, source, timestamp, scan_data, "WiFi"),
            )
            inserted += 1

            if is_new:
                new_devices.append(mac)

        conn.commit()
        conn.close()

        # Check for alerts on new devices
        alerts_sent = []
        if ALERT_HANDLER_AVAILABLE and new_devices:
            alert_handler = AlertHandler(DB_PATH)

            for mac in new_devices:
                alert_context = alert_handler.check_new_device(mac, location='home')

                if alert_context['should_alert']:
                    # Format and send alert via n8n
                    alert_message = alert_handler.format_alert_message(alert_context)
                    send_to_n8n("webhook/netpet_alert", {
                        "message": alert_message,
                        "severity": alert_context['severity'],
                        "device_mac": mac,
                        "context": alert_context
                    })
                    alerts_sent.append(mac)

        # Forward scan batch to n8n
        send_to_n8n("webhook/netpet_scan_ingest", {
            "source": source,
            "count": inserted,
            "new_devices": len(new_devices),
            "alerts_sent": len(alerts_sent)
        })

        return jsonify({
            "inserted": inserted,
            "new_devices": len(new_devices),
            "alerts_sent": len(alerts_sent),
            "status": "ok"
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =====================================================
#  SCAN TRIGGER ENDPOINT
# =====================================================
@app.route("/api/scan/trigger", methods=["POST"])
@require_api_key
def trigger_scan():
    """
    Trigger a scan on specified nodes.
    Supports: wifi, ble, or both.
    """
    try:
        data = request.get_json() or {}
        scan_type = data.get("scan_type", "wifi")  # wifi, ble, both
        nodes = data.get("nodes", None)  # which nodes to scan (None = all available)
        target_mac = data.get("target", None)  # optional: target specific device

        if not SCANNER_AVAILABLE:
            # Fallback to old behavior
            results = []
            for node in (nodes or ["lepotato"]):
                conn = get_db()
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT wifi_scan, ble_scan FROM protocol_capabilities WHERE node_name = ?",
                    (node,)
                )
                row = cursor.fetchone()
                conn.close()

                if not row:
                    results.append({"node": node, "status": "unknown_node"})
                    continue

                can_wifi = row[0]
                can_ble = row[1]

                if scan_type in ["wifi", "both"] and can_wifi:
                    results.append({"node": node, "scan_type": "wifi", "status": "triggered"})

                if scan_type in ["ble", "both"] and can_ble:
                    results.append({"node": node, "scan_type": "ble", "status": "triggered"})

            return jsonify({"status": "ok", "results": results})

        # Use ScannerManager for actual scanning
        manager = ScannerManager(DB_PATH)
        scan_results = manager.trigger_scan(scan_type, nodes, target_mac)

        # Forward to n8n
        send_to_n8n("webhook/netpet_scan_complete", scan_results)

        return jsonify({
            "status": "ok",
            "scan_type": scan_type,
            "timestamp": scan_results['timestamp'],
            "total_devices": scan_results['total_devices'],
            "wifi_devices": scan_results['wifi_devices'],
            "ble_devices": scan_results['ble_devices'],
            "nodes": scan_results['nodes']
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =====================================================
#  DB SYNC ENDPOINTS
# =====================================================
@app.route("/api/db/sync", methods=["GET", "POST"])
def db_sync():
    """
    Database sync endpoint (no auth for backward compatibility with Pi Zero)
    GET: Return changes since timestamp
    POST: Receive changes from node
    """
    try:
        if request.method == "GET":
            # Return changes since timestamp
            node = request.args.get("node", "unknown")
            since = request.args.get("since")

            conn = get_db()
            cursor = conn.cursor()

            changes = {
                'devices': [],
                'scans': [],
                'events': []
            }

            # Get device changes (NORMALIZED SCHEMA - use v_devices_full)
            if since:
                cursor.execute("SELECT * FROM v_devices_full WHERE last_seen > ?", (since,))
            else:
                cursor.execute("SELECT * FROM v_devices_full LIMIT 100")

            for row in cursor.fetchall():
                changes['devices'].append(dict(zip([col[0] for col in cursor.description], row)))

            # Get scan changes
            if since:
                cursor.execute("SELECT * FROM scans WHERE timestamp > ?", (since,))
            else:
                cursor.execute("SELECT * FROM scans LIMIT 100")

            for row in cursor.fetchall():
                changes['scans'].append(dict(zip([col[0] for col in cursor.description], row)))

            conn.close()

            return jsonify({
                'status': 'ok',
                'node': node,
                'since': since,
                'changes': changes
            })

        else:  # POST
            # Receive changes from node
            data = request.get_json()
            node = data.get('node', 'unknown')
            changes = data.get('changes', {})

            conn = get_db()
            cursor = conn.cursor()

            applied = 0

            # Apply device changes
            for device in changes.get('devices', []):
                cursor.execute("""
                    INSERT OR REPLACE INTO devices (
                        mac, ip, hostname, vendor, oui, classification,
                        first_seen, last_seen, times_seen
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    device.get('mac'), device.get('ip'), device.get('hostname'),
                    device.get('vendor'), device.get('oui'), device.get('classification'),
                    device.get('first_seen'), device.get('last_seen'), device.get('times_seen', 1)
                ))
                applied += 1

            # Apply scan changes
            for scan in changes.get('scans', []):
                cursor.execute("""
                    INSERT OR IGNORE INTO scans (
                        mac, ip, vendor, hostname, oui, source, timestamp
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    scan.get('mac'), scan.get('ip'), scan.get('vendor'),
                    scan.get('hostname'), scan.get('oui'), scan.get('source'), scan.get('timestamp')
                ))
                applied += 1

            conn.commit()
            conn.close()

            # Update sync metadata
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO sync_metadata (node_name, last_sync, status)
                VALUES (?, ?, 'success')
            """, (node, datetime.now().isoformat()))
            conn.commit()
            conn.close()

            return jsonify({
                'status': 'ok',
                'node': node,
                'applied': applied
            })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =====================================================
#  AI ASSISTANT ENDPOINTS
# =====================================================
@app.route("/api/ai/response", methods=["POST"])
def ai_response():
    """
    Receive AI response from n8n workflow
    This endpoint is called by n8n after processing AI request
    """
    try:
        data = request.get_json()
        response_text = data.get("response", "")
        model = data.get("model")
        tokens = data.get("tokens")

        # Log the response (optional)
        print(f"[AI Response] Model: {model}, Tokens: {tokens}")

        return jsonify({
            "status": "ok",
            "received": True
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/ai/webhook", methods=["POST"])
@require_api_key
def ai_webhook():
    """
    AI webhook endpoint for n8n to call
    Forwards requests to AI assistant
    """
    try:
        data = request.get_json()
        command = data.get("command", "chat")
        message = data.get("message", "")

        # This is a passthrough endpoint
        # The actual AI processing happens in n8n
        return jsonify({
            "status": "ok",
            "command": command,
            "message": message
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =====================================================
#  LEGACY ENDPOINTS (from listener.py)
# =====================================================
@app.route("/log_issue", methods=["POST"])
def log_issue():
    """Log system issue via shell script (legacy endpoint, no auth for backward compat)"""
    data = request.get_json()

    timestamp = data.get('timestamp', datetime.utcnow().isoformat())
    device = data.get('device', 'unknown')
    severity = data.get('severity', 'info')
    issues = json.dumps(data.get('issues', []))
    diagnostics = json.dumps(data.get('diagnostics', {}))

    cmd = [
        "/opt/netpet/events/log_issue.sh",
        timestamp, device, severity, issues, diagnostics
    ]

    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=30)
        return jsonify({"status": "logged", "output": result.stdout}), 200
    except subprocess.CalledProcessError as e:
        return jsonify({"error": str(e), "stderr": e.stderr}), 500
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Log script timed out"}), 500

@app.route("/repair", methods=["POST"])
def repair():
    """Trigger auto-repair via shell script (legacy endpoint, no auth for backward compat)"""
    data = request.get_json()
    repair_type = data.get('repair_type', 'general')

    cmd = ["/opt/netpet/rules/auto_repair.sh", repair_type]

    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=60)
        return jsonify({
            "status": "repaired",
            "repair_type": repair_type,
            "output": result.stdout
        }), 200
    except subprocess.CalledProcessError as e:
        return jsonify({
            "status": "failed",
            "repair_type": repair_type,
            "error": str(e),
            "stderr": e.stderr
        }), 500
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Repair script timed out"}), 500

@app.route("/api/devices/upsert", methods=["POST"])
def upsert_device():
    """Update or insert device (legacy endpoint, no auth for backward compat)"""
    data = request.get_json()

    mac = data.get('mac')
    ip = data.get('ip')
    vendor = data.get('vendor')

    if not mac:
        return jsonify({"error": "MAC address required"}), 400

    # Do OUI lookup if vendor is missing or generic
    if OUI_AVAILABLE and (not vendor or vendor in ['Unknown', 'unknown', '', 'None']):
        oui_vendor = OUI_MANAGER.lookup(mac)
        if oui_vendor:
            vendor = oui_vendor
            print(f"🔍 OUI lookup: {mac} → {vendor}")

    conn = get_db()
    cursor = conn.cursor()

    try:
        # Check if exists (NORMALIZED SCHEMA)
        cursor.execute('SELECT id, scan_count FROM devices WHERE UPPER(mac) = UPPER(?)', (mac,))
        existing = cursor.fetchone()

        if existing:
            device_id = existing[0]
            cursor.execute('''
                UPDATE devices
                SET ip=?, vendor=?, last_seen=CURRENT_TIMESTAMP, scan_count=scan_count+1
                WHERE id=?
            ''', (ip, vendor, device_id))
            is_new = False
        else:
            # Generate UID
            uid = mac.replace(':', '')[-4:].upper()
            cursor.execute('''
                INSERT INTO devices (mac, ip, vendor, uid, first_seen, last_seen, scan_count)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 1)
            ''', (mac, ip, vendor, uid))
            device_id = cursor.lastrowid

            # Initialize normalized tables (is_locked defaults to 0)
            cursor.execute('INSERT INTO device_classifications (device_id, is_locked) VALUES (?, 0)', (device_id,))
            cursor.execute('INSERT INTO device_details (device_id) VALUES (?)', (device_id,))
            cursor.execute('INSERT INTO device_trust (device_id) VALUES (?)', (device_id,))
            cursor.execute('INSERT INTO device_game_stats (device_id) VALUES (?)', (device_id,))
            is_new = True

        conn.commit()

        return jsonify({
            'success': True,
            'isNew': is_new,
            'mac': mac,
            'vendor': vendor
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# =====================================================
#  AI QUERY ENDPOINTS (for n8n)
# =====================================================
@app.route("/api/query/device_history", methods=["POST"])
@require_api_key
def query_device_history():
    """Get device investigation history for AI"""
    data = request.get_json()
    uid = data.get('uid')
    limit = data.get('limit', 10)

    if not uid:
        return jsonify({"error": "Device UID required"}), 400

    conn = get_db()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            SELECT i.*, d.mac, d.vendor, d.classification
            FROM investigations i
            JOIN devices d ON i.device_id = d.id
            WHERE d.uid = ?
            ORDER BY i.created_at DESC
            LIMIT ?
        """, (uid, limit))

        results = [dict(row) for row in cursor.fetchall()]
        return jsonify({'success': True, 'data': results})

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

@app.route("/api/query/recent_journal", methods=["POST"])
@require_api_key
def query_recent_journal():
    """Get recent journal entries for AI context"""
    data = request.get_json()
    days = data.get('days', 7)
    project = data.get('project', None)

    conn = get_db()
    cursor = conn.cursor()

    try:
        if project:
            cursor.execute("""
                SELECT * FROM journal_entries
                WHERE created_at >= datetime('now', '-' || ? || ' days')
                AND project = ?
                ORDER BY created_at DESC
            """, (days, project))
        else:
            cursor.execute("""
                SELECT * FROM journal_entries
                WHERE created_at >= datetime('now', '-' || ? || ' days')
                ORDER BY created_at DESC
            """, (days,))

        results = [dict(row) for row in cursor.fetchall()]
        return jsonify({'success': True, 'data': results})

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

@app.route("/api/query/device_intel", methods=["POST"])
@require_api_key
def query_device_intel():
    """Get comprehensive device intelligence for AI"""
    data = request.get_json()
    uid = data.get('uid')

    if not uid:
        return jsonify({"error": "Device UID required"}), 400

    conn = get_db()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            SELECT
                d.*,
                COUNT(DISTINCT ds.id) as total_sightings,
                MAX(ds.last_seen) as last_seen,
                MIN(ds.first_seen) as first_seen,
                COUNT(DISTINCT i.id) as investigation_count
            FROM v_devices_full d
            LEFT JOIN device_sightings ds ON d.id = ds.device_id
            LEFT JOIN investigations i ON d.id = i.device_id
            WHERE d.uid = ?
            GROUP BY d.id
        """, (uid,))

        result = cursor.fetchone()

        if result:
            return jsonify({'success': True, 'data': dict(result)})
        else:
            return jsonify({'success': False, 'error': 'Device not found'}), 404

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

@app.route("/api/query/todos", methods=["POST"])
@require_api_key
def query_todos():
    """Get pending TODO items for AI"""
    data = request.get_json()
    status = data.get('status', 'pending')
    limit = data.get('limit', 10)

    conn = get_db()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            SELECT * FROM journal_entries
            WHERE entry_type = 'task'
            AND status = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (status, limit))

        results = [dict(row) for row in cursor.fetchall()]
        return jsonify({'success': True, 'data': results})

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()

# =====================================================
#  HEALTH CHECK
# =====================================================
@app.route("/", methods=["GET"])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "ok",
        "service": "NetPet Foundation API",
        "version": "2.0",
        "timestamp": datetime.utcnow().isoformat()
    }), 200

# =====================================================
#  STARTUP
# =====================================================
# =====================================================
#  HECKSEC SYNC ENDPOINTS
# =====================================================
@app.route("/api/sync/accounts", methods=["POST"])
def sync_hecksec_accounts():
    """
    Receive account metadata from HeckSec vault.
    Only syncs metadata - NO SECRETS are transmitted.
    """
    try:
        data = request.get_json()
        source = data.get('source', 'hecksec')
        accounts = data.get('accounts', [])
        sync_time = data.get('sync_time')
        
        if not accounts:
            return jsonify({'status': 'ok', 'synced': 0, 'updated': 0})
        
        conn = get_db()
        cursor = conn.cursor()
        
        synced = 0
        updated = 0
        
        for acct in accounts:
            service = acct.get('service', '')
            if not service:
                continue
            
            # Check if account exists
            cursor.execute(
                "SELECT id FROM accounts WHERE service = ? AND (username = ? OR email = ?)",
                (service, acct.get('username'), acct.get('email'))
            )
            existing = cursor.fetchone()
            
            if existing:
                # Update existing
                cursor.execute("""
                    UPDATE accounts SET
                        has_password = ?,
                        has_totp = ?,
                        service_category = COALESCE(?, service_category),
                        tags = COALESCE(?, tags),
                        vault_entry_id = ?,
                        updated_at = ?
                    WHERE id = ?
                """, (
                    acct.get('has_password', 0),
                    acct.get('has_totp', 0),
                    acct.get('category'),
                    json.dumps(acct.get('tags', [])) if acct.get('tags') else None,
                    acct.get('vault_entry_id'),
                    sync_time,
                    existing[0]
                ))
                updated += 1
            else:
                # Create new
                import uuid
                account_id = f"acc_{uuid.uuid4().hex[:12]}"
                cursor.execute("""
                    INSERT INTO accounts (
                        id, profile_id, service, username, email,
                        service_category, has_password, has_totp,
                        tags, vault_entry_id, created_at, updated_at
                    ) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    account_id,
                    service,
                    acct.get('username'),
                    acct.get('email'),
                    acct.get('category'),
                    acct.get('has_password', 0),
                    acct.get('has_totp', 0),
                    json.dumps(acct.get('tags', [])) if acct.get('tags') else None,
                    acct.get('vault_entry_id'),
                    sync_time,
                    sync_time
                ))
                synced += 1
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'status': 'ok',
            'synced': synced,
            'updated': updated,
            'source': source
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route("/api/site-knowledge/<domain>", methods=["GET"])
def get_site_knowledge(domain):
    """Get site knowledge for a domain"""
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM site_knowledge WHERE domain = ?", (domain,))
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return jsonify(dict_from_row(row))
        else:
            return jsonify({'error': 'Not found'}), 404
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route("/health", methods=["GET"])
def health_check():
    """Simple health check for HeckSec sync"""
    return jsonify({'status': 'ok', 'service': 'netpet'})


if __name__ == "__main__":
    print(f"🚀 NetPet Foundation API starting on {API_HOST}:{API_PORT}")
    print(f"📊 Database: {DB_PATH}")
    print(f"🔑 API Key: {API_KEY[:10]}...")
    print(f"🔗 n8n Tunnel: {get_current_tunnel() or 'Not discovered yet'}")
    print(f"\n📋 Available Endpoints:")
    print(f"  • POST /api/heartbeat - Device heartbeat")
    print(f"  • POST /api/scan/ingest - Scan data ingestion")
    print(f"  • POST /api/scan/trigger - Trigger scans")
    print(f"  • GET/POST /api/db/sync - Database sync")
    print(f"  • POST /api/ai/response - AI response handler")
    print(f"  • POST /api/ai/webhook - AI webhook")
    print(f"  • POST /api/query/device_history - Device history (AI)")
    print(f"  • POST /api/query/recent_journal - Journal entries (AI)")
    print(f"  • POST /api/query/device_intel - Device intelligence (AI)")
    print(f"  • POST /api/query/todos - TODO items (AI)")
    print(f"  • POST /log_issue - Log system issue (legacy)")
    print(f"  • POST /repair - Auto-repair (legacy)")
    print(f"  • POST /api/devices/upsert - Device upsert (legacy)")
    print(f"  • GET / - Health check")
    print(f"\n✅ Ready to serve!")
    app.run(host=API_HOST, port=API_PORT, debug=False)
