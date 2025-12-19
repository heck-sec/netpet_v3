"""
HeckSec Integration - NetPet ↔ HeckSec Vault Bridge

HeckSec is a portable USB security toolkit with:
- Encrypted password vault (AES-GCM)
- WebAuthn/biometric unlock
- TOTP support
- Bookmarklet-based password fill

NetPet can:
- Detect when HeckSec USB is mounted
- Check vault API/UI status
- Sync account metadata
- Future: Remote unlock via Telegram
"""

from .vault_bridge import (
    HeckSecBridge,
    get_bridge,
    HECKSEC_WEB_PORT,
    HECKSEC_API_PORT,
)

__all__ = [
    'HeckSecBridge',
    'get_bridge',
    'HECKSEC_WEB_PORT',
    'HECKSEC_API_PORT',
]

