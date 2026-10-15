# External Drive & Vault Setup Guide

This document describes how OmniDash integrates with an external storage drive, ensures mechanical HDD longevity without spin-down latency, and manages offline states gracefully.

---

## 1. Architecture Overview

OmniDash Vault is designed to store documents, notes, syllabi, and reference materials on an external storage volume (e.g., external mechanical USB hard drive or SSD), while keeping local project fallback (`user_vault/`) when no external drive is attached.

- **Expected Path Layout**: `<drive_mount>/omnidash/vault` (e.g. `/run/media/insan/Server/omnidash/vault`)
- **Sentinel File**: `.omnidash_vault` placed at the root of the vault directory marks it as a verified OmniDash vault.
- **Heartbeat File**: `.heartbeat` periodically updated by systemd timer to prevent mechanical drive sleep.
- **Zero Stored Passwords**: Full disk encryption (LUKS / VeraCrypt) is unlocked strictly by the OS (via udisks2, PAM, or keyfile on boot). OmniDash never handles or stores disk encryption credentials.

---

## 2. Configuration

### Option A: Environment Variable
Set `OMNIDASH_VAULT_DIR` in your `.env` or systemd service environment:
```bash
OMNIDASH_VAULT_DIR=/run/media/insan/Server/omnidash/vault
```

### Option B: Runtime `config.json`
Configure the path via the API or directly in `data/runtime/config.json`:
```json
{
  "vault_dir": "/run/media/insan/Server/omnidash/vault"
}
```

---

## 3. Graceful Offline Handling

When the external drive is unmounted, locked, or physically detached:
1. `is_vault_mounted()` detects that the mount directory or sentinel file is absent.
2. All Vault API endpoints (`/api/vault/*`) immediately return **HTTP 503 Service Unavailable** (never 500 internal server error).
3. The `/drive` page renders normally with an amber **"Vault Drive Offline"** banner and disabled action controls.
4. **No other page breaks**: The Dashboard, Arena (Timer, Zetamac, Typing, Puzzles), Profile, and Reference continue running uninterrupted.
5. The full-text search index preserves indexed entries without deleting them during an offline state.

---

## 4. Keeping Mechanical HDDs Awake (Preventing Spin-Down Latency)

Mechanical hard drives often suffer from a 4-8 second spin-up latency if idle for more than 5-10 minutes.

### 4.1 Systemd Heartbeat Timer
OmniDash includes a heartbeat script and systemd timer that touches `<vault_dir>/.heartbeat` every 3 minutes:

```bash
# Copy unit files
sudo cp scripts/omnidash-keepawake.service /etc/systemd/system/
sudo cp scripts/omnidash-keepawake.timer /etc/systemd/system/

# Reload systemd and enable timer
sudo systemctl daemon-reload
sudo systemctl enable --now omnidash-keepawake.timer

# Check status
systemctl status omnidash-keepawake.timer
```

### 4.2 Linux `hdparm` Power Management
Disable aggressive APM (Advanced Power Management) spin-down on the drive:
```bash
# Identify device (e.g. /dev/sda)
lsblk

# Disable APM spindown (255 = disabled, -S 0 = spindown timeout disabled)
sudo hdparm -B 255 -S 0 /dev/sda
```

### 4.3 `noatime` Mount Option
Ensure the filesystem in `/etc/fstab` or udisks mount options uses `noatime` to avoid unnecessary access time write churn:
```
UUID=... /run/media/insan/Server ext4 defaults,noatime 0 2
```
