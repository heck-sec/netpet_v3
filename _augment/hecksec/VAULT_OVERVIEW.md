Storage Architecture Recommendation: Hybrid Approach
For maximum device compatibility while maintaining performance, I recommend a hybrid storage system:

Primary Architecture

javascript
class StorageAdapter {
  constructor() {
    this.backend = this.detectOptimalBackend();
  }
  
  detectOptimalBackend() {
    // Check capabilities in order
    if (this.canUseSQLite()) return new SQLiteBackend();
    if (this.canUseIndexedDB()) return new IndexedDBBackend();
    return new JSONBackend(); // Fallback
  }
}

Why This Works:
* SQLite for desktop/server (best performance, concurrent access)
* IndexedDB for browsers (native, encrypted at rest on many systems)
* JSON as universal fallback (works everywhere, visual for debugging)
* Settings stay in JSON regardless (easy to edit, backup)

HeckSec Vault v3 - Project Specification
Core Vision
Privacy-first password manager that replaces corporate solutions with local-first, user-controlled security.
Architecture Overview
Storage System
* Hybrid backend: Auto-selects SQLite > IndexedDB > JSON based on environment
* Split storage:
    * vault.json - Settings, themes, device registry
    * vault.db/entries.json - Encrypted password entries
* Device binding: Optional hardware fingerprint for vault access
Security Features
Primary Authentication
1. Biometric-first (default)
    * WebAuthn for fingerprint/face
    * Fallback to password only when explicitly enabled
    * Per-device biometric enrollment
2. Hardware Key Support
    * YubiKey/FIDO2 as primary unlock
    * NetPet device as custom hardware key
    * Multiple keys per vault supported
3. Emergency Access
    * Terminal-only password bypass (hidden from UI)
    * Encrypted recovery export with sensitivity filtering
    * Dead man's switch via NetPet network
Encryption Stack
* Primary: AES-GCM-256 with PBKDF2 (600k iterations)
* Key derivation: Device-specific salt + master secret
* Additional layer: Optional ChaCha20-Poly1305 for high-value entries
UI/UX Requirements
Theme System
* Dynamic theming: User-selectable colors saved in vault.json
* Fixes needed:
    * Text contrast issues (black on dark backgrounds)
    * Immediate theme persistence on selection
    * CSS variable system for consistent theming
Core Pages
* / - Initial setup/vault selection
* /unlock - Biometric/key authentication (primary interface)
* /vault - Main password grid view
* /authenticator - TOTP/2FA codes
Import/Export System
Smart Import
* Auto-detect format from:
    * Google Passwords CSV
    * Apple Keychain (when available)
    * Bitwarden/1Password exports
    * Generic CSV with column mapping UI
* Deduplication: Group passwords by domain/username
* Source tracking: Maintains import source + timestamps
Export Options
1. Filtered exports by sensitivity level (1-5 stars)
2. Emergency HTML - Self-contained viewer with password unlock
3. Plain text - Air-gapped backup option
4. Encrypted bundle - For vault migration
Distribution & Setup
Installation Methods
1. Simple:


bash
   curl -sSL https://hecksec.vault/install | bash
2. Manual:


bash
   git clone https://github.com/netpet/hecksec-vault
   cd hecksec-vault && ./setup.sh
3. Portable: Single binary/AppImage with embedded dependencies
Setup Flow
1. Choose storage location (or accept default)
2. Select authentication method (biometric recommended)
3. Optional: Register hardware keys
4. Optional: Import existing passwords
5. Done - no account creation needed
Multi-Device Sync
Local Network Sync
* Primary device runs sync server
* Secondary devices connect via Tailscale/local network
* End-to-end encrypted sync protocol
* Conflict resolution via timestamp
Device Authorization
* QR code pairing for new devices
* Device registry in vault.json
* Revokable device certificates
* Optional: Require hardware key for new device addition
Browser Extension
* Manifest V3 compatible
* Secure native messaging to local vault
* Auto-capture credentials on login
* Inline password generation
* Biometric unlock via WebAuthn
Additional Security Considerations
1. Memory protection: Clear sensitive data after use
2. Anti-forensics: Optional secure delete of old vault versions
3. Audit log: Optional activity tracking (encrypted)
4. Plausible deniability: Hidden vault feature
5. Quantum-resistant: Preparing for post-quantum crypto
Known Issues to Address
* Bitwarden extension interference with WebAuthn
* Text visibility in dark themes
* Theme persistence in encrypted vaults
* PWA installation flow
Success Metrics
* Setup time < 2 minutes
* Zero remote dependencies
* Works offline completely
* Imports 95%+ of passwords correctly
* Sub-second unlock with biometrics
This architecture gives you the best of all worlds - compatibility, security, and user control. The hybrid storage means it works everywhere while using the best available option, and the biometric-first approach with hardware key support satisfies both ease of use and paranoid security requirements.