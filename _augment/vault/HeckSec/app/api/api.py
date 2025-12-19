#!/usr/bin/env python3
"""
HeckSec API Server
Lightweight Flask API for vault logging and database queries
"""

import os
import sys
import sqlite3
import json
from datetime import datetime
from pathlib import Path
from flask import Flask, request, jsonify
from flask_cors import CORS

# =====================================================
#  CONFIGURATION
# =====================================================

# Get USB root directory
API_DIR = Path(__file__).parent
USB_ROOT = API_DIR.parent.parent
DB_PATH = USB_ROOT / "data" / "hecksec.db"

# Use PORT environment variable or default to 5001 (5000 is used by macOS Control Center)
API_PORT = int(os.environ.get('PORT', 5001))
API_HOST = "127.0.0.1"

app = Flask(__name__)
CORS(app)  # Enable CORS for web vault

# =====================================================
#  DATABASE HELPERS
# =====================================================

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def query_db(query, args=(), one=False):
    """Execute a query and return results"""
    conn = get_db()
    cur = conn.execute(query, args)
    rv = cur.fetchall()
    conn.close()
    return (rv[0] if rv else None) if one else rv

def execute_db(query, args=()):
    """Execute an INSERT/UPDATE/DELETE query"""
    conn = get_db()
    cur = conn.execute(query, args)
    conn.commit()
    rowcount = cur.rowcount
    conn.close()
    return rowcount

# =====================================================
#  API ROUTES
# =====================================================

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "ok",
        "service": "hecksec-api",
        "version": "1.0",
        "database": str(DB_PATH),
        "timestamp": datetime.utcnow().isoformat()
    })

@app.route('/api/vault/log', methods=['POST'])
def log_vault_event():
    """Log a vault event to the database"""
    try:
        data = request.json
        
        event_type = data.get('event_type')
        entry_id = data.get('entry_id')
        entry_label = data.get('entry_label')
        origin = data.get('origin', '')
        device_id = data.get('device_id')
        metadata = json.dumps(data.get('metadata', {}))
        
        if not event_type or not entry_id:
            return jsonify({"error": "event_type and entry_id are required"}), 400
        
        execute_db("""
            INSERT INTO vault_events (
                event_type, entry_id, entry_label, origin, device_id, metadata
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (event_type, entry_id, entry_label, origin, device_id, metadata))
        
        return jsonify({
            "ok": True,
            "message": "Vault event logged"
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/devices', methods=['GET'])
def get_devices():
    """Get all registered devices"""
    try:
        devices = query_db("SELECT * FROM devices ORDER BY last_seen DESC")
        
        return jsonify({
            "ok": True,
            "devices": [dict(d) for d in devices]
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/devices/<device_id>', methods=['GET'])
def get_device(device_id):
    """Get specific device"""
    try:
        device = query_db("SELECT * FROM devices WHERE id = ?", [device_id], one=True)
        
        if not device:
            return jsonify({"error": "Device not found"}), 404
        
        return jsonify({
            "ok": True,
            "device": dict(device)
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/projects', methods=['GET'])
def get_projects():
    """Get all projects"""
    try:
        device_id = request.args.get('device_id')
        
        if device_id:
            projects = query_db(
                "SELECT * FROM projects WHERE device_id = ? ORDER BY updated_at DESC",
                [device_id]
            )
        else:
            projects = query_db("SELECT * FROM projects ORDER BY updated_at DESC")
        
        return jsonify({
            "ok": True,
            "projects": [dict(p) for p in projects]
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/journal', methods=['GET'])
def get_journal_entries():
    """Get journal entries"""
    try:
        limit = request.args.get('limit', 20, type=int)
        device_id = request.args.get('device_id')
        project_id = request.args.get('project_id')
        
        query = "SELECT * FROM journal_entries WHERE 1=1"
        params = []
        
        if device_id:
            query += " AND device_id = ?"
            params.append(device_id)
        
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        
        query += " ORDER BY entry_date DESC, created_at DESC LIMIT ?"
        params.append(limit)
        
        entries = query_db(query, params)
        
        return jsonify({
            "ok": True,
            "entries": [dict(e) for e in entries]
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/journal', methods=['POST'])
def create_journal_entry():
    """Create a new journal entry"""
    try:
        data = request.json
        
        import uuid
        entry_id = str(uuid.uuid4())
        entry_date = data.get('entry_date', datetime.now().strftime('%Y-%m-%d'))
        project_id = data.get('project_id')
        device_id = data.get('device_id')
        entry_type = data.get('entry_type', 'manual')
        title = data.get('title')
        content = data.get('content', '')
        tags = json.dumps(data.get('tags', []))
        vault_references = json.dumps(data.get('vault_references', []))
        metadata = json.dumps(data.get('metadata', {}))
        
        if not title:
            return jsonify({"error": "title is required"}), 400
        
        execute_db("""
            INSERT INTO journal_entries (
                id, entry_date, project_id, device_id, entry_type,
                title, content, tags, vault_references, metadata
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (entry_id, entry_date, project_id, device_id, entry_type,
              title, content, tags, vault_references, metadata))
        
        return jsonify({
            "ok": True,
            "entry_id": entry_id,
            "message": "Journal entry created"
        }), 201
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/context', methods=['GET'])
def get_ai_context():
    """Get AI context items"""
    try:
        context_type = request.args.get('type')
        project_id = request.args.get('project_id')
        
        query = "SELECT * FROM ai_context WHERE 1=1"
        params = []
        
        if context_type:
            query += " AND context_type = ?"
            params.append(context_type)
        
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        
        query += " ORDER BY priority DESC, created_at DESC"
        
        items = query_db(query, params)
        
        return jsonify({
            "ok": True,
            "items": [dict(i) for i in items]
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/schemas', methods=['GET'])
def get_schemas():
    """Get database schemas"""
    try:
        project_id = request.args.get('project_id')
        
        if project_id:
            schemas = query_db(
                "SELECT * FROM schemas WHERE project_id = ?",
                [project_id]
            )
        else:
            schemas = query_db("SELECT * FROM schemas")
        
        return jsonify({
            "ok": True,
            "schemas": [dict(s) for s in schemas]
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get system statistics"""
    try:
        stats = {
            "devices": query_db("SELECT COUNT(*) as count FROM devices", one=True)['count'],
            "projects": query_db("SELECT COUNT(*) as count FROM projects", one=True)['count'],
            "journal_entries": query_db("SELECT COUNT(*) as count FROM journal_entries", one=True)['count'],
            "vault_events": query_db("SELECT COUNT(*) as count FROM vault_events", one=True)['count'],
            "ai_context_items": query_db("SELECT COUNT(*) as count FROM ai_context", one=True)['count'],
            "schemas": query_db("SELECT COUNT(*) as count FROM schemas", one=True)['count']
        }
        
        return jsonify({
            "ok": True,
            "stats": stats
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =====================================================
#  MAIN
# =====================================================

if __name__ == '__main__':
    print("=" * 60)
    print("HeckSec API Server")
    print("=" * 60)
    print(f"Database: {DB_PATH}")
    print(f"Listening on: http://{API_HOST}:{API_PORT}")
    print("=" * 60)
    print()
    
    app.run(host=API_HOST, port=API_PORT, debug=False)

