#!/usr/bin/env python3
"""
NetPet OpSec Service
HTTP API for browser automation and credential-safe operations.

Runs on Potato (port 5070) or Mac as needed.
Endpoints are called by MCP server, T-Dongle, or other NetPet components.

Usage:
    python3 opsec_service.py [--port 5070] [--host 0.0.0.0]
"""
import os
import sys
import json
import asyncio
import argparse
import logging
from datetime import datetime

# Add parent paths
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiohttp import web

from core.opsec.browser_worker import BrowserWorker
from core.opsec.credential_proxy import CredentialProxy
from core.opsec.action_executor import ActionExecutor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('opsec_service')

# Globals
cred_proxy = CredentialProxy()
executor = None  # Initialized with Tor setting


async def health_handler(request):
    """Health check endpoint"""
    return web.json_response({
        'status': 'ok',
        'service': 'netpet-opsec',
        'timestamp': datetime.now().isoformat(),
        'tor_enabled': executor.use_tor if executor else False,
    })


async def list_credentials_handler(request):
    """List available credentials (references only, safe for AI)"""
    profile_id = request.query.get('profile_id')
    creds = cred_proxy.list_credentials(int(profile_id) if profile_id else None)
    return web.json_response({'credentials': creds})


async def create_token_handler(request):
    """Create temp token for credential access"""
    try:
        data = await request.json()
        cred_ref = data.get('cred_ref')
        ttl = data.get('ttl', 300)
        
        if not cred_ref:
            return web.json_response({'error': 'Missing cred_ref'}, status=400)
        
        token = cred_proxy.create_temp_token(cred_ref, ttl)
        if token:
            return web.json_response({'token': token, 'ttl': ttl})
        else:
            return web.json_response({'error': 'Invalid credential reference'}, status=404)
    except Exception as e:
        return web.json_response({'error': str(e)}, status=500)


async def execute_action_handler(request):
    """Execute a browser action"""
    try:
        action = await request.json()
        result = await executor.execute(action)
        return web.json_response(result)
    except Exception as e:
        logger.exception("Action execution failed")
        return web.json_response({'success': False, 'error': str(e)}, status=500)


async def screenshot_handler(request):
    """Quick screenshot endpoint"""
    try:
        data = await request.json()
        url = data.get('url')
        use_tor = data.get('tor', executor.use_tor)
        
        if not url:
            return web.json_response({'error': 'Missing url'}, status=400)
        
        async with BrowserWorker(use_tor=use_tor) as browser:
            result = await browser.screenshot(url)
            return web.json_response(result)
    except Exception as e:
        return web.json_response({'success': False, 'error': str(e)}, status=500)


async def check_tor_handler(request):
    """Check Tor connection status"""
    try:
        async with BrowserWorker(use_tor=True) as browser:
            result = await browser.check_tor()
            return web.json_response(result)
    except Exception as e:
        return web.json_response({'success': False, 'error': str(e)}, status=500)


async def navigate_handler(request):
    """Navigate to URL and get page info"""
    try:
        data = await request.json()
        url = data.get('url')
        use_tor = data.get('tor', executor.use_tor)
        
        if not url:
            return web.json_response({'error': 'Missing url'}, status=400)
        
        async with BrowserWorker(use_tor=use_tor) as browser:
            result = await browser.navigate(url)
            return web.json_response(result)
    except Exception as e:
        return web.json_response({'success': False, 'error': str(e)}, status=500)


def create_app(use_tor: bool = False):
    """Create the aiohttp application"""
    global executor
    executor = ActionExecutor(use_tor=use_tor)
    
    app = web.Application()
    app.router.add_get('/health', health_handler)
    app.router.add_get('/credentials', list_credentials_handler)
    app.router.add_post('/token', create_token_handler)
    app.router.add_post('/action', execute_action_handler)
    app.router.add_post('/screenshot', screenshot_handler)
    app.router.add_post('/navigate', navigate_handler)
    app.router.add_get('/tor/check', check_tor_handler)
    
    return app


def main():
    parser = argparse.ArgumentParser(description='NetPet OpSec Service')
    parser.add_argument('-p', '--port', type=int, default=5070, help='Port (default: 5070)')
    parser.add_argument('-H', '--host', default='0.0.0.0', help='Host (default: 0.0.0.0)')
    parser.add_argument('-t', '--tor', action='store_true', help='Enable Tor by default')
    args = parser.parse_args()
    
    logger.info(f"Starting OpSec service on {args.host}:{args.port}")
    if args.tor:
        logger.info("Tor routing enabled by default")
    
    app = create_app(use_tor=args.tor)
    web.run_app(app, host=args.host, port=args.port, print=logger.info)


if __name__ == '__main__':
    main()

