"""
NetPet Friends System

Manage hardware friends: Flipper Zero, Bruce, HackRF, YARD Stick, etc.
Friends are devices with their own UI/brain that you collaborate with.
"""

from .friend_manager import (
    pair_friend,
    get_friends,
    get_friend_by_name,
    rename_friend,
    set_friend_emoji,
    update_friend_connection,
    forget_friend,
    get_friend_identifiers,
    add_friend_identifier,
    find_friend_by_identifier,
    detect_friends_live,
    get_friends_with_status,
)

__all__ = [
    'pair_friend',
    'get_friends',
    'get_friend_by_name',
    'rename_friend',
    'set_friend_emoji',
    'update_friend_connection',
    'forget_friend',
    'get_friend_identifiers',
    'add_friend_identifier',
    'find_friend_by_identifier',
    'detect_friends_live',
    'get_friends_with_status',
]

