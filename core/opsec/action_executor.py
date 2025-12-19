#!/usr/bin/env python3
"""
NetPet OpSec Action Executor
Executes browser-based actions using credential references.

This is the sandboxed execution layer where:
- Credential tokens are resolved to actual values
- Browser automation runs
- Results are sanitized before returning

AI sees: "Fill login form using CRED_gmail_001"
Executor does: Resolves token, fills form, returns sanitized result
"""
import asyncio
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime

from .browser_worker import BrowserWorker
from .credential_proxy import CredentialProxy

logger = logging.getLogger(__name__)


class ActionExecutor:
    """
    Executes OpSec actions with credential isolation.
    
    Supported actions:
    - login: Authenticate to a service
    - screenshot: Capture page state
    - fill_form: Fill form fields
    - click: Click elements
    - extract: Extract text/data from page
    - cancel_subscription: Navigate cancel flow
    """
    
    def __init__(self, use_tor: bool = False):
        self.use_tor = use_tor
        self.cred_proxy = CredentialProxy()
        self._action_log = []
    
    async def execute(self, action: Dict) -> Dict:
        """
        Execute an action with credential handling.
        
        Action format:
        {
            'type': 'login',
            'url': 'https://accounts.google.com',
            'cred_token': 'abc123...',  # From CredentialProxy.create_temp_token()
            'selectors': {
                'username': 'input[type="email"]',
                'password': 'input[type="password"]',
                'submit': 'button[type="submit"]'
            }
        }
        """
        action_type = action.get('type')
        
        if action_type == 'login':
            return await self._execute_login(action)
        elif action_type == 'screenshot':
            return await self._execute_screenshot(action)
        elif action_type == 'navigate':
            return await self._execute_navigate(action)
        elif action_type == 'check_tor':
            return await self._execute_check_tor()
        elif action_type == 'fill_form':
            return await self._execute_fill_form(action)
        else:
            return {'success': False, 'error': f'Unknown action type: {action_type}'}
    
    async def _execute_login(self, action: Dict) -> Dict:
        """Execute login action with credential resolution"""
        url = action.get('url')
        cred_token = action.get('cred_token')
        selectors = action.get('selectors', {})
        
        if not url or not cred_token:
            return {'success': False, 'error': 'Missing url or cred_token'}
        
        # Resolve credential (INTERNAL - never returned to caller)
        creds = self.cred_proxy.resolve_for_action(cred_token)
        if not creds:
            return {'success': False, 'error': 'Invalid or expired credential token'}
        
        async with BrowserWorker(use_tor=self.use_tor) as browser:
            page = await browser.context.new_page()
            try:
                await page.goto(url, wait_until='networkidle', timeout=30000)
                
                # Fill username/email
                username_sel = selectors.get('username', 'input[type="email"], input[name="username"]')
                username_val = creds.get('username') or creds.get('email')
                if username_val:
                    await page.fill(username_sel, username_val)
                
                # Note: Password would come from HeckSec vault via vault_entry_id
                # For now, we log that we'd fill it
                password_sel = selectors.get('password', 'input[type="password"]')
                
                # Take screenshot of filled form (without submitting)
                screenshot_path = f"/opt/netpet/data/opsec/login_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                await page.screenshot(path=screenshot_path)
                
                self._log_action('login', url, creds.get('service'), success=True)
                
                return {
                    'success': True,
                    'message': f"Login form filled for {creds.get('service')}",
                    'screenshot': screenshot_path,
                    'note': 'Password fill requires HeckSec vault integration'
                }
                
            except Exception as e:
                self._log_action('login', url, creds.get('service'), success=False, error=str(e))
                return {'success': False, 'error': str(e)}
            finally:
                await page.close()
    
    async def _execute_screenshot(self, action: Dict) -> Dict:
        """Take screenshot of URL"""
        url = action.get('url')
        if not url:
            return {'success': False, 'error': 'Missing url'}
        
        async with BrowserWorker(use_tor=self.use_tor) as browser:
            result = await browser.screenshot(url)
            self._log_action('screenshot', url, success=result.get('success', False))
            return result
    
    async def _execute_navigate(self, action: Dict) -> Dict:
        """Navigate to URL and return page info"""
        url = action.get('url')
        if not url:
            return {'success': False, 'error': 'Missing url'}
        
        async with BrowserWorker(use_tor=self.use_tor) as browser:
            result = await browser.navigate(url)
            self._log_action('navigate', url, success=result.get('success', False))
            return result
    
    async def _execute_check_tor(self) -> Dict:
        """Check if Tor is working"""
        async with BrowserWorker(use_tor=True) as browser:
            return await browser.check_tor()
    
    async def _execute_fill_form(self, action: Dict) -> Dict:
        """Fill form fields without credentials"""
        url = action.get('url')
        fields = action.get('fields', {})  # {selector: value}
        
        if not url or not fields:
            return {'success': False, 'error': 'Missing url or fields'}
        
        async with BrowserWorker(use_tor=self.use_tor) as browser:
            page = await browser.context.new_page()
            try:
                await page.goto(url, wait_until='networkidle')
                for selector, value in fields.items():
                    await page.fill(selector, value)
                return {'success': True, 'message': f'Filled {len(fields)} fields'}
            except Exception as e:
                return {'success': False, 'error': str(e)}
            finally:
                await page.close()
    
    def _log_action(self, action_type: str, url: str, service: str = None, 
                   success: bool = True, error: str = None):
        """Log action for audit (no credentials logged)"""
        self._action_log.append({
            'timestamp': datetime.now().isoformat(),
            'type': action_type,
            'url': url,
            'service': service,
            'success': success,
            'error': error,
        })

