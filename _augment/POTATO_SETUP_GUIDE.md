# New Potato Setup Guide

**Date:** 2025-12-13
**Status:** Scout (Potato #2) ONLINE via WiFi (Panda MediaTek MT7610U)

---

## Current Situation

### ✅ Potato #1 "lepotato" (Working)
- **IP:** 192.168.1.203
- **Tailscale:** 100.72.32.3
- **Status:** Fully operational with NetPet
- **Hostname:** lepotato
- **OS:** Armbian 25.8.1 bookworm
- **Services:** All NetPet services running
- **Docker:** foundation, spellbook, crown_mqtt, portainer, watchtower, dozzle

### ✅ Potato #2 "Scout" (Working)
- **WiFi IP:** 192.168.1.201
- **Tailscale:** 100.124.57.29
- **Status:** Online via Panda WiFi
- **Hostname:** scout
- **OS:** Armbian 25.5.1 bookworm (kernel 6.12.28-current-meson64)
- **WiFi Adapter:** Panda PAU09 (MediaTek MT7610U) - `wlx9cefd5f95de2`

---

## WiFi Adapter Reference

### Panda PAU09 (MediaTek MT7610U)
- **USB ID:** `0e8d:7610`
- **Interface:** `wlx9cefd5f95de2`
- **Bands:** 2.4GHz + 5GHz ✅
- **Firmware:** `firmware-misc-nonfree`
- **Driver:** `mt76x0u`

### Ralink RT5370
- **USB ID:** `148f:5370`
- **Interface:** `wlx000ca110610a`
- **Bands:** 2.4GHz ONLY ⚠️
- **Firmware:** `firmware-misc-nonfree`
- **Driver:** `rt2800usb`

**Note:** The home network "skynet" is 5GHz only, so only the Panda can connect to it.

---

## Quick Setup (New Device)

When setting up a NEW Potato with NetPet files, run:

```bash
# After copying NetPet files to /opt/netpet/
cd /opt/netpet/deploy
./setup_new_potato.sh
```

This automatically:
1. Installs all WiFi firmware (MediaTek, Ralink, Realtek, Atheros)
2. Installs Python dependencies
3. Sets up systemd services
4. Connects to skynet WiFi (default)
5. Saves WiFi credentials for future auto-connect

### Custom WiFi Setup

```bash
# Connect to a different network
./setup_new_potato.sh -s "YourSSID" -p "YourPassword"

# Include Tailscale setup
./setup_new_potato.sh --tailscale

# Just install firmware, don't configure WiFi
./setup_wifi.sh --firmware-only
```

### Saved WiFi Networks

Networks are saved in `/opt/netpet/data/wifi_networks.conf` and will auto-connect on boot.

---

## Troubleshooting WiFi

### WiFi Adapter Not Showing Up

If your WiFi adapter shows in `lsusb` but NOT in `ip link show`:

```bash
# 1. Install firmware
apt install firmware-misc-nonfree

# 2. Reload driver (for MediaTek/Panda)
rmmod mt76x0u
modprobe mt76x0u

# 3. Check again
ip link show
```

### Which Adapter is Which?

```bash
# Show all USB devices
lsusb | grep -i "wifi\|wireless\|mediatek\|ralink"

# MediaTek (Panda) = 0e8d:7610
# Ralink RT5370 = 148f:5370
```

---

## Manual Setup Steps

### Option 1: Physical Access (Recommended)

If you have keyboard/monitor or serial console access:

```bash
# 1. Login locally
# 2. Check SSH service
systemctl status ssh
systemctl start ssh
systemctl enable ssh

# 3. Check network
ip addr show
# Note the actual IP address

# 4. Fix network if needed
armbian-config
# Go to: Network -> Interfaces -> eth0
# Set to: DHCP or Static IP

# 5. Test SSH
ssh root@localhost
# If that works, try from your Mac

# 6. Check firewall
ufw status
# If enabled, allow SSH:
ufw allow 22/tcp
```

### Option 2: Use Working Potato to Access

If the new Potato is on the same network and you can access it via the working Potato:

```bash
# From your Mac, SSH to working Potato
sshpass -p "0pH@n1m" ssh root@192.168.1.203

# From working Potato, try to access new one
ping 192.168.1.180
ssh root@192.168.1.180
# (May work if on same subnet)
```

### Option 3: Reinstall Network Settings

If network is completely broken:

```bash
# On the new Potato (physical access)
# 1. Backup current config
cp /etc/network/interfaces /etc/network/interfaces.backup

# 2. Create basic DHCP config
cat > /etc/network/interfaces <<EOF
source /etc/network/interfaces.d/*

auto lo
iface lo inet loopback

auto eth0
iface eth0 inet dhcp
EOF

# 3. Restart networking
systemctl restart networking
# Or reboot
```

---

## After SSH is Working

Once you can SSH to the new Potato, sync NetPet from the working one:

```bash
# From your Mac
cd /Users/gravydesignco/Projects/_SYNC/netpet_v3
./scripts/sync_to_new_potato.sh
```

This will:
1. Copy all NetPet files from Potato #1 to Potato #2
2. Set up permissions
3. Install dependencies
4. Create necessary directories

---

## Manual Setup (If Sync Script Fails)

### 1. Copy Files Manually

```bash
# From your Mac
cd /Users/gravydesignco/Projects/_SYNC/netpet_v3

# Create tar on working Potato and stream to new one
sshpass -p "0pH@n1m" ssh root@192.168.1.203 \
  "cd /opt && tar czf - netpet/" | \
sshpass -p "0pH@n1m" ssh root@192.168.1.180 \
  "cd /opt && tar xzf -"
```

### 2. Set Up Services

```bash
# SSH to new Potato
sshpass -p "0pH@n1m" ssh root@192.168.1.180

# Copy service files
cd /opt/netpet/services
cp *.service /etc/systemd/system/

# Reload systemd
systemctl daemon-reload

# Enable and start services
systemctl enable netpet-telegram
systemctl enable netpet-passive-monitor
systemctl enable netpet-health
# ... etc for other services

systemctl start netpet-telegram
```

### 3. Configure Network (Static IP)

If you want to set a static IP (like the working Potato uses 192.168.1.203):

```bash
# Edit network config
nano /etc/network/interfaces

# Add:
auto eth0
iface eth0 inet static
    address 192.168.1.XXX  # Choose an IP
    netmask 255.255.255.0
    gateway 192.168.1.1
    dns-nameservers 8.8.8.8 1.1.1.1

# Restart networking
systemctl restart networking
```

### 4. Set Up Tailscale

```bash
# Install Tailscale (if not installed)
curl -fsSL https://tailscale.com/install.sh | sh

# Connect
tailscale up

# Note the Tailscale IP for future reference
tailscale status
```

---

## Verification

After setup, verify everything works:

```bash
# Run diagnostic
cd /Users/gravydesignco/Projects/_SYNC/netpet_v3
./scripts/diagnose_potatoes.sh

# Check services on new Potato
sshpass -p "0pH@n1m" ssh root@192.168.1.180 \
  "systemctl list-units --type=service | grep netpet"

# Test Telegram bot
# Send /help in Telegram
```

---

## Troubleshooting

### SSH Still Not Working

1. **Check if SSH is installed:**
   ```bash
   # On new Potato (physical access)
   which sshd
   apt-get install openssh-server
   ```

2. **Check SSH config:**
   ```bash
   # On new Potato
   nano /etc/ssh/sshd_config
   # Make sure: PermitRootLogin yes
   # Make sure: PasswordAuthentication yes
   systemctl restart ssh
   ```

3. **Check if port 22 is listening:**
   ```bash
   # On new Potato
   netstat -tlnp | grep 22
   # Or
   ss -tlnp | grep 22
   ```

### Network Issues

1. **Check actual IP:**
   ```bash
   # On new Potato (physical access)
   ip addr show
   # Or
   hostname -I
   ```

2. **Reset network:**
   ```bash
   # On new Potato
   systemctl restart networking
   # Or
   ifdown eth0 && ifup eth0
   ```

3. **Use armbian-config:**
   ```bash
   # On new Potato
   armbian-config
   # Network -> Interfaces -> eth0
   ```

---

## Files Created

- `scripts/diagnose_potatoes.sh` - Check both Potatoes
- `scripts/fix_new_potato_ssh.sh` - Diagnose SSH issues
- `scripts/sync_to_new_potato.sh` - Copy NetPet from working to new

---

## Next Steps

1. **Fix SSH on new Potato** (physical access required)
2. **Run sync script** to copy NetPet
3. **Configure network** (static IP or DHCP)
4. **Set up Tailscale** for remote access
5. **Start services** and verify everything works

---

## Notes

- The working Potato (#1) is fully operational at 192.168.1.203
- All NetPet services are running on Potato #1
- Database (grimoire.db) is intact on Potato #1
- Docker containers are running on Potato #1
- New Potato (#2) needs full setup from scratch or sync from #1


