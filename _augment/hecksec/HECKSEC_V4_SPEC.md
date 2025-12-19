# HeckSec Vault V4 - Complete Specification

> **Purpose:** This document contains EVERYTHING needed to build HeckSec Vault from scratch.
> Any AI agent or developer should be able to recreate the entire system using only this spec.

---

## 1. CORE IDENTITY

**What is HeckSec?**
- A USB-portable, offline-first password manager
- "The last password you'll ever remember"
- Zero cloud dependencies, zero accounts, zero tracking
- Works on ANY device with a browser (basic HTML)
- Designed to liberate users from corporate password managers (Google, Apple, 1Password)

**Target Users:**
- Privacy-conscious individuals
- Security researchers / hackers
- Anyone wanting to escape corporate surveillance
- Solo developers who need simple, secure credential storage

---

## 2. FILE STRUCTURE

```
/Volumes/USB321FD/HeckSec/          # USB deployment target
├── app/
│   ├── web-vault/                  # Main web application
│   │   ├── index.html              # Main vault interface (2359 lines)
│   │   ├── unlock.html             # Biometric unlock page (449 lines)
│   │   ├── authenticator.html      # TOTP/2FA codes
│   │   ├── vault.js                # Core vault logic (1029 lines)
│   │   ├── core/                   # Core modules
│   │   │   ├── crypto.js           # Encryption functions
│   │   │   ├── storage.js          # Storage adapter
│   │   │   └── profiles.js         # Multi-profile support
│   │   ├── features/               # Feature modules
│   │   │   ├── webauthn.js         # Biometric auth
│   │   │   ├── csv-import.js       # Import from other managers
│   │   │   ├── breach-check.js     # Password breach checking
│   │   │   └── header.js           # Header UI component
│   │   ├── utils/
│   │   │   └── lunar-utils.js      # Zodiac/planetary calculations
│   │   └── themes/                 # JSON theme files
│   ├── start.sh                    # Start local server
│   ├── stop.sh                     # Stop server
│   └── schema.sql                  # SQLite schema
├── data/
│   ├── vault.json                  # Encrypted entries + settings
│   ├── hecksec.db                  # SQLite database (optional)
│   ├── algorithms/                 # Encryption algorithm configs
│   │   └── algorithms.json
│   └── wordlists/                  # For password generation
│       └── wordlists.json
└── setup/                          # USB autostart scripts
    ├── install-autostart.sh
    └── USB_AUTOSTART_README.md
```

**Source Code Location:**
```
/Users/gravydesignco/Projects/_SYNC/netpet_v3/_hecksec/HeckSec/
```
> CRITICAL: Always sync changes to USB after editing source!

---

## 3. ENCRYPTION ARCHITECTURE

### Primary Encryption: AES-GCM-256
```javascript
// Key derivation
const keyMaterial = await crypto.subtle.importKey(
  'raw',
  encoder.encode(password),
  'PBKDF2',
  false,
  ['deriveBits', 'deriveKey']
);

const key = await crypto.subtle.deriveKey(
  {
    name: 'PBKDF2',
    salt: encoder.encode(salt),
    iterations: 600000,  // 600k iterations
    hash: 'SHA-256'
  },
  keyMaterial,
  { name: 'AES-GCM', length: 256 },
  false,
  ['encrypt', 'decrypt']
);
```

### Encryption Function
```javascript
async function encrypt(data, key, aad = '') {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encrypted = await crypto.subtle.encrypt(
    {
      name: 'AES-GCM',
      iv: iv,
      additionalData: encoder.encode(aad)  // AAD = origin/domain
    },
    key,
    encoder.encode(JSON.stringify(data))
  );
  return {
    iv: Array.from(iv),
    data: Array.from(new Uint8Array(encrypted))
  };
}
```

### Decryption Function
```javascript
async function decrypt(encryptedObj, key, aad = '') {
  const decrypted = await crypto.subtle.decrypt(
    {
      name: 'AES-GCM',
      iv: new Uint8Array(encryptedObj.iv),
      additionalData: encoder.encode(aad)  // MUST match encryption AAD
    },
    key,
    new Uint8Array(encryptedObj.data)
  );
  return JSON.parse(decoder.decode(decrypted));
}
```

> **CRITICAL:** AAD (Additional Authenticated Data) MUST match between encrypt/decrypt.
> If `entry.origin` changes after encryption, decryption WILL fail!

### Security Rules
- Session keys in memory ONLY (never persisted)
- Clipboard auto-wipe after 20 seconds
- Auto-lock after 10 minutes of inactivity
- No sensitive data in localStorage (only UI preferences)
- WebAuthn credentials stored in IndexedDB (sandboxed)

---

## 4. VAULT.JSON FORMAT (v3.8)

```json
{
  "version": "3.8",
  "entries": [
    {
      "id": "hs_1764736901994_t2458v8mn",
      "type": "password",
      "label": "example.com",
      "origin": "https://example.com/login",
      "username": "user@email.com",
      "notes": "[Imported from google on 12/2/2025]",
      "project": "Personal",
      "created": "2025-12-03T04:41:41.994Z",
      "modified": "2025-12-03T04:41:41.994Z",
      "encrypted": {
        "iv": [19, 238, 231, ...],
        "data": [168, 149, 96, ...]
      }
    }
  ],
  "settings": {
    "theme": "cyberpunk",
    "autoLockMinutes": 10,
    "clipboardWipeSeconds": 20
  },
  "meta": {
    "lastModified": "2025-12-16T10:30:00Z",
    "lunarContext": {
      "moonPhase": "Waning Crescent",
      "illumination": 21,
      "planetaryHour": "Saturn",
      "sunSign": "Sagittarius"
    }
  }
}
```

---

## 5. AUTHENTICATION HIERARCHY

### Priority Order (Biometric-First)
1. **WebAuthn Biometric** (fingerprint/Face ID) - DEFAULT
2. **Hardware Key** (YubiKey/FIDO2/NetPet Sprite)
3. **Master Password** - Fallback only
4. **Emergency Access** - Terminal-only, hidden from UI

### WebAuthn Implementation
```javascript
// Registration (after first password unlock)
const credential = await navigator.credentials.create({
  publicKey: {
    challenge: crypto.getRandomValues(new Uint8Array(32)),
    rp: { name: "HeckSec Vault", id: window.location.hostname },
    user: {
      id: encoder.encode(userId),
      name: "HeckSec User",
      displayName: "HeckSec User"
    },
    pubKeyCredParams: [
      { type: "public-key", alg: -7 },   // ES256
      { type: "public-key", alg: -257 }  // RS256
    ],
    authenticatorSelection: {
      authenticatorAttachment: "platform",  // Built-in biometric
      userVerification: "required"
    }
  }
});
```

### Credential Storage
- Stored in **IndexedDB** (not localStorage)
- Auto-migrates from localStorage if found
- Falls back to localStorage if IndexedDB unavailable

---

## 6. STORAGE ARCHITECTURE

### Hybrid Backend Selection
```javascript
class StorageAdapter {
  constructor() {
    this.backend = this.detectOptimalBackend();
  }

  detectOptimalBackend() {
    if (this.canUseSQLite()) return new SQLiteBackend();
    if (this.canUseIndexedDB()) return new IndexedDBBackend();
    return new JSONBackend();  // Universal fallback
  }
}
```

### Split Storage Strategy
| Data Type | Storage | Reason |
|-----------|---------|--------|
| Settings | vault.json | Easy to edit, backup |
| Themes | vault.json | Human-readable |
| Entries | vault.db OR entries.json | Performance |
| WebAuthn creds | IndexedDB | Sandboxed security |
| UI prefs | localStorage | Non-sensitive only |

---

## 7. THEME SYSTEM

### CSS Variables (Required)
```css
:root {
  --bg-primary: #0a0e27;
  --bg-secondary: #141832;
  --bg-tertiary: #1e2347;
  --text-primary: #e0e0e0;
  --text-secondary: #a0a0a0;
  --text-accent: #00ff9f;
  --accent-primary: #00ff9f;
  --accent-secondary: #00d4ff;
  --border-color: #00ff9f;
  --border-glow: rgba(0, 255, 159, 0.3);
  --shadow-color: rgba(0, 255, 159, 0.2);
}
```

### Theme Persistence
1. User selects theme → saves to localStorage (immediate)
2. On vault unlock → syncs to vault.json settings
3. On page load → reads from localStorage first, then vault.json

### Auto-Contrast Calculation
```javascript
function getContrastColor(hexColor) {
  const r = parseInt(hexColor.slice(1, 3), 16);
  const g = parseInt(hexColor.slice(3, 5), 16);
  const b = parseInt(hexColor.slice(5, 7), 16);
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.5 ? '#000000' : '#ffffff';
}
```

---

## 8. IMPORT/EXPORT

### Supported Import Formats
- Google Passwords CSV
- Chrome CSV
- Bitwarden JSON/CSV
- 1Password CSV
- LastPass CSV
- Generic CSV (with column mapping)

### Auto-Detection Logic
```javascript
function detectFormat(headers) {
  if (headers.includes('url') && headers.includes('username')) return 'google';
  if (headers.includes('login_uri')) return 'bitwarden';
  if (headers.includes('Login URL')) return '1password';
  return 'generic';
}
```

### Export Options
1. **Filtered by sensitivity** (1-5 star rating)
2. **Emergency HTML** - Self-contained viewer with password unlock
3. **Plain text** - Air-gapped backup
4. **Encrypted bundle** - For vault migration

---

## 9. KNOWN ISSUES & FIXES

### Issue: Projects View Decryption Error
**Symptom:** "Error decrypting entry" for categorized entries
**Cause:** AAD mismatch - `entry.origin` changed after encryption
**Fix:** Audit all entries, re-encrypt with consistent origin

### Issue: Modal Close Button Not Working
**Symptom:** Close button unresponsive on some entries
**Cause:** JavaScript error during decryption prevents modal from opening
**Fix:** Add try/catch with user-friendly error message

### Issue: Black Text on Dark Backgrounds
**Symptom:** Text invisible in certain themes
**Cause:** CSS variables not cascading properly
**Fix:** Use `var(--text-primary, #e0e0e0)` with fallbacks everywhere

### Issue: Bitwarden Extension Interference
**Symptom:** WebAuthn prompts hijacked by Bitwarden
**Cause:** Both use same `navigator.credentials` API
**Fix:** Use unique `rpId` or disable Bitwarden temporarily

### Issue: Enter Key Not Submitting Password
**Symptom:** Must click button to unlock
**Fix:** Add `onkeypress` handler or wrap in `<form>`
```html
<input type="password" onkeypress="if(event.key==='Enter')unlockWithPassword()">
```

---

## 10. ZODIAC/LUNAR SYSTEM

### Purpose
- Adds personality and context to the vault
- Tracks when entries were created/modified in astrological context
- Optional feature - can be disabled

### Calculations (lunar-utils.js)

**Moon Phase:**
```javascript
function getMoonPhase() {
  const jd = /* Julian date calculation */;
  const phase = ((jd - 2451550.1) / 29.530588853) % 1;
  const illumination = (1 - Math.cos(phase * 2 * Math.PI)) / 2;

  // Phase names based on position in cycle
  if (phase < 0.0625 || phase >= 0.9375) return "New Moon";
  else if (phase < 0.1875) return "Waxing Crescent";
  // ... etc
}
```

**Planetary Hour (Chaldean Order):**
```javascript
const chaldeanOrder = ["Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon"];
const dayRulers = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"];
// Each day starts with its ruler, then follows Chaldean order
```

**Sun Sign:**
```javascript
const zodiacDates = [
  { sign: "Capricorn", start: [12, 22] },
  { sign: "Aquarius", start: [1, 20] },
  // ... etc
];
```

---

## 11. NETPET INTEGRATION

### Sprite (T-Dongle) Communication
- BLE protocol for secure vault access
- Device acts as hardware key
- Can display TOTP codes on LCD

### Telegram Bot Commands
```
/vault status     - Check vault health
/vault backup     - Trigger encrypted backup
/vault sync       - Sync to NetPet network
```

### MQTT Topics
```
netpet/hecksec/unlock    - Unlock events
netpet/hecksec/backup    - Backup triggers
netpet/hecksec/sync      - Sync requests
```

---

## 12. MULTI-DEVICE SYNC

### Architecture
1. **Primary device** runs sync server
2. **Secondary devices** connect via Tailscale/local network
3. **End-to-end encrypted** sync protocol
4. **Conflict resolution** via timestamp (last-write-wins)

### Device Authorization
- QR code pairing for new devices
- Device registry in vault.json
- Revokable device certificates
- Optional: Require hardware key for new device addition

---

## 13. BROWSER EXTENSION (Future)

### Requirements
- Manifest V3 compatible
- Secure native messaging to local vault
- Auto-capture credentials on login
- Inline password generation
- Biometric unlock via WebAuthn

### Communication Flow
```
Extension → Native Host → Local Vault Server → vault.json
```

---

## 14. SECURITY CHECKLIST

### Must Have
- [ ] AES-GCM-256 encryption
- [ ] PBKDF2 with 600k+ iterations
- [ ] Session keys in memory only
- [ ] Clipboard auto-wipe
- [ ] Auto-lock timeout
- [ ] No sensitive data in localStorage
- [ ] WebAuthn for biometrics

### Should Have
- [ ] Hardware key support
- [ ] Audit logging (encrypted)
- [ ] Memory protection (clear after use)
- [ ] Device binding

### Nice to Have
- [ ] Plausible deniability (hidden vault)
- [ ] Dead man's switch
- [ ] Quantum-resistant crypto prep

---

## 15. SUCCESS METRICS

| Metric | Target |
|--------|--------|
| Setup time | < 2 minutes |
| Unlock time (biometric) | < 1 second |
| Import accuracy | 95%+ |
| Offline capability | 100% |
| Remote dependencies | 0 |

---

## 16. DEVELOPMENT WORKFLOW

### Source → USB Sync
```bash
# After editing source
rsync -av /Users/gravydesignco/Projects/_SYNC/netpet_v3/_hecksec/HeckSec/ /Volumes/USB321FD/HeckSec/
```

### Testing
1. Open `/Volumes/USB321FD/HeckSec/app/web-vault/index.html` in browser
2. Or run `./start.sh` for local server

### Debugging
- Check browser console for JavaScript errors
- Verify vault.json is valid JSON
- Check IndexedDB in DevTools → Application

---

## 17. QUICK REFERENCE

### Key Files to Edit
| Feature | File |
|---------|------|
| Main UI | `index.html` |
| Vault logic | `vault.js` |
| Encryption | `core/crypto.js` |
| Biometrics | `features/webauthn.js` |
| Import | `features/csv-import.js` |
| Themes | `themes/*.json` |
| Zodiac | `utils/lunar-utils.js` |

### Important Functions
| Function | Location | Purpose |
|----------|----------|---------|
| `encrypt()` | vault.js:85 | Encrypt data with AES-GCM |
| `decrypt()` | vault.js:103 | Decrypt data with AES-GCM |
| `viewEntry()` | vault.js:433 | Open entry modal |
| `closeModal()` | vault.js:479 | Close entry modal |
| `renderProjectsView()` | vault.js:892 | Render project cards |
| `getMoonPhase()` | lunar-utils.js:95 | Calculate moon phase |
| `getPlanetaryHour()` | lunar-utils.js:175 | Calculate planetary hour |

---

*Last Updated: December 16, 2025*
*Version: 4.0*
```

