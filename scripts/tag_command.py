#!/usr/bin/env python3
"""
NetPet /tag Command Handler
Tag devices with visitor categories
"""
import os
import sys

sys.path.insert(0, '/opt/netpet')
from core.visitor_tagging import (
    tag_device, get_device_tags, get_devices_by_tag, 
    list_tags, ensure_visitor_tables
)


def handle_tag_command(args):
    """Handle /tag command
    
    Usage:
        /tag                     - List all tags
        /tag <uid> <tag>        - Tag device
        /tag <uid>              - Show device's tags
        /tag list <tag>         - Show devices with tag
    """
    ensure_visitor_tables()
    
    if not args:
        return show_all_tags()
    
    # /tag list <tagname>
    if args[0].lower() == 'list' and len(args) > 1:
        return show_devices_with_tag(args[1])
    
    uid = args[0].upper()
    
    # /tag <uid> - show tags
    if len(args) == 1:
        return show_device_tags(uid)
    
    # /tag <uid> <tag> [notes...]
    tag_name = args[1].lower().lstrip('#')
    notes = ' '.join(args[2:]) if len(args) > 2 else None
    
    if tag_device(uid, tag_name, notes):
        return f"✅ Tagged [{uid}] as #{tag_name}"
    else:
        return f"❌ Device [{uid}] not found"


def show_all_tags():
    """Show all available tags"""
    tags = list_tags()
    lines = ["🏷️ <b>Visitor Tags</b>", ""]
    
    for t in tags:
        count = f"({t['device_count']} devices)" if t['device_count'] else ""
        freq = f"[{t['expected_frequency']}]" if t['expected_frequency'] else ""
        lines.append(f"<b>#{t['tag_name']}</b> {freq} {count}")
        if t['description']:
            lines.append(f"   {t['description']}")
    
    lines.append("")
    lines.append("<code>/tag UID tagname</code> - tag device")
    lines.append("<code>/tag list tagname</code> - devices with tag")
    
    return "\n".join(lines)


def show_device_tags(uid: str):
    """Show tags for a device"""
    tags = get_device_tags(uid)
    if tags:
        tag_str = ' '.join([f"#{t}" for t in tags])
        return f"🏷️ [{uid}]: {tag_str}"
    return f"📝 [{uid}] has no tags"


def show_devices_with_tag(tag_name: str):
    """Show all devices with a tag"""
    devices = get_devices_by_tag(tag_name)
    
    if not devices:
        return f"❌ No devices tagged #{tag_name}"
    
    lines = [f"🏷️ <b>#{tag_name}</b> ({len(devices)} devices)", ""]
    
    for d in devices:
        name = d['custom_name'] or d['hostname'] or d['mac']
        lines.append(f"• {name} [{d['uid']}]")
        if d['notes']:
            lines.append(f"   📝 {d['notes']}")
    
    return "\n".join(lines)


def handle_tag(args: list, send_msg, get_db) -> None:
    """Wrapper for standard command signature"""
    result = handle_tag_command(args)
    send_msg(result)


if __name__ == '__main__':
    args = sys.argv[1:] if len(sys.argv) > 1 else []
    print(handle_tag_command(args))
