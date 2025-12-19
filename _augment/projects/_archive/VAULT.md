The HeckSec Vault is an offline-first password + TOTP + secrets manager that runs from a USB device and exposes a local Node.js server. It is designed to be unlocked using high-security authentication methods, including WebAuthn (Face ID / Touch ID / Windows Hello), master password, TOTP fallback, and optionally Telegram-delivered approval links.
The vault is architected around Local Execution, Zero Cloud Sync, and Device-Assisted Authentication.

1. Components
1.1 Vault Server (Node.js)
* Runs locally from the USB or the Potato server.
* Exposes a local or Tailscale-accessible domain (e.g., https://vault.hecksec).
* Handles:
    * Reading encrypted vault.json
    * Unlocking vault (in-memory only)
    * Managing unlock sessions
    * Serving Web UI and API
    * Verifying WebAuthn assertions
    * Processing password/TOTP fallback authentication
1.2 Vault File (vault.json)
* Encrypted JSON file stored on USB.
* Contains passwords, TOTP seeds, notes, and metadata.
* Contains an encrypted vault master key, which is protected by:
    * WebAuthn-wrapped secret(s)
    * Optional master password-based encryption
    * Optional recovery codes
1.3 Phone Authenticator
* User’s phone serves as a trusted WebAuthn device.
* Unlocks the vault remotely by using:
    * WebAuthn (Face ID / Touch ID)
    * Local browser session
    * Secure origin: https://vault.hecksec
1.4 Telegram Bot (Optional)
* Not used for authentication.
* Only used to deliver approval links to phone.
* Cannot unlock vault on its own.
* Used for convenience, not as a security factor.

2. Authentication Methods Supported
2.1 WebAuthn (Primary)
* Forms the primary unlock method.
* User registers one or more WebAuthn credentials during setup:
    * Phone (Face ID)
    * Desktop (Touch ID / Windows Hello)
* WebAuthn provides cryptographic unlock of the vault master key.
* Works locally or remotely through a secure URL.
2.2 Master Password (Secondary or Fallback)
* Long-form passphrase chosen by the user.
* Used to decrypt a fallback encrypted version of the master key.
* Required in:
    * Emergency access
    * Device loss
    * Recovery mode
    * High-security configurations
2.3 TOTP (Optional Fallback)
* User may store a special “vault unlock TOTP secret” ONLY on a separate device (phone).
* Never stored inside vault.json.
* Used:
    * As part of fallback two-factor unlock
    * For password + TOTP fallback authentication
2.4 Telegram Code (Low-security Optional Fallback)
* Telegram may deliver a one-time code to supplement password (never alone).
* This option is allowed but tagged as “low-security: user responsibility.”
* Cannot be used by itself to unlock the vault.

3. Unlocking Methods (Full Flows)
3.1 Local Unlock (On Device With Biometric Support)
1. User opens http://localhost:3007.
2. Vault UI prompts: “Unlock with WebAuthn”.
3. Browser triggers WebAuthn → biometric prompt.
4. Successful assertion decrypts vault master key.
5. Vault unlocks.
3.2 Remote Unlock Using Phone (When Computer Has No Local Auth)
1. User opens vault on any computer: https://vault.hecksec.
2. Vault server starts a pending unlock session and generates a one-time token.
3. Server displays:
    * QR code with unlock URL
    * Or sends a Telegram link
4. User taps/opens link on their phone.
5. Phone opens https://vault.hecksec/remote-approve?token=<id>.
6. Phone performs WebAuthn → Face ID.
7. Server verifies WebAuthn and marks session as approved.
8. Vault decrypts (server-side) and desktop session unlocks.
3.3 Fallback Unlock (Password + TOTP)
Used when all WebAuthn credentials are unavailable.
Flow:
1. User enters master password.
2. Vault prompts for TOTP from external authenticator (phone/Aegis/Google Auth).
3. If both match, a fallback-encrypted master key is unlocked.
4. Vault decrypts.
3.4 Fallback Unlock (Password + Telegram Code)
Low security mode:
1. User enters master password.
2. Vault sends one-time code via Telegram.
3. User enters Telegram code.
4. Vault unlocks fallback-encrypted key.

4. Security Model
4.1 Master Key Wrapping
Vault master key is wrapped multiple times:
* WebAuthn encryption (primary)
* Password-based encryption (fallback)
* Optional TOTP-gated unlock
* Optional Telegram-gated unlock (warning: low security)
Unlocking must satisfy one of:
* WebAuthn success
* Password + TOTP
* Password + Telegram Code
4.2 Remote Unlock Safety Requirements
To prevent backdoor conditions:
* Vault server must verify that:
    * Unlock token matches a pending session
    * WebAuthn assertion is from a registered device
    * Token is one-time use
    * Token expires within minutes
* Telegram ONLY carries links, never authorization data.
* Vault must not unlock solely by Telegram or link clicks.
4.3 No Secrets Ever Sent Over Telegram
Only the unlock URL is sent, never:
* TOTP seeds
* Passwords
* WebAuthn data
* Vault contents

5. Setup Flow (User Onboarding)
During setup the vault will guide the user to:
1. Create a master password.
2. Load or generate the vault.json file.
3. Register WebAuthn credentials (phone + desktop).
4. Choose allowed authentication methods:
    * WebAuthn only (recommended)
    * WebAuthn + Password
    * Password + TOTP fallback
    * Password + Telegram code fallback (optional)
5. Confirm via test unlock.
6. Save vault.json encrypted.
7. System ready.

6. Unlock Policy Configuration
User chooses one of:
Mode A: Secure & Easy (Recommended)
* WebAuthn for primary unlock
* Master password as fallback
* TOTP optional
Mode B: Hardened
* WebAuthn required
* Password + TOTP mandatory for fallback
* Telegram fallback disabled
Mode C: User Choice Flexible
* WebAuthn primary
* Any two methods from: (Password, TOTP, Telegram code)
* Vault enforces 2-factor minimum for fallback

7. Execution Notes for Augment
Server Responsibilities
* Serve static UI
* Load encrypted vault file
* Handle authentication flows
* Maintain unlock session state
* Decrypt master key safely
* Deliver decrypted data only after valid unlock
* Keep decrypted vault in memory only
* Auto-lock after inactivity timeout
* Re-lock if server restarts
Client UI Responsibilities
* List available authentication methods
* Trigger WebAuthn calls
* Handle QR scanning / approval links
* Display fallback flow
* Display vault contents after unlock
