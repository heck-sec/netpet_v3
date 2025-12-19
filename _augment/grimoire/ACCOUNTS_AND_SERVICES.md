# Accounts & Services System 🔐

Account migration is Phase 1 of NetPet's PERSONAL_SECURITY_GUARDIAN mission - liberating users from corporate surveillance (Google, Apple, etc).

---

## Current Implementation

### Database Tables (in grimoire.db)
- `accounts` - Stores account entries
- `service_categories` - Groups services by type

### Commands
- `/account add -u <user> -p <pass> -w <website> -t <tag> -P <project>`
- `/account list [tag]`
- `/account show <id>`
- `/account rm <id>`

---

## Future Vision

### Account Inventory Tracking
- Import from browser/password manager
- Track MFA status (none, SMS, TOTP, hardware key)
- Migration status (not started, in progress, complete)
- Risk level (exposed in breach, weak password, no MFA)

### Migration Workflow
1. **Audit** - Import and categorize all accounts
2. **Prioritize** - Identify high-risk (no MFA, reused passwords)
3. **Migrate** - Move to privacy-respecting alternatives
4. **Secure** - Add MFA, generate strong passwords
5. **Verify** - Confirm account is secured

### Service Categories
- Critical (bank, email, government)
- Social (social media, forums)
- Shopping (Amazon, stores)
- Work (employer, clients)
- Entertainment (streaming, gaming)
- Infrastructure (hosting, domains)

### Privacy Migration Targets
| From | To |
|------|-----|
| Gmail | ProtonMail, Tutanota |
| Google Drive | Nextcloud, Syncthing |
| Chrome | Firefox, Brave |
| Google Authenticator | Aegis, Bitwarden TOTP |
| iCloud | Self-hosted sync |

---

## Integration Points

### HeckSec Vault
- Encrypted storage separate from grimoire.db
- Uses SQLCipher for at-rest encryption
- Profile-based access control

### Gamification
- XP for securing accounts (+25 XP for MFA)
- XP for successful migration (+50 XP)
- Achievement: "Liberator" - Migrate 5 accounts off Google
- Achievement: "Paranoid" - Enable MFA on 10 accounts

### AI Assistant
- Suggest migration paths
- Identify breach exposure
- Generate security reports

