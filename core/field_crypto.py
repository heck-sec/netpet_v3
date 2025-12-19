#!/usr/bin/env python3
"""
Field-level encryption for sensitive data in grimoire.db.
Uses Fernet (AES-128-CBC with HMAC) for simplicity.

This is NOT for passwords (those stay in HeckSec vault).
This is for account metadata like emails/usernames that shouldn't be plain text.
"""

import os
import base64
import hashlib
from pathlib import Path
from typing import Optional

# Try cryptography library, fall back to simple obfuscation
try:
    from cryptography.fernet import Fernet
    CRYPTO_AVAILABLE = True
except ImportError:
    CRYPTO_AVAILABLE = False
    print("⚠️  cryptography not installed - using basic obfuscation")

KEY_FILE = "/opt/netpet/data/.field_key"


def _get_or_create_key() -> bytes:
    """Get or create the field encryption key."""
    key_path = Path(KEY_FILE)
    
    if key_path.exists():
        return key_path.read_bytes()
    
    # Generate new key
    if CRYPTO_AVAILABLE:
        key = Fernet.generate_key()
    else:
        # Fallback: use device-specific seed
        seed = f"{os.uname().nodename}-netpet-field-key"
        key = base64.urlsafe_b64encode(hashlib.sha256(seed.encode()).digest())
    
    # Save key (chmod 600)
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_bytes(key)
    os.chmod(KEY_FILE, 0o600)
    
    return key


def _get_fernet() -> Optional['Fernet']:
    """Get Fernet instance."""
    if not CRYPTO_AVAILABLE:
        return None
    return Fernet(_get_or_create_key())


def encrypt_field(value: str) -> str:
    """
    Encrypt a field value.
    Returns: 'ENC:base64_ciphertext' or original if crypto unavailable.
    """
    if not value or not isinstance(value, str):
        return value
    
    # Already encrypted?
    if value.startswith('ENC:'):
        return value
    
    fernet = _get_fernet()
    if fernet:
        encrypted = fernet.encrypt(value.encode())
        return f"ENC:{encrypted.decode()}"
    else:
        # Basic obfuscation (NOT secure, just prevents casual reading)
        obfuscated = base64.b64encode(value.encode()).decode()
        return f"OBF:{obfuscated}"


def decrypt_field(value: str) -> str:
    """
    Decrypt a field value.
    Returns: decrypted string or original if not encrypted.
    """
    if not value or not isinstance(value, str):
        return value
    
    if value.startswith('ENC:'):
        fernet = _get_fernet()
        if fernet:
            try:
                encrypted = value[4:].encode()
                return fernet.decrypt(encrypted).decode()
            except Exception as e:
                print(f"Decryption error: {e}")
                return "[DECRYPT_ERROR]"
        return "[NO_CRYPTO]"
    
    elif value.startswith('OBF:'):
        try:
            return base64.b64decode(value[4:]).decode()
        except:
            return "[DECODE_ERROR]"
    
    # Not encrypted
    return value


def is_encrypted(value: str) -> bool:
    """Check if a value is encrypted."""
    if not value or not isinstance(value, str):
        return False
    return value.startswith('ENC:') or value.startswith('OBF:')


# Convenience functions for common fields
def encrypt_email(email: str) -> str:
    return encrypt_field(email)

def decrypt_email(email: str) -> str:
    return decrypt_field(email)

def encrypt_username(username: str) -> str:
    return encrypt_field(username)

def decrypt_username(username: str) -> str:
    return decrypt_field(username)


if __name__ == "__main__":
    # Test
    test_email = "test@example.com"
    encrypted = encrypt_field(test_email)
    decrypted = decrypt_field(encrypted)
    print(f"Original:  {test_email}")
    print(f"Encrypted: {encrypted}")
    print(f"Decrypted: {decrypted}")
    print(f"Match: {test_email == decrypted}")

