#!/usr/bin/env python3
"""
Telegram Bot Handlers for Trust Commands

Add these handlers to telegram_bot_v6.py
"""

from trust_commands import (
    trust_device, adopt_device, allow_device, 
    ignore_device, block_device, link_devices
)


def handle_trust_command(args: list[str]):
    """
    Mark device as TRUSTED (your personal device)
    
    Usage:
        /trust <uid> [-p]
    
    Flags:
        -p    Enable presence tracking
    
    Examples:
        /trust 1a3a        → Trust your iPhone
        /trust 1a3a -p     → Trust + enable presence tracking
    """
    if not args:
        send_telegram_message(
            "Usage: /trust <uid> [-p]\n\n"
            "Mark device as TRUSTED (your personal device)\n"
            "-p flag enables presence tracking\n\n"
            "Example: /trust 1a3a -p"
        )
        return
    
    uid = args[0]
    enable_presence = '-p' in args
    
    result = trust_device(uid, enable_presence=enable_presence)
    send_telegram_message(result)


def handle_adopt_command(args: list[str]):
    """
    Mark device as ADOPTED (NetPet swarm member)
    
    Usage:
        /adopt <uid>
    
    Examples:
        /adopt 46ff    → Adopt Pi Zero scout
    """
    if not args:
        send_telegram_message(
            "Usage: /adopt <uid>\n\n"
            "Mark device as ADOPTED (NetPet swarm member)\n\n"
            "Example: /adopt 46ff"
        )
        return
    
    uid = args[0]
    result = adopt_device(uid)
    send_telegram_message(result)


def handle_allow_command(args: list[str]):
    """
    Mark device as ALLOWED (guest/neighbor)
    
    Usage:
        /allow <uid>
    
    Examples:
        /allow a1b2    → Allow neighbor's device
    """
    if not args:
        send_telegram_message(
            "Usage: /allow <uid>\n\n"
            "Mark device as ALLOWED (guest/neighbor)\n"
            "Monitored but no presence tracking\n\n"
            "Example: /allow a1b2"
        )
        return
    
    uid = args[0]
    result = allow_device(uid)
    send_telegram_message(result)


def handle_ignore_command(args: list[str]):
    """
    Mark device(s) as IGNORED (infrastructure)
    
    Usage:
        /ignore <uid> [uid2] [uid3] ...
    
    Examples:
        /ignore d601              → Ignore router
        /ignore cc49 3c26 7436    → Bulk ignore docker containers
    """
    if not args:
        send_telegram_message(
            "Usage: /ignore <uid> [uid2] [uid3] ...\n\n"
            "Mark device(s) as IGNORED (infrastructure)\n"
            "No monitoring or alerts\n\n"
            "Examples:\n"
            "/ignore d601 - Ignore router\n"
            "/ignore cc49 3c26 7436 - Bulk ignore"
        )
        return
    
    result = ignore_device(args)
    send_telegram_message(result)


def handle_block_command(args: list[str]):
    """
    Mark device as BLOCKED (malicious)
    
    Usage:
        /block <uid> [-r reason] [-d]
    
    Flags:
        -r <reason>    Reason for blocking
        -d             Deauth from network
    
    Examples:
        /block a1b2
        /block a1b2 -r "Suspicious activity"
        /block a1b2 -d
    """
    if not args:
        send_telegram_message(
            "Usage: /block <uid> [-r reason] [-d]\n\n"
            "Mark device as BLOCKED (malicious)\n"
            "-r <reason> - Reason for blocking\n"
            "-d - Deauth from network\n\n"
            "Example: /block a1b2 -r \"Suspicious\""
        )
        return
    
    uid = args[0]
    reason = None
    deauth = '-d' in args
    
    # Extract reason if provided
    if '-r' in args:
        r_index = args.index('-r')
        if r_index + 1 < len(args):
            reason = args[r_index + 1]
    
    result = block_device(uid, reason=reason, deauth=deauth)
    send_telegram_message(result)


def handle_link_command(args: list[str]):
    """
    Manually link two MACs to same device
    
    Usage:
        /link <mac1|uid1> <mac2|uid2>
    
    Examples:
        /link 1a3a 5566
        /link bc:d0:74:2e:1a:3a AA:BB:CC:44:55:66
    """
    if len(args) < 2:
        send_telegram_message(
            "Usage: /link <mac1|uid1> <mac2|uid2>\n\n"
            "Manually link two MACs to same device\n"
            "Use when auto-linking fails\n\n"
            "Example: /link 1a3a 5566"
        )
        return
    
    identifier1 = args[0]
    identifier2 = args[1]
    
    result = link_devices(identifier1, identifier2)
    send_telegram_message(result)

