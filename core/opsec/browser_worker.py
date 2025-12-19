#!/usr/bin/env python3
"""
NetPet OpSec Browser Worker
Headless browser automation with Tor support for privacy-focused operations.

Uses Playwright (Python) instead of Puppeteer (Node) for better integration.
Supports stealth mode and SOCKS5 proxy (Tor) routing.

Architecture:
- Runs on Potato or Mac as a service
- Exposes API for MCP/T-Dongle to call
- Never logs or exposes credentials (uses reference tokens)
- Can route through Tor for anonymous operations
"""
import os
import asyncio
import logging
import json
from typing import Dict, Optional, List, Callable
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

# Tor SOCKS5 proxy (dperson/torproxy Docker or local Tor)
TOR_PROXY = os.environ.get('TOR_PROXY', 'socks5://127.0.0.1:9050')
DATA_DIR = Path(os.environ.get('OPSEC_DATA', '/opt/netpet/data/opsec'))


class BrowserWorker:
    """
    Headless browser worker for OpSec operations.
    
    Features:
    - Stealth mode (evades bot detection)
    - Tor routing (SOCKS5 proxy)
    - Screenshot capture
    - Form filling with credential references
    - Cookie/session management
    """
    
    def __init__(self, use_tor: bool = False, headless: bool = True):
        self.use_tor = use_tor
        self.headless = headless
        self.browser = None
        self.context = None
        self._playwright = None
        
    async def __aenter__(self):
        await self.start()
        return self
        
    async def __aexit__(self, *args):
        await self.stop()
    
    async def start(self):
        """Start the browser"""
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            raise RuntimeError("Playwright not installed. Run: pip install playwright && playwright install chromium")
        
        self._playwright = await async_playwright().start()
        
        # Browser launch options
        launch_args = {
            'headless': self.headless,
            'args': [
                '--disable-blink-features=AutomationControlled',
                '--disable-dev-shm-usage',
                '--no-sandbox',
            ]
        }
        
        # Add Tor proxy if enabled
        if self.use_tor:
            launch_args['proxy'] = {'server': TOR_PROXY}
            logger.info(f"Browser routing through Tor: {TOR_PROXY}")
        
        self.browser = await self._playwright.chromium.launch(**launch_args)
        
        # Create stealth context
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            locale='en-US',
            timezone_id='America/New_York',
        )
        
        # Stealth scripts to evade detection
        await self.context.add_init_script("""
            // Hide webdriver
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            // Hide automation
            window.chrome = {runtime: {}};
            // Realistic plugins
            Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
        """)
        
        logger.info("Browser worker started")
        return self
    
    async def stop(self):
        """Stop the browser"""
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self._playwright:
            await self._playwright.stop()
        logger.info("Browser worker stopped")
    
    async def navigate(self, url: str, wait_for: str = 'networkidle') -> Dict:
        """Navigate to URL and return page info"""
        page = await self.context.new_page()
        try:
            response = await page.goto(url, wait_until=wait_for, timeout=30000)
            return {
                'success': True,
                'url': page.url,
                'title': await page.title(),
                'status': response.status if response else None,
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}
        finally:
            await page.close()
    
    async def screenshot(self, url: str, save_path: str = None) -> Dict:
        """Take screenshot of a page"""
        page = await self.context.new_page()
        try:
            await page.goto(url, wait_until='networkidle', timeout=30000)
            
            if not save_path:
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                save_path = str(DATA_DIR / f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
            
            await page.screenshot(path=save_path, full_page=True)
            return {'success': True, 'path': save_path, 'url': page.url}
        except Exception as e:
            return {'success': False, 'error': str(e)}
        finally:
            await page.close()
    
    async def check_tor(self) -> Dict:
        """Verify Tor connection by checking IP"""
        page = await self.context.new_page()
        try:
            await page.goto('https://check.torproject.org/api/ip', timeout=15000)
            content = await page.content()
            # Parse JSON from page
            import re
            match = re.search(r'\{.*\}', content)
            if match:
                data = json.loads(match.group())
                return {'success': True, 'tor_active': data.get('IsTor', False), 'ip': data.get('IP')}
            return {'success': False, 'error': 'Could not parse Tor check response'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
        finally:
            await page.close()

