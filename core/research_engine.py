#!/usr/bin/env python3
"""
NetPet Research Engine
Bug Bounty / OSINT / Vulnerability Research Core

Handles:
- Target management (programs, domains)
- Recon asset discovery (subdomains, endpoints)
- CVE tracking and detection
- Finding management and reporting
- Change monitoring (watches)
"""

import sqlite3
import json
import subprocess
import hashlib
import requests
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from pathlib import Path
import logging
import shutil

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('netpet.research')

DB_PATH = '/opt/netpet/db/grimoire.db'


class ResearchEngine:
    """Core engine for bug bounty and OSINT research"""
    
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._ensure_tables()
        
        # Check available tools
        self.tools = self._detect_tools()
    
    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _ensure_tables(self):
        """Run migration if tables don't exist"""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='research_targets'")
        if not cursor.fetchone():
            migration_path = Path('/opt/netpet/db/migrations/017_research_system.sql')
            if migration_path.exists():
                with open(migration_path) as f:
                    conn.executescript(f.read())
                conn.commit()
                logger.info("Research tables created")
        conn.close()
    
    def _detect_tools(self) -> Dict[str, bool]:
        """Detect available recon tools"""
        tools = {}
        for tool in ['subfinder', 'httpx', 'nuclei', 'naabu', 'katana', 'gau', 'ffuf', 'whatweb']:
            tools[tool] = shutil.which(tool) is not None
        return tools
    
    # ============================================================
    # TARGET MANAGEMENT
    # ============================================================
    
    def add_target(self, domain: str, name: str = None, program_url: str = None,
                   platform: str = None, priority: int = 3) -> int:
        """Add a new research target"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        name = name or domain.split('.')[0].title()
        
        cursor.execute("""
            INSERT OR REPLACE INTO research_targets 
            (name, domain, program_url, platform, priority)
            VALUES (?, ?, ?, ?, ?)
        """, (name, domain, program_url, platform, priority))
        
        target_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        logger.info(f"Added target: {domain} (ID: {target_id})")
        return target_id
    
    def get_target(self, identifier: str) -> Optional[Dict]:
        """Get target by ID or domain"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        if identifier.isdigit():
            cursor.execute("SELECT * FROM research_targets WHERE id = ?", (int(identifier),))
        else:
            cursor.execute("SELECT * FROM research_targets WHERE domain LIKE ?", (f"%{identifier}%",))
        
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None
    
    def list_targets(self, status: str = None) -> List[Dict]:
        """List all research targets"""
        conn = self._get_conn()
        cursor = conn.cursor()
        
        if status:
            cursor.execute("SELECT * FROM research_targets WHERE status = ? ORDER BY priority, name", (status,))
        else:
            cursor.execute("SELECT * FROM research_targets ORDER BY priority, name")
        
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]
    
    def update_target(self, target_id: int, **kwargs) -> bool:
        """Update target fields"""
        allowed = ['name', 'program_url', 'platform', 'status', 'priority', 
                   'in_scope', 'out_of_scope', 'tech_stack', 'notes', 'tags']
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        
        if not updates:
            return False
        
        conn = self._get_conn()
        cursor = conn.cursor()
        
        set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
        values = list(updates.values()) + [target_id]
        
        cursor.execute(f"UPDATE research_targets SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE id = ?", values)
        conn.commit()
        conn.close()
        return True
    
    # ============================================================
    # RECON ENGINE
    # ============================================================
    
    def run_recon(self, target_id: int, full: bool = False) -> Dict:
        """Run reconnaissance on a target"""
        target = self.get_target(str(target_id))
        if not target:
            return {'error': 'Target not found'}
        
        domain = target['domain']
        results = {
            'target': domain,
            'subdomains': [],
            'alive_hosts': [],
            'tech_detected': {},
            'errors': []
        }
        
        # Step 1: Subdomain enumeration
        if self.tools.get('subfinder'):
            results['subdomains'] = self._run_subfinder(domain)
        else:
            results['errors'].append('subfinder not installed')
        
        # Step 2: HTTP probing (find alive hosts)
        if self.tools.get('httpx') and results['subdomains']:
            results['alive_hosts'] = self._run_httpx(results['subdomains'])
        
        # Step 3: Store discovered assets
        for sub in results['subdomains']:
            self._add_recon_asset(target_id, 'subdomain', sub, 'subfinder')
        
        for host in results['alive_hosts']:
            self._update_asset_status(target_id, host['url'], 'alive', host)
        
        # Update target scan time
        self.update_target(target_id, notes=f"Last recon: {datetime.now().isoformat()}")

        return results

    def _run_subfinder(self, domain: str, timeout: int = 120) -> List[str]:
        """Run subfinder for subdomain enumeration"""
        try:
            cmd = ['subfinder', '-d', domain, '-silent']
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            subs = [s.strip() for s in result.stdout.split('\n') if s.strip()]
            logger.info(f"Subfinder found {len(subs)} subdomains for {domain}")
            return subs
        except subprocess.TimeoutExpired:
            logger.warning(f"Subfinder timeout for {domain}")
            return []
        except Exception as e:
            logger.error(f"Subfinder error: {e}")
            return []

    def _run_httpx(self, hosts: List[str], timeout: int = 180) -> List[Dict]:
        """Run httpx to probe hosts"""
        if not hosts:
            return []

        try:
            # Write hosts to temp file
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.txt') as f:
                f.write('\n'.join(hosts))
                temp_file = f.name

            cmd = ['httpx', '-l', temp_file, '-silent', '-json', '-title', '-tech-detect', '-status-code']
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

            alive = []
            for line in result.stdout.split('\n'):
                if line.strip():
                    try:
                        data = json.loads(line)
                        alive.append({
                            'url': data.get('url'),
                            'status': data.get('status_code'),
                            'title': data.get('title'),
                            'tech': data.get('tech', [])
                        })
                    except json.JSONDecodeError:
                        pass

            # Cleanup
            Path(temp_file).unlink(missing_ok=True)

            logger.info(f"httpx found {len(alive)} alive hosts")
            return alive
        except Exception as e:
            logger.error(f"httpx error: {e}")
            return []

    def _add_recon_asset(self, target_id: int, asset_type: str, value: str,
                         method: str = 'manual') -> Optional[int]:
        """Add discovered asset to database"""
        conn = self._get_conn()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT OR IGNORE INTO recon_assets
                (target_id, asset_type, value, discovery_method)
                VALUES (?, ?, ?, ?)
            """, (target_id, asset_type, value, method))
            conn.commit()
            return cursor.lastrowid
        except Exception as e:
            logger.error(f"Error adding asset: {e}")
            return None
        finally:
            conn.close()

    def _update_asset_status(self, target_id: int, value: str, status: str,
                             extra: Dict = None):
        """Update asset status and metadata"""
        conn = self._get_conn()
        cursor = conn.cursor()

        updates = ['status = ?', 'last_checked = CURRENT_TIMESTAMP']
        values = [status]

        if extra:
            if extra.get('status'):
                updates.append('http_status = ?')
                values.append(extra['status'])
            if extra.get('title'):
                updates.append('title = ?')
                values.append(extra['title'])
            if extra.get('tech'):
                updates.append('tech_fingerprint = ?')
                values.append(json.dumps(extra['tech']))

        values.extend([target_id, value])

        cursor.execute(f"""
            UPDATE recon_assets SET {', '.join(updates)}
            WHERE target_id = ? AND value LIKE ?
        """, values)

        conn.commit()
        conn.close()

    def get_assets(self, target_id: int, asset_type: str = None,
                   status: str = None) -> List[Dict]:
        """Get recon assets for a target"""
        conn = self._get_conn()
        cursor = conn.cursor()

        query = "SELECT * FROM recon_assets WHERE target_id = ?"
        params = [target_id]

        if asset_type:
            query += " AND asset_type = ?"
            params.append(asset_type)
        if status:
            query += " AND status = ?"
            params.append(status)

        query += " ORDER BY interesting DESC, status, discovered_at DESC"

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # ============================================================
    # CVE TRACKING
    # ============================================================

    def track_cve(self, cve_id: str, title: str = None, severity: str = None,
                  affected_products: List[Dict] = None, notes: str = None) -> int:
        """Add a CVE to tracking"""
        conn = self._get_conn()
        cursor = conn.cursor()

        affected_json = json.dumps(affected_products) if affected_products else None

        cursor.execute("""
            INSERT OR REPLACE INTO cve_tracking
            (cve_id, title, severity, affected_products, notes)
            VALUES (?, ?, ?, ?, ?)
        """, (cve_id.upper(), title, severity, affected_json, notes))

        cve_db_id = cursor.lastrowid
        conn.commit()
        conn.close()

        logger.info(f"Tracking CVE: {cve_id}")
        return cve_db_id

    def get_tracked_cves(self) -> List[Dict]:
        """Get all tracked CVEs"""
        conn = self._get_conn()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM cve_tracking ORDER BY created_at DESC")
        rows = cursor.fetchall()
        conn.close()

        results = []
        for row in rows:
            r = dict(row)
            if r.get('affected_products'):
                try:
                    r['affected_products'] = json.loads(r['affected_products'])
                except:
                    pass
            results.append(r)
        return results

    def check_cve(self, cve_id: str, target_id: int = None) -> Dict:
        """Check targets for a specific CVE"""
        conn = self._get_conn()
        cursor = conn.cursor()

        # Get CVE info
        cursor.execute("SELECT * FROM cve_tracking WHERE cve_id = ?", (cve_id.upper(),))
        cve = cursor.fetchone()

        if not cve:
            conn.close()
            return {'error': f'CVE {cve_id} not tracked. Add it first with /research cve add'}

        cve_dict = dict(cve)

        # Get targets to check
        if target_id:
            cursor.execute("SELECT * FROM research_targets WHERE id = ?", (target_id,))
        else:
            cursor.execute("SELECT * FROM research_targets WHERE status = 'active'")

        targets = [dict(r) for r in cursor.fetchall()]
        conn.close()

        results = {
            'cve': cve_id,
            'checked': 0,
            'vulnerable': [],
            'safe': [],
            'unknown': []
        }

        # Check each target's tech stack
        affected = cve_dict.get('affected_products')
        if affected:
            try:
                affected = json.loads(affected) if isinstance(affected, str) else affected
            except:
                affected = []

        for target in targets:
            results['checked'] += 1
            tech = target.get('tech_stack')
            if tech:
                try:
                    tech = json.loads(tech) if isinstance(tech, str) else tech
                except:
                    tech = {}

            # Simple version check (can be enhanced with nuclei)
            is_vulnerable = self._check_version_match(tech, affected)

            if is_vulnerable is True:
                results['vulnerable'].append(target['domain'])
            elif is_vulnerable is False:
                results['safe'].append(target['domain'])
            else:
                results['unknown'].append(target['domain'])

        return results

    def _check_version_match(self, tech_stack: Dict, affected: List[Dict]) -> Optional[bool]:
        """Check if tech stack matches affected products"""
        if not tech_stack or not affected:
            return None

        # Simple string matching for now
        tech_str = json.dumps(tech_stack).lower()

        for product in affected:
            prod_name = product.get('product', '').lower()
            if prod_name and prod_name in tech_str:
                # Found matching product, check version
                versions = product.get('versions', [])
                for v in versions:
                    if v.lower() in tech_str:
                        return True
        return None

    # ============================================================
    # FINDINGS MANAGEMENT
    # ============================================================

    def add_finding(self, target_id: int, title: str, finding_type: str = 'vuln',
                    severity: str = 'medium', description: str = None,
                    cve_id: str = None, evidence: Dict = None) -> int:
        """Log a new finding"""
        conn = self._get_conn()
        cursor = conn.cursor()

        evidence_json = json.dumps(evidence) if evidence else None

        cursor.execute("""
            INSERT INTO research_findings
            (target_id, title, finding_type, severity, description, cve_id, evidence)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (target_id, title, finding_type, severity, description, cve_id, evidence_json))

        finding_id = cursor.lastrowid

        # Update target finding count
        cursor.execute("""
            UPDATE research_targets
            SET findings_count = findings_count + 1, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (target_id,))

        conn.commit()
        conn.close()

        logger.info(f"Added finding: {title} (ID: {finding_id})")
        return finding_id

    def get_findings(self, target_id: int = None, status: str = None) -> List[Dict]:
        """Get findings, optionally filtered"""
        conn = self._get_conn()
        cursor = conn.cursor()

        query = "SELECT f.*, t.domain FROM research_findings f JOIN research_targets t ON f.target_id = t.id WHERE 1=1"
        params = []

        if target_id:
            query += " AND f.target_id = ?"
            params.append(target_id)
        if status:
            query += " AND f.status = ?"
            params.append(status)

        query += " ORDER BY f.created_at DESC"

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def update_finding(self, finding_id: int, **kwargs) -> bool:
        """Update finding status/details"""
        allowed = ['status', 'severity', 'description', 'reproduction_steps',
                   'evidence', 'report_url', 'bounty_amount', 'notes']
        updates = {k: v for k, v in kwargs.items() if k in allowed}

        if not updates:
            return False

        # Special handling for status changes
        if 'status' in updates:
            if updates['status'] == 'reported':
                updates['reported_at'] = datetime.now().isoformat()
            elif updates['status'] == 'paid':
                updates['paid_at'] = datetime.now().isoformat()

        conn = self._get_conn()
        cursor = conn.cursor()

        set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
        values = list(updates.values()) + [finding_id]

        cursor.execute(f"UPDATE research_findings SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE id = ?", values)
        conn.commit()
        conn.close()
        return True

