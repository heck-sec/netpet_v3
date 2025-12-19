#!/usr/bin/env python3
"""
NetPet MCP Server v2 - Optimal Augment Integration
Protocol Version: 2025-06-18 (Streamable HTTP)
Runs on Potato, provides full NetPet access to AI agents
"""
import json
import sqlite3
import asyncio
import logging
import os
import uuid
import subprocess
from datetime import datetime
from aiohttp import web
import aiohttp  # noqa: F401 - used in call_opsec_api

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('netpet-mcp')

# Configuration
DB_PATH = '/opt/netpet/db/grimoire.db'
NETPET_ROOT = '/opt/netpet'
DATA_PATH = f'{NETPET_ROOT}/data'
SCRIPTS_PATH = f'{NETPET_ROOT}/scripts'
N8N_WEBHOOK = 'http://localhost:5678/webhook/netpet_mcp'
MCP_PORT = 5060
PROTOCOL_VERSION = '2025-06-18'

# Session management
sessions = {}  # session_id -> {created, last_access, client_info}

# System Instructions for AI agents
SYSTEM_INSTRUCTIONS = """
NETPET MCP SERVER - AI AGENT RULES

IDENTITY:
- NetPet is a privacy-focused home network security toolkit
- Running on Le Potato (ARM) + Pi Zero fleet
- User is migrating away from Google/Apple surveillance
- This is the "last password you'll ever remember" vision

SECURITY RULES:
- Never expose passwords in user-facing responses
- SSH creds are for YOUR use only, not to share
- Always use parameterized queries
- Prefer local/offline solutions over cloud

DEVICE HANDLING:
- Use 4-char UIDs (last 4 of MAC), not full addresses
- 'unknown' classification should NEVER overwrite real data
- Containers (34 of them) are hidden by default
- Personal devices = NetPet fleet members (Potato, Pi, Flipper, Bruce)

OUTPUT FORMAT:
- Plain text only, NO markdown (Telegram can't render it)
- Use emoji sparingly for visual separation
- Use dashes (-) for lists, not bullets
- Keep responses concise and scannable

MYSTICAL INTEGRATION:
- Oracle AI embraces esoteric wisdom alongside technical analysis
- Moon phases, planetary hours, zodiac are valid context
- Weave mystical insights naturally when relevant

PRIVACY STANCE:
- User values privacy liberation over convenience
- Self-hosted > cloud services always
- Tailscale for secure remote access
- Pi-hole for DNS filtering
"""

# MCP Tool definitions - Comprehensive NetPet Access
TOOLS = [
    # === SSH & System Access ===
    {
        "name": "get_ssh_credentials",
        "description": "Get SSH credentials for NetPet devices. Returns host IPs (Tailscale + local), usernames, passwords for Potato and Pi Zero.",
        "inputSchema": {"type": "object", "properties": {}, "required": []}
    },
    {
        "name": "run_command",
        "description": "Execute a shell command on Potato. Use for system tasks, service management, file operations. Returns stdout/stderr.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute"},
                "timeout": {"type": "integer", "description": "Timeout in seconds", "default": 30}
            },
            "required": ["command"]
        }
    },
    # === Device Registry ===
    {
        "name": "get_devices",
        "description": "List devices from NetPet registry. Returns UID, MAC, IP, vendor, type, name, trust level, last seen time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max devices to return (default 20)", "default": 20},
                "filter": {"type": "string", "description": "Filter: 'online', 'offline', 'unknown', 'trusted', or device type", "default": "all"}
            }
        }
    },
    {
        "name": "get_device_info",
        "description": "Get detailed info for a specific device by UID, MAC, or name. Returns full device profile with all signals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "identifier": {"type": "string", "description": "Device UID (4-char), MAC address, or custom name"}
            },
            "required": ["identifier"]
        }
    },
    # === Network Registry ===
    {
        "name": "get_networks",
        "description": "List WiFi networks from NetPet registry. Returns SSID, BSSID, signal, encryption, channel, last seen.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max networks to return", "default": 20}
            }
        }
    },
    # === Database Access ===
    {
        "name": "query_database",
        "description": "Run read-only SQL query on grimoire.db. Use for custom queries. Only SELECT allowed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "SQL SELECT query"}
            },
            "required": ["query"]
        }
    },
    {
        "name": "get_schema",
        "description": "Get database schema. Returns all tables with columns, types, and relationships.",
        "inputSchema": {"type": "object", "properties": {}}
    },
    # === File System Access ===
    {
        "name": "read_file",
        "description": "Read contents of a file from NetPet directories (/opt/netpet/). Returns file content as text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to /opt/netpet/ or absolute path"}
            },
            "required": ["path"]
        }
    },
    {
        "name": "list_directory",
        "description": "List files in a NetPet directory. Returns filenames, sizes, modification times.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path relative to /opt/netpet/ or absolute", "default": "/opt/netpet"}
            }
        }
    },
    {
        "name": "write_file",
        "description": "Write content to a file in NetPet directories. Creates parent dirs if needed. Use carefully.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to /opt/netpet/ or absolute"},
                "content": {"type": "string", "description": "Content to write"}
            },
            "required": ["path", "content"]
        }
    },
    # === Context & Intelligence ===
    {
        "name": "get_context",
        "description": "Get full NetPet system context: device counts, recent activity, network status, service health. Use at start of conversation.",
        "inputSchema": {"type": "object", "properties": {}}
    },
    {
        "name": "get_signatures",
        "description": "Get device/network signatures for classification. Returns category tree, surveillance signatures, vendor mappings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "description": "Signature type: 'category_tree', 'surveillance', 'device', 'all'", "default": "all"}
            }
        }
    },
    # === Credential Management (Safe) ===
    {
        "name": "list_credentials",
        "description": "List credential references (safe - no passwords exposed). Returns refs like CRED_gmail_001 for use with create_cred_token.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile_id": {"type": "integer", "description": "Optional profile ID to filter"}
            }
        }
    },
    {
        "name": "create_cred_token",
        "description": "Create one-time token for credential access. Token expires in 5 minutes. For automation use only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cred_ref": {"type": "string", "description": "Credential reference like CRED_gmail_001"}
            },
            "required": ["cred_ref"]
        }
    },
    # === OpSec Browser Tools ===
    {
        "name": "browser_screenshot",
        "description": "Take screenshot of URL via OpSec browser worker. Optional Tor routing for anonymity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL to screenshot"},
                "use_tor": {"type": "boolean", "description": "Route through Tor network", "default": False}
            },
            "required": ["url"]
        }
    },
    {
        "name": "browser_navigate",
        "description": "Navigate to URL and get page info (title, status, headers). Optional Tor routing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL to navigate"},
                "use_tor": {"type": "boolean", "description": "Route through Tor network", "default": False}
            },
            "required": ["url"]
        }
    },
    {
        "name": "check_tor",
        "description": "Verify Tor connection status and get current exit IP address.",
        "inputSchema": {"type": "object", "properties": {}}
    },
    # === Service Management ===
    {
        "name": "get_services",
        "description": "Get status of all NetPet services (telegram-bot, mcp, monitor, etc). Returns running/stopped state.",
        "inputSchema": {"type": "object", "properties": {}}
    }
]

OPSEC_SERVICE = 'http://127.0.0.1:5070'

def get_db():
    return sqlite3.connect(DB_PATH)

async def call_opsec_api(method: str, path: str, data: dict = None) -> str:
    """Call the OpSec service API"""
    import aiohttp
    url = f"{OPSEC_SERVICE}{path}"
    try:
        async with aiohttp.ClientSession() as session:
            if method == 'GET':
                async with session.get(url, params=data) as resp:
                    result = await resp.json()
            else:
                async with session.post(url, json=data) as resp:
                    result = await resp.json()
            return json.dumps(result, indent=2)
    except aiohttp.ClientError as e:
        return json.dumps({"error": f"OpSec service unavailable: {e}"})

async def execute_tool(name: str, args: dict) -> str:
    """Execute a tool and return result"""
    try:
        # === SSH & System Access ===
        if name == "get_ssh_credentials":
            return json.dumps({
                "devices": [
                    {"name": "Potato (Le Potato)", "host": "100.72.32.3", "local": "192.168.1.199", "user": "root", "password": "0pH@n1m"},
                    {"name": "Scout (Le Potato)", "host": "100.124.57.29", "local": "192.168.1.201", "user": "root", "password": "0pH@n1m"},
                    {"name": "Pi Zero", "host": "100.117.227.81", "local": "192.168.1.83", "user": "phenomenaut", "password": "0pH@n1m"}
                ],
                "note": "Use Tailscale IPs (100.x) when remote, local IPs (192.168.x) when on home network"
            }, indent=2)

        elif name == "run_command":
            cmd = args.get('command', '')
            timeout = args.get('timeout', 30)
            if not cmd:
                return json.dumps({"error": "Missing command"})
            # Security: block dangerous commands
            dangerous = ['rm -rf /', 'mkfs', 'dd if=', ':(){', 'chmod -R 777 /']
            if any(d in cmd for d in dangerous):
                return json.dumps({"error": "Dangerous command blocked"})
            try:
                result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
                return json.dumps({
                    "stdout": result.stdout[:4000],
                    "stderr": result.stderr[:1000],
                    "returncode": result.returncode
                }, indent=2)
            except subprocess.TimeoutExpired:
                return json.dumps({"error": f"Command timed out after {timeout}s"})

        # === Device Registry ===
        elif name == "get_devices":
            limit = args.get('limit', 20)
            filter_type = args.get('filter', 'all')
            conn = get_db()
            cursor = conn.cursor()

            # Use device_details for custom_name (not device_classifications)
            base_query = """
                SELECT d.uid, d.mac, d.ip, d.vendor, d.last_seen, d.protocol,
                       dc.device_type, dd.custom_name, dt.trust_level
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN device_details dd ON d.id = dd.device_id
                LEFT JOIN device_trust dt ON d.id = dt.device_id
            """
            if filter_type == 'online':
                base_query += " WHERE d.last_seen > datetime('now', '-5 minutes')"
            elif filter_type == 'trusted':
                base_query += " WHERE dt.trust_level IN ('personal', 'trusted', 'friend')"
            elif filter_type == 'unknown':
                base_query += " WHERE dc.device_type IS NULL OR dc.device_type = 'unknown'"
            elif filter_type != 'all':
                base_query += f" WHERE dc.device_type = '{filter_type}'"

            cursor.execute(base_query + " ORDER BY d.last_seen DESC LIMIT ?", (limit,))
            devices = [{"uid": r[0], "mac": r[1], "ip": r[2], "vendor": r[3], "last_seen": r[4],
                       "protocol": r[5], "type": r[6], "name": r[7], "trust": r[8]}
                      for r in cursor.fetchall()]
            conn.close()
            return json.dumps({"devices": devices, "count": len(devices), "filter": filter_type}, indent=2)

        elif name == "get_device_info":
            identifier = args.get('identifier', '').strip()
            if not identifier:
                return json.dumps({"error": "Missing identifier"})
            conn = get_db()
            cursor = conn.cursor()
            # Search by UID, MAC, or name (custom_name is in device_details)
            cursor.execute("""
                SELECT d.*, dc.device_type, dd.custom_name, dc.confidence, dt.trust_level
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN device_details dd ON d.id = dd.device_id
                LEFT JOIN device_trust dt ON d.id = dt.device_id
                WHERE d.uid = ? OR d.mac LIKE ? OR dd.custom_name LIKE ?
                LIMIT 1
            """, (identifier.upper(), f"%{identifier}%", f"%{identifier}%"))
            row = cursor.fetchone()
            conn.close()
            if not row:
                return json.dumps({"error": f"Device not found: {identifier}"})
            cols = [d[0] for d in cursor.description]
            return json.dumps(dict(zip(cols, row)), indent=2)

        # === Network Registry ===
        elif name == "get_networks":
            limit = args.get('limit', 20)
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("""SELECT ssid, bssid, signal_strength, encryption, channel, last_seen
                             FROM networks ORDER BY last_seen DESC LIMIT ?""", (limit,))
            networks = [{"ssid": r[0], "bssid": r[1], "signal": r[2], "security": r[3],
                        "channel": r[4], "last_seen": r[5]} for r in cursor.fetchall()]
            conn.close()
            return json.dumps({"networks": networks, "count": len(networks)}, indent=2)

        # === Database Access ===
        elif name == "query_database":
            query = args.get('query', '').strip()
            if not query.upper().startswith('SELECT'):
                return json.dumps({"error": "Only SELECT queries allowed"})
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute(query)
            cols = [d[0] for d in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
            conn.close()
            return json.dumps({"columns": cols, "rows": rows[:100], "count": len(rows)}, indent=2)

        elif name == "get_schema":
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            tables = [r[0] for r in cursor.fetchall()]
            schema = {}
            for table in tables:
                cursor.execute(f"PRAGMA table_info({table})")
                schema[table] = [{"name": r[1], "type": r[2], "nullable": not r[3], "pk": r[5]}
                                for r in cursor.fetchall()]
            conn.close()
            return json.dumps({"tables": schema}, indent=2)

        # === File System Access ===
        elif name == "read_file":
            path = args.get('path', '')
            if not path:
                return json.dumps({"error": "Missing path"})
            # Resolve relative paths
            if not path.startswith('/'):
                path = f"{NETPET_ROOT}/{path}"
            # Security: only allow NetPet directories
            if not path.startswith(('/opt/netpet', '/tmp')):
                return json.dumps({"error": "Access denied - only /opt/netpet paths allowed"})
            try:
                with open(path, 'r') as f:
                    content = f.read()
                return json.dumps({"path": path, "content": content[:50000], "truncated": len(content) > 50000}, indent=2)
            except FileNotFoundError:
                return json.dumps({"error": f"File not found: {path}"})
            except Exception as e:
                return json.dumps({"error": str(e)})

        elif name == "list_directory":
            path = args.get('path', NETPET_ROOT)
            if not path.startswith('/'):
                path = f"{NETPET_ROOT}/{path}"
            if not path.startswith(('/opt/netpet', '/tmp')):
                return json.dumps({"error": "Access denied - only /opt/netpet paths allowed"})
            try:
                entries = []
                for entry in os.scandir(path):
                    stat = entry.stat()
                    entries.append({
                        "name": entry.name,
                        "type": "dir" if entry.is_dir() else "file",
                        "size": stat.st_size if entry.is_file() else None,
                        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
                    })
                return json.dumps({"path": path, "entries": entries}, indent=2)
            except FileNotFoundError:
                return json.dumps({"error": f"Directory not found: {path}"})

        elif name == "write_file":
            path = args.get('path', '')
            content = args.get('content', '')
            if not path:
                return json.dumps({"error": "Missing path"})
            if not path.startswith('/'):
                path = f"{NETPET_ROOT}/{path}"
            if not path.startswith(('/opt/netpet', '/tmp')):
                return json.dumps({"error": "Access denied - only /opt/netpet paths allowed"})
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'w') as f:
                    f.write(content)
                return json.dumps({"success": True, "path": path, "bytes_written": len(content)}, indent=2)
            except Exception as e:
                return json.dumps({"error": str(e)})

        # === Context & Intelligence ===
        elif name == "get_context":
            conn = get_db()
            cursor = conn.cursor()
            # Get counts
            cursor.execute("SELECT COUNT(*) FROM devices")
            device_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM networks")
            network_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM devices WHERE last_seen > datetime('now', '-5 minutes')")
            online_count = cursor.fetchone()[0]
            # Get recent devices (custom_name is in device_details)
            cursor.execute("""
                SELECT d.uid, d.mac, d.ip, dc.device_type, dd.custom_name, d.last_seen
                FROM devices d
                LEFT JOIN device_classifications dc ON d.id = dc.device_id
                LEFT JOIN device_details dd ON d.id = dd.device_id
                ORDER BY d.last_seen DESC LIMIT 5
            """)
            recent = cursor.fetchall()
            conn.close()
            return json.dumps({
                "system": "NetPet Security Toolkit v2",
                "protocol_version": PROTOCOL_VERSION,
                "stats": {
                    "devices_total": device_count,
                    "devices_online": online_count,
                    "networks_known": network_count
                },
                "recent_devices": [{"uid": r[0], "mac": r[1], "ip": r[2], "type": r[3], "name": r[4], "seen": r[5]} for r in recent],
                "ssh": {
                    "potato": {"user": "root", "ip": "100.72.32.3", "local": "192.168.1.199"},
                    "scout": {"user": "root", "ip": "100.124.57.29", "local": "192.168.1.201"},
                    "pizero": {"user": "phenomenaut", "ip": "100.117.227.81", "local": "192.168.1.83"}
                },
                "paths": {
                    "root": NETPET_ROOT,
                    "data": DATA_PATH,
                    "scripts": SCRIPTS_PATH,
                    "database": DB_PATH
                }
            }, indent=2)

        elif name == "get_signatures":
            sig_type = args.get('type', 'all')
            result = {}
            sig_dir = f"{DATA_PATH}/signatures"
            try:
                if sig_type in ('all', 'category_tree'):
                    with open(f"{sig_dir}/category_tree.json") as f:
                        result['category_tree'] = json.load(f)
                if sig_type in ('all', 'surveillance'):
                    with open(f"{sig_dir}/surveillance_signatures.json") as f:
                        result['surveillance'] = json.load(f)
                if sig_type in ('all', 'device'):
                    with open(f"{sig_dir}/device_signatures.json") as f:
                        result['device'] = json.load(f)
            except FileNotFoundError as e:
                result['error'] = str(e)
            return json.dumps(result, indent=2)

        # === Service Management ===
        elif name == "get_services":
            services = ['netpet-telegram', 'netpet-mcp', 'netpet-monitor', 'netpet-opsec']
            result = {}
            for svc in services:
                try:
                    proc = subprocess.run(['systemctl', 'is-active', svc], capture_output=True, text=True)
                    result[svc] = proc.stdout.strip()
                except:
                    result[svc] = 'unknown'
            return json.dumps({"services": result}, indent=2)

        # === OpSec Browser Tools ===
        elif name == "list_credentials":
            return await call_opsec_api('GET', '/credentials', args)

        elif name == "create_cred_token":
            cred_ref = args.get('cred_ref')
            if not cred_ref:
                return json.dumps({"error": "Missing cred_ref"})
            return await call_opsec_api('POST', '/token', {'cred_ref': cred_ref})

        elif name == "browser_screenshot":
            url = args.get('url')
            if not url:
                return json.dumps({"error": "Missing url"})
            return await call_opsec_api('POST', '/screenshot', {'url': url, 'tor': args.get('use_tor', False)})

        elif name == "browser_navigate":
            url = args.get('url')
            if not url:
                return json.dumps({"error": "Missing url"})
            return await call_opsec_api('POST', '/navigate', {'url': url, 'tor': args.get('use_tor', False)})

        elif name == "check_tor":
            return await call_opsec_api('GET', '/tor/check')

        return json.dumps({"error": f"Unknown tool: {name}"})
    except Exception as e:
        logger.error(f"Tool error [{name}]: {e}")
        return json.dumps({"error": str(e)})

# SSE connection handling
clients = set()

async def sse_handler(request):
    """Handle SSE connections from Augment"""
    response = web.StreamResponse()
    response.headers['Content-Type'] = 'text/event-stream'
    response.headers['Cache-Control'] = 'no-cache'
    response.headers['Access-Control-Allow-Origin'] = '*'
    await response.prepare(request)

    client_id = id(request)
    clients.add(client_id)
    logger.info(f"SSE client connected: {client_id}")

    # Send initial connection message
    await response.write(f"data: {json.dumps({'type': 'connected'})}\n\n".encode())

    try:
        while True:
            await asyncio.sleep(30)  # Keep-alive
            await response.write(b": keepalive\n\n")
    except asyncio.CancelledError:
        clients.discard(client_id)
        logger.info(f"SSE client disconnected: {client_id}")

    return response

async def mcp_handler(request):
    """Handle MCP JSON-RPC requests (Streamable HTTP transport)"""
    try:
        body = await request.json()
        method = body.get('method', '')
        params = body.get('params', {})
        req_id = body.get('id')

        logger.info(f"MCP request: {method}")

        # Session management
        session_id = request.headers.get('Mcp-Session-Id')
        response_headers = {
            'Access-Control-Allow-Origin': '*'
        }

        if method == 'initialize':
            # Create new session
            new_session_id = str(uuid.uuid4())
            sessions[new_session_id] = {
                'created': datetime.now().isoformat(),
                'last_access': datetime.now().isoformat(),
                'client_info': params.get('clientInfo', {})
            }
            response_headers['Mcp-Session-Id'] = new_session_id

            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {
                    "tools": {"listChanged": True},
                    "resources": {"subscribe": False, "listChanged": False}
                },
                "serverInfo": {
                    "name": "netpet-mcp",
                    "version": "2.0.0"
                },
                "instructions": SYSTEM_INSTRUCTIONS
            }
        elif method == 'initialized':
            # Client confirmed initialization
            if session_id and session_id in sessions:
                sessions[session_id]['last_access'] = datetime.now().isoformat()
            result = {}
        elif method == 'tools/list':
            result = {"tools": TOOLS}
        elif method == 'tools/call':
            tool_name = params.get('name')
            tool_args = params.get('arguments', {})
            logger.info(f"Tool call: {tool_name} with args: {tool_args}")
            content = await execute_tool(tool_name, tool_args)
            result = {"content": [{"type": "text", "text": content}]}
        elif method == 'resources/list':
            # Expose key NetPet resources
            result = {"resources": [
                {"uri": "netpet://system/context", "name": "System Context", "description": "Full system status and SSH credentials"},
                {"uri": "netpet://db/schema", "name": "Database Schema", "description": "All tables and columns in grimoire.db"},
                {"uri": "netpet://signatures/all", "name": "Device Signatures", "description": "Classification signatures for device detection"}
            ]}
        elif method == 'resources/read':
            uri = params.get('uri', '')
            if uri == 'netpet://system/context':
                content = await execute_tool('get_context', {})
            elif uri == 'netpet://db/schema':
                content = await execute_tool('get_schema', {})
            elif uri == 'netpet://signatures/all':
                content = await execute_tool('get_signatures', {'type': 'all'})
            else:
                content = json.dumps({"error": f"Unknown resource: {uri}"})
            result = {"contents": [{"uri": uri, "mimeType": "application/json", "text": content}]}
        elif method == 'ping':
            result = {}
        else:
            result = {"error": f"Unknown method: {method}"}

        response = {"jsonrpc": "2.0", "id": req_id, "result": result}
        return web.json_response(response, headers=response_headers)

    except Exception as e:
        logger.error(f"MCP error: {e}")
        return web.json_response(
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": str(e)}},
            headers={'Access-Control-Allow-Origin': '*'}
        )

async def options_handler(_request):
    """Handle CORS preflight for all endpoints"""
    return web.Response(headers={
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type, Accept, Mcp-Session-Id, MCP-Protocol-Version'
    })

async def health_handler(_request):
    """Health check endpoint"""
    return web.json_response({
        "status": "ok",
        "service": "netpet-mcp",
        "version": "2.0.0",
        "protocol": PROTOCOL_VERSION,
        "port": MCP_PORT,
        "tools_count": len(TOOLS),
        "active_sessions": len(sessions)
    })

def create_app():
    app = web.Application()
    # SSE endpoint (GET for stream, POST for messages)
    app.router.add_get('/sse', sse_handler)
    app.router.add_post('/sse', mcp_handler)
    app.router.add_options('/sse', options_handler)
    # MCP endpoint (Streamable HTTP - single endpoint)
    app.router.add_get('/mcp', sse_handler)  # GET opens SSE stream
    app.router.add_post('/mcp', mcp_handler)  # POST sends JSON-RPC
    app.router.add_options('/mcp', options_handler)
    # Health check
    app.router.add_get('/health', health_handler)
    return app

if __name__ == '__main__':
    logger.info(f"Starting NetPet MCP Server v2 on port {MCP_PORT}")
    logger.info(f"Protocol version: {PROTOCOL_VERSION}")
    logger.info(f"Tools available: {len(TOOLS)}")
    app = create_app()
    web.run_app(app, host='0.0.0.0', port=MCP_PORT)

