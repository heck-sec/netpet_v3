#!/usr/bin/env python3
"""
/camera command - Manage Ophanim camera network
Usage:
  /camera                   - List all cameras
  /camera register <name> <location>  - Register new camera
  /camera remove <cam_id>   - Remove a camera
  /camera test <cam_id>     - Test camera connection
  /camera token <cam_id>    - Show auth token (for ESP-CAM config)
"""
import sys
import os
sys.path.insert(0, '/opt/netpet')

from typing import List, Callable
from core.ophanim import CameraManager

# Default test token for development
TEST_TOKEN = "netpet_test_token_change_in_production"


def handle_camera_command(args: List[str], send_msg: Callable):
    """Handle /camera command"""

    if not args:
        # List all cameras
        list_cameras(send_msg)
        return

    action = args[0].lower()

    if action == 'register' or action == 'add':
        if len(args) < 3:
            send_msg("❌ Usage: /camera register <name> <location>\n\n"
                    "Example: /camera register \"Front Door\" entrance")
            return
        # Handle quoted names
        name = args[1].strip('"\'')
        location = args[2].strip('"\'')
        register_camera(name, location, send_msg)

    elif action == 'remove' or action == 'rm' or action == 'delete':
        if len(args) < 2:
            send_msg("❌ Usage: /camera remove <camera_id>")
            return
        remove_camera(args[1], send_msg)

    elif action == 'test':
        if len(args) < 2:
            send_msg("❌ Usage: /camera test <camera_id>")
            return
        test_camera(args[1], send_msg)

    elif action == 'token':
        if len(args) < 2:
            send_msg("❌ Usage: /camera token <camera_id>")
            return
        show_token(args[1], send_msg)

    elif action == 'help':
        send_msg(
            "📷 <b>Camera Commands</b>\n\n"
            "<code>/camera</code> - List all cameras\n"
            "<code>/camera register \"Name\" location</code> - Add camera\n"
            "<code>/camera remove CAM1</code> - Remove camera\n"
            "<code>/camera token CAM1</code> - Show auth token\n"
            "<code>/camera test CAM1</code> - Test connection"
        )
    else:
        send_msg(f"❌ Unknown action: {action}\nUse /camera help")


def list_cameras(send_msg: Callable):
    """List all registered cameras"""
    try:
        cm = CameraManager()
        cameras = cm.get_cameras()

        if not cameras:
            send_msg(
                "📷 <b>Ophanim Cameras</b>\n\n"
                "No cameras registered yet.\n\n"
                "Register one with:\n"
                "<code>/camera register \"Front Door\" entrance</code>"
            )
            return

        status_emoji = {'online': '🟢', 'offline': '🔴', 'error': '⚠️'}

        msg = f"📷 <b>Ophanim Cameras</b> ({len(cameras)})\n\n"

        for cam in cameras:
            emoji = status_emoji.get(cam['status'], '⚪')
            msg += f"{emoji} <b>{cam['camera_id']}</b> - {cam['name']}\n"
            msg += f"   📍 {cam['location']}"
            if cam['ip']:
                msg += f" | IP: {cam['ip']}"
            msg += "\n"
            if cam['last_seen']:
                msg += f"   🕐 Last: {cam['last_seen'][:16]}\n"
            msg += "\n"

        msg += "\n<code>/camera token CAM1</code> to get auth token"
        send_msg(msg)

    except Exception as e:
        send_msg(f"❌ Error listing cameras: {e}")


def register_camera(name: str, location: str, send_msg: Callable):
    """Register a new camera"""
    try:
        cm = CameraManager()
        result = cm.register_camera(name=name, location=location)

        if result['success']:
            msg = (
                f"✅ Camera registered!\n\n"
                f"📷 <b>{result['camera_id']}</b> - {name}\n"
                f"📍 Location: {location}\n\n"
                f"<b>Auth Token (add to ESP-CAM):</b>\n"
                f"<code>{result['auth_token']}</code>\n\n"
                f"<b>Webhook URL:</b>\n"
                f"<code>{result['webhook_url']}</code>"
            )
            send_msg(msg)
        else:
            send_msg(f"❌ {result['error']}")

    except Exception as e:
        send_msg(f"❌ Error registering camera: {e}")


def show_token(camera_id: str, send_msg: Callable):
    """Show auth token for a camera"""
    try:
        cm = CameraManager()
        cameras = cm.get_cameras()
        cam = next((c for c in cameras if c['camera_id'].upper() == camera_id.upper()), None)

        if not cam:
            send_msg(f"❌ Camera {camera_id} not found")
            return

        send_msg(
            f"🔑 <b>{cam['camera_id']} Auth Token</b>\n\n"
            f"<code>{cam['auth_token']}</code>\n\n"
            f"Add this to your ESP-CAM sketch as AUTH_TOKEN"
        )
    except Exception as e:
        send_msg(f"❌ Error: {e}")


def remove_camera(camera_id: str, send_msg: Callable):
    """Remove a camera"""
    send_msg(f"⚠️ Remove camera {camera_id} - not implemented yet")


def test_camera(camera_id: str, send_msg: Callable):
    """Test camera connection"""
    send_msg(f"🔄 Testing {camera_id}... (ping not implemented yet)")


def handle_camera(args: list, send_msg: Callable, get_db) -> None:
    """Wrapper for standard command signature"""
    handle_camera_command(args, send_msg)
