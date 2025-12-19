"""
Privacy Command Handler for NetPet Telegram Bot
Corporate surveillance alternatives and privacy tools

Usage:
    /privacy                - Show all privacy alternatives
    /privacy email          - Email alternatives
    /privacy search         - Search engine alternatives
    /privacy messaging      - Messaging alternatives
    /privacy storage        - Cloud storage alternatives
    /privacy browser        - Browser alternatives
    /privacy escape <corp>  - Step-by-step guide to leave a platform
"""
from typing import List, Callable

# Corporate alternatives database
ALTERNATIVES = {
    'email': {
        'title': '📧 Email Alternatives',
        'evil': ['Gmail', 'Yahoo', 'Outlook/Hotmail', 'iCloud'],
        'alternatives': [
            ('ProtonMail', 'proton.me', 'E2E encrypted, Swiss, free tier'),
            ('Tutanota', 'tutanota.com', 'E2E encrypted, German, free tier'),
            ('Mailbox.org', 'mailbox.org', 'German, €1/mo, great for custom domains'),
            ('Disroot', 'disroot.org', 'Non-profit, free, privacy-focused'),
        ],
        'aliases': [
            ('SimpleLogin', 'simplelogin.io', 'Owned by Proton, unlimited aliases'),
            ('AnonAddy', 'anonaddy.com', 'Open source, self-hostable'),
            ('Firefox Relay', 'relay.firefox.com', 'Mozilla, 5 free aliases'),
            ('DuckDuckGo Email', 'duckduckgo.com/email', 'Removes trackers'),
            ('Guerrilla Mail', 'guerrillamail.com', 'Disposable, for signups'),
        ],
        'tip': 'Use SimpleLogin for OSINT - create unique aliases per site!'
    },
    'search': {
        'title': '🔍 Search Engine Alternatives',
        'evil': ['Google Search', 'Bing'],
        'alternatives': [
            ('SearXNG', 'searx.space', 'Self-hostable, meta-search, no tracking'),
            ('DuckDuckGo', 'duckduckgo.com', 'No tracking, US-based'),
            ('Brave Search', 'search.brave.com', 'Independent index, no tracking'),
            ('Startpage', 'startpage.com', 'Google results without tracking'),
            ('Mojeek', 'mojeek.com', 'UK, truly independent crawler'),
            ('Kagi', 'kagi.com', 'Paid ($5/mo), no ads, great results'),
        ],
        'tip': 'Self-host SearXNG on Potato for ultimate privacy!'
    },
    'messaging': {
        'title': '💬 Messaging Alternatives',
        'evil': ['WhatsApp', 'Messenger', 'iMessage', 'SMS', 'Telegram'],
        'caution': ['Signal (phone number required, US-based)'],
        'alternatives': [
            ('Session', 'getsession.org', 'No phone number, onion routing, E2E'),
            ('Briar', 'briarproject.org', 'P2P, works without internet, Tor'),
            ('Element/Matrix', 'element.io', 'Federated, self-hostable, E2E'),
            ('SimpleX', 'simplex.chat', 'No identifiers at all, E2E'),
            ('Jami', 'jami.net', 'P2P, no servers, GNU project'),
        ],
        'tip': 'Session requires NO phone number - best for anonymity!'
    },
    'storage': {
        'title': '☁️ Cloud Storage Alternatives',
        'evil': ['Google Drive', 'iCloud', 'OneDrive', 'Dropbox'],
        'alternatives': [
            ('Nextcloud', 'nextcloud.com', 'Self-host on Potato! Full control'),
            ('Proton Drive', 'proton.me/drive', 'E2E encrypted, Swiss'),
            ('Syncthing', 'syncthing.net', 'P2P sync, no cloud, FOSS'),
            ('Tresorit', 'tresorit.com', 'E2E encrypted, Swiss/Hungarian'),
            ('Cryptomator', 'cryptomator.org', 'Encrypt before upload anywhere'),
        ],
        'tip': 'Use Syncthing between your devices - no cloud needed!'
    },
    'browser': {
        'title': '🌐 Browser Alternatives',
        'evil': ['Chrome', 'Edge', 'Safari (limited)'],
        'alternatives': [
            ('Firefox', 'firefox.com', 'FOSS, customizable, containers'),
            ('Brave', 'brave.com', 'Built-in ad blocking, Chromium'),
            ('LibreWolf', 'librewolf.net', 'Hardened Firefox fork'),
            ('Tor Browser', 'torproject.org', 'Ultimate anonymity'),
            ('Mullvad Browser', 'mullvad.net/browser', 'Tor tech without Tor network'),
        ],
        'tip': 'Firefox + uBlock Origin + Multi-Account Containers = 🔥'
    },
    'vpn': {
        'title': '🔒 VPN Alternatives',
        'evil': ['Free VPNs', 'Hola', 'Facebook VPN'],
        'alternatives': [
            ('Mullvad', 'mullvad.net', 'No email, anonymous, €5/mo'),
            ('ProtonVPN', 'protonvpn.com', 'Swiss, free tier, Secure Core'),
            ('IVPN', 'ivpn.net', 'Privacy-focused, audited'),
            ('Tailscale', 'tailscale.com', 'Your own mesh VPN (already using!)'),
        ],
        'tip': 'Tailscale + Pi-hole = VPN + ad blocking everywhere!'
    },
    'maps': {
        'title': '🗺️ Maps Alternatives',
        'evil': ['Google Maps', 'Apple Maps'],
        'alternatives': [
            ('OsmAnd', 'osmand.net', 'Offline maps, FOSS'),
            ('Organic Maps', 'organicmaps.app', 'Fork of Maps.me, no tracking'),
            ('OpenStreetMap', 'openstreetmap.org', 'Community-built, contribute!'),
        ],
        'tip': 'Download offline maps before trips - no tracking!'
    },
    'dns': {
        'title': '🌐 DNS Alternatives',
        'evil': ['ISP DNS', 'Google DNS (8.8.8.8)'],
        'alternatives': [
            ('Pi-hole', 'pi-hole.net', 'Already running on Pi Zero! ✅'),
            ('NextDNS', 'nextdns.io', 'Cloud Pi-hole, easy setup'),
            ('Quad9', '9.9.9.9', 'Malware blocking, non-profit'),
            ('Mullvad DNS', 'mullvad.net/dns', 'No logging, ad blocking'),
        ],
        'tip': 'Pi-hole + Tailscale = ad blocking everywhere!'
    }
}

# Escape guides for leaving corporate platforms
ESCAPE_GUIDES = {
    'google': {
        'title': '🚀 Escape Google',
        'steps': [
            '1️⃣ <b>Export your data</b>: takeout.google.com',
            '2️⃣ <b>Email</b>: Set up ProtonMail, forward Gmail',
            '3️⃣ <b>Calendar</b>: Import to Proton Calendar or Nextcloud',
            '4️⃣ <b>Drive</b>: Download & move to Proton Drive/Syncthing',
            '5️⃣ <b>Photos</b>: Download & use local storage or Nextcloud',
            '6️⃣ <b>Search</b>: Switch default to SearXNG/DuckDuckGo',
            '7️⃣ <b>Maps</b>: Install OsmAnd, download offline maps',
            '8️⃣ <b>YouTube</b>: Use FreeTube or Invidious instances',
            '9️⃣ <b>Chrome</b>: Export bookmarks, switch to Firefox',
            '🔟 <b>DNS</b>: Already done with Pi-hole! ✅',
        ],
        'time': '~2-4 hours over a weekend'
    },
    'apple': {
        'title': '🍎 Escape Apple',
        'steps': [
            '1️⃣ <b>Export contacts</b>: iCloud.com → Export vCard',
            '2️⃣ <b>Photos</b>: Download from iCloud, use Syncthing',
            '3️⃣ <b>iCloud Drive</b>: Download all, move to Nextcloud',
            '4️⃣ <b>Keychain</b>: Export to Bitwarden/HeckSec vault',
            '5️⃣ <b>Mail</b>: Set up ProtonMail, forward iCloud mail',
            '6️⃣ <b>Notes</b>: Export to Obsidian or Standard Notes',
            '7️⃣ <b>Calendar</b>: Export & import to Proton Calendar',
            '⚠️ <b>Warning</b>: Keep Apple ID for device updates',
        ],
        'time': '~3-5 hours'
    },
    'meta': {
        'title': '👤 Escape Meta/Facebook',
        'steps': [
            '1️⃣ <b>Download data</b>: Facebook Settings → Download Info',
            '2️⃣ <b>WhatsApp</b>: Export chats, switch to Session',
            '3️⃣ <b>Instagram</b>: Download data, consider Pixelfed',
            '4️⃣ <b>Messenger</b>: Export chats, move contacts to Session',
            '5️⃣ <b>Deactivate</b>: Don\'t delete yet (recovery period)',
            '6️⃣ <b>Delete</b>: After 30 days, permanently delete',
            '💡 Tell friends your new contact method first!',
        ],
        'time': '~1-2 hours + 30 day wait'
    }
}


def handle_privacy_command(args: List[str], send_msg: Callable):
    """Handle /privacy command"""

    if not args:
        # Show overview
        msg = "🛡️ <b>Privacy Liberation Guide</b>\n\n"
        msg += "<b>Categories:</b>\n"
        for key, data in ALTERNATIVES.items():
            msg += f"• /privacy {key}\n"
        msg += "\n<b>Escape Plans:</b>\n"
        msg += "• /privacy escape google\n"
        msg += "• /privacy escape apple\n"
        msg += "• /privacy escape meta\n"
        msg += "\n<i>Break free from corporate surveillance! 🔓</i>"
        send_msg(msg)
        return

    subcmd = args[0].lower()

    # Handle escape guides
    if subcmd == 'escape':
        if len(args) < 2:
            send_msg("Usage: /privacy escape <google|apple|meta>")
            return
        corp = args[1].lower()
        if corp in ESCAPE_GUIDES:
            guide = ESCAPE_GUIDES[corp]
            msg = f"{guide['title']}\n\n"
            msg += "<b>Steps:</b>\n"
            for step in guide['steps']:
                msg += f"{step}\n"
            msg += f"\n⏱️ <b>Time needed:</b> {guide['time']}"
            send_msg(msg)
        else:
            send_msg(f"❌ No escape guide for '{corp}'\nTry: google, apple, meta")
        return

    # Handle category
    if subcmd in ALTERNATIVES:
        cat = ALTERNATIVES[subcmd]
        msg = f"{cat['title']}\n\n"

        # Evil corporations
        msg += "<b>❌ Avoid:</b> " + ", ".join(cat['evil']) + "\n\n"

        # Caution (if exists)
        if 'caution' in cat:
            msg += "<b>⚠️ Caution:</b> " + ", ".join(cat['caution']) + "\n\n"

        # Alternatives
        msg += "<b>✅ Use Instead:</b>\n"
        for name, url, desc in cat['alternatives']:
            msg += f"• <b>{name}</b> ({url})\n  <i>{desc}</i>\n"

        # Aliases (for email)
        if 'aliases' in cat:
            msg += "\n<b>🎭 Email Aliases (OSINT gold!):</b>\n"
            for name, url, desc in cat['aliases']:
                msg += f"• <b>{name}</b> ({url})\n  <i>{desc}</i>\n"

        # Tip
        msg += f"\n💡 <b>Pro Tip:</b> {cat['tip']}"

        send_msg(msg)
    else:
        send_msg(f"❌ Unknown category: {subcmd}\nUse /privacy for list")
