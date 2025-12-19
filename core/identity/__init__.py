"""
NetPet Identity System

Handles persistent device identity via anchors.
MAC addresses and IPs are just attributes - the ANCHOR is the identity.
"""

from .anchor_manager import (
    create_anchor,
    get_anchor_by_uid,
    get_anchor_by_identifier,
    link_identifier_to_anchor,
    resolve_device_identity,
    generate_uid,
)

from .usb_identity import USBIdentity
from .device_resolver import DeviceResolver, resolve_device, get_resolver

__all__ = [
    'create_anchor',
    'get_anchor_by_uid',
    'get_anchor_by_identifier',
    'link_identifier_to_anchor',
    'resolve_device_identity',
    'generate_uid',
    'USBIdentity',
    'DeviceResolver',
    'resolve_device',
    'get_resolver',
]

