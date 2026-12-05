# External Drive & Vault Setup Guide

This document describes how OmniDash integrates with an external storage volume (e.g. 300 GB mechanical HDD / SSD), ensures mechanical drive longevity without spin-down latency, handles offline states gracefully, and mirrors Google Drive folders for automated offline backup.

---

## 1. Architecture Overview

OmniDash Vault stores documents, syllabi, code snippets, and study materials on an external storage volume while maintaining a local project fallback (`user_vault/`) if the drive is detached.

- **Primary Vault Mount Path**: `/run/media/insan/Server/omnidash/vault` (298.1 GB `WDC WD3200BEV` on LUKS-encrypted ext4)
- **Local Fallback**: `/home/insan/omnidash/user_vault`
- **Sentinel Verification**: `.omnidash_vault` placed at the root of the vault directory marks it as a valid OmniDash vault.
- **Keep-Awake Heartbeat**: Periodic `.heartbeat` file updates prevent mechanical drive spin-down latency.
- **Zero Stored Passwords**: Full-disk encryption (LUKS / VeraCrypt) is unlocked strictly by the host OS (via `udisks2` / PAM / keyfile on boot). OmniDash never handles or stores disk encryption credentials.

---

## 2. Configuration

### Option A: Runtime `config.json` (Recommended)
Configure the path via the API or directly in `data/runtime/config.json`:
```json
{
  "vault_dir": "/run/media/insan/Server/omnidash/vault"
}
```

### Option B: Environment Variable Override
Set `OMNIDASH_VAULT_DIR` in your `.env` or systemd service environment:
```bash
OMNIDASH_VAULT_DIR=/run/media/insan/Server/omnidash/vault
```

---

## 3. Graceful Offline Handling

When the external drive is unmounted, locked, or physically detached:
1. `is_vault_mounted()` detects that the mount directory or sentinel file is absent.
2. All Vault API endpoints (`/api/vault/*`) immediately return **HTTP 503 Service Unavailable** (never a 500 error).
3. The `/drive` page renders normally with an amber **"Vault Drive Offline"** indicator and disabled controls.
4. **Zero Disruption**: The Dashboard, Arena (Timer, Zetamac, Typing, Puzzles), Profile, and Reference continue running uninterrupted.
5. SQLite FTS5 search preserves indexed entries without deleting them during temporary offline states.

---

## 4. Mechanical HDD Keep-Awake Optimization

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
Ensure the filesystem in `/etc/fstab` uses `noatime` to avoid unnecessary access time write churn:
```
UUID=0dad202f-fd25-4f8f-9e7f-ba5d74aa5bb4 /run/media/insan/Server ext4 defaults,noatime 0 2
```

---

## 5. Google Drive to Vault Automated Backup (rclone)

To automatically mirror designated Google Drive folders (e.g. college lecture slides, notes, assignments) directly into the 300 GB external drive:

### Step 5.1: Install and Configure rclone
```bash
sudo apt-get install -y rclone
rclone config
```
1. Press `n` for New remote $\rightarrow$ name it `gdrive`.
2. Select `drive` (Google Drive).
3. Set Scope to `drive.readonly` (recommended for one-way backup) or `drive` (for 2-way sync).
4. (Optional) Set `root_folder_id` if syncing only a specific Google Drive folder.
5. Follow the browser prompt to authorize access.

### Step 5.2: Create Systemd Sync Service (`~/.config/systemd/user/omnidash-gdrive-sync.service`)
```ini
[Unit]
Description=OmniDash Google Drive to External Vault Sync
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/rclone sync gdrive: /run/media/insan/Server/omnidash/vault/GDrive_Backup \
    --fast-list \
    --drive-export-formats pdf,docx \
    --exclude ".*" \
    --transfers 4 \
    --log-file /home/insan/omnidash/data/runtime/gdrive_sync.log
```

### Step 5.3: Create Systemd Timer (`~/.config/systemd/user/omnidash-gdrive-sync.timer`)
```ini
[Unit]
Description=Trigger Google Drive Vault Backup Every 30 Minutes

[Timer]
OnBootSec=5min
OnUnitActiveSec=30min
Persistent=true

[Install]
WantedBy=timers.target
```

### Step 5.4: Enable and Test
```bash
systemctl --user daemon-reload
systemctl --user enable --now omnidash-gdrive-sync.timer

# Run an immediate manual sync test:
systemctl --user start omnidash-gdrive-sync.service
```
Synced files will immediately appear under the `/drive` browser in OmniDash and are automatically indexed by the FTS5 search engine.
