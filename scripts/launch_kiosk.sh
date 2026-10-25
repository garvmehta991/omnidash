#!/usr/bin/env bash
# ==============================================================================
# OmniDash Kiosk Launch & Toggle Controller
# Prevents duplicate browser instances, memory exhaustion, and OS lockups.
# Safe for rapid keyboard shortcuts (Super+K / Ctrl+Alt+K) and boot autostart.
# ==============================================================================
set -euo pipefail

LOCKFILE="/tmp/omnidash_kiosk_launch.lock"
PIDFILE="/tmp/omnidash_kiosk.pid"
LAST_LAUNCH_FILE="/tmp/omnidash_kiosk.last_launch"
PROFILE_DIR="${HOME}/snap/firefox/common/.mozilla/firefox/omnidash-kiosk"
PROFILES_INI="${HOME}/snap/firefox/common/.mozilla/firefox/profiles.ini"
DEFAULT_PROFILE_DIR="${HOME}/snap/firefox/common/.mozilla/firefox/default"

# 1. Early high-resolution debounce (2000ms threshold)
NOW_MS=$(date +%s%3N)
LAST_TIME_MS=$(cat "$LAST_LAUNCH_FILE" 2>/dev/null || echo 0)
DIFF_MS=$((NOW_MS - LAST_TIME_MS))
if [ "$DIFF_MS" -ge 0 ] && [ "$DIFF_MS" -lt 2000 ]; then
    exit 0
fi

# 2. Non-blocking atomic lock to serialize execution
exec 200>"$LOCKFILE"
if ! flock -n 200; then
    exit 0
fi

# Update last launch timestamp immediately under lock
date +%s%3N > "$LAST_LAUNCH_FILE"

# Function to find all Firefox PIDs running the omnidash-kiosk profile
get_kiosk_pids() {
    local pids=""
    if [ -f "$PIDFILE" ]; then
        local kpid
        kpid=$(cat "$PIDFILE" 2>/dev/null || true)
        if [ -n "$kpid" ] && kill -0 "$kpid" 2>/dev/null; then
            pids="$kpid"
        fi
    fi
    for pid in $(pgrep -f "firefox.*omnidash-kiosk" 2>/dev/null || true); do
        if [ "$pid" != "$$" ] && [[ ! " $pids " =~ " $pid " ]]; then
            pids="${pids:+$pids }$pid"
        fi
    done
    for pid in $(pgrep -f "firefox.*OmniDashKiosk" 2>/dev/null || true); do
        if [ "$pid" != "$$" ] && [[ ! " $pids " =~ " $pid " ]]; then
            pids="${pids:+$pids }$pid"
        fi
    done
    echo "$pids"
}

RUNNING_PIDS=$(get_kiosk_pids)

# 3. Toggle behavior: If kiosk is running, terminate it cleanly and exit
if [ -n "$RUNNING_PIDS" ]; then
    rm -f "$PIDFILE" "$PROFILE_DIR/lock" "$PROFILE_DIR/.parentlock"
    for pid in $RUNNING_PIDS; do
        kill -TERM "$pid" 2>/dev/null || true
    done
    sleep 0.3
    for pid in $RUNNING_PIDS; do
        kill -9 "$pid" 2>/dev/null || true
    done
    exit 0
fi

# 4. Launch sequence: Kiosk is NOT running, proceed to launch
rm -f "$PIDFILE" "$PROFILE_DIR/lock" "$PROFILE_DIR/.parentlock"

# Ensure dedicated kiosk profile directory and standard default directory exist
mkdir -p "$PROFILE_DIR" "$DEFAULT_PROFILE_DIR"

# Write dedicated, lightweight Firefox preferences
cat <<'EOF' > "$PROFILE_DIR/user.js"
user_pref("browser.startup.homepage", "http://localhost:5000");
user_pref("browser.startup.page", 1);
user_pref("browser.sessionstore.enabled", false);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.sessionstore.max_resumed_crashes", 0);
user_pref("browser.sessionstore.max_tabs_undo", 0);
user_pref("browser.sessionstore.max_windows_undo", 0);
user_pref("toolkit.startup.max_resumed_crashes", -1);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("trailhead.firstrun.didSeeAboutWelcome", true);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("datareporting.healthreport.uploadEnabled", false);
user_pref("toolkit.telemetry.enabled", false);
user_pref("toolkit.telemetry.unified", false);
user_pref("browser.cache.disk.enable", false);
user_pref("browser.cache.memory.enable", true);
user_pref("browser.cache.memory.capacity", 32768);
user_pref("browser.sessionhistory.max_entries", 2);
user_pref("fission.autostart", false);
user_pref("dom.ipc.processCount", 1);
user_pref("extensions.pocket.enabled", false);
user_pref("browser.tabs.warnOnClose", false);
user_pref("browser.warnOnQuitShortcut", false);
EOF

# Ensure profiles.ini NEVER prompts for profiles (StartWithLastProfile=1 always)
if [ ! -f "$PROFILES_INI" ] || ! grep -q "omnidash-kiosk" "$PROFILES_INI" 2>/dev/null; then
    cat <<'EOF' > "$PROFILES_INI"
[Profile0]
Name=default
IsRelative=1
Path=default
Default=1

[Profile1]
Name=omnidash-kiosk
IsRelative=1
Path=omnidash-kiosk
Default=0

[General]
StartWithLastProfile=1
Version=2
EOF
else
    # Guarantee StartWithLastProfile=1 so Firefox never prompts with the profile chooser
    sed -i 's/^StartWithLastProfile=0/StartWithLastProfile=1/' "$PROFILES_INI"
fi

# 5. Wait for localhost:5000 /healthz before launching browser
TIMEOUT=12
ELAPSED=0
while [ $ELAPSED -lt $TIMEOUT ]; do
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:5000/healthz 2>/dev/null || true)
    if [ "$HTTP_CODE" = "200" ]; then
        break
    fi
    if ! systemctl is-active --quiet omnidash.service 2>/dev/null; then
        systemctl start --no-block omnidash.service 2>/dev/null || true
    fi
    sleep 0.5
    ELAPSED=$((ELAPSED + 1))
done

# 6. Launch isolated kiosk browser instance
# Launch detached in background, capture real PID, and release lock
/snap/bin/firefox \
    --profile "$PROFILE_DIR" \
    --no-remote \
    --class OmniDashKiosk \
    --kiosk http://localhost:5000 >/dev/null 2>&1 &
LAUNCH_PID=$!

# Wait briefly for process to initialize and record PID
sleep 0.5
for i in {1..10}; do
    PIDS=$(pgrep -f "firefox.*omnidash-kiosk" 2>/dev/null || true)
    if [ -n "$PIDS" ]; then
        echo "$PIDS" | head -n 1 > "$PIDFILE"
        break
    fi
    sleep 0.2
done
if [ ! -s "$PIDFILE" ]; then
    echo "$LAUNCH_PID" > "$PIDFILE"
fi

exit 0
