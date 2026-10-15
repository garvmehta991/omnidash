#!/usr/bin/env bash
# ==============================================================================
# OmniDash External HDD Keep-Awake Heartbeat Script
# Writes a periodic heartbeat timestamp to the external vault drive to keep
# mechanical spinning platters active and prevent sluggish spin-up latencies.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Try via API endpoint first (works whether running locally or over Tailscale)
if curl -sf -X POST http://127.0.0.1:5000/api/vault/heartbeat > /dev/null 2>&1; then
    exit 0
fi

# Fallback: direct file write if mounted
if [ -n "${OMNIDASH_VAULT_DIR:-}" ] && [ -d "$OMNIDASH_VAULT_DIR" ]; then
    date -u +"%Y-%m-%dT%H:%M:%SZ" > "${OMNIDASH_VAULT_DIR}/.heartbeat"
    exit 0
fi

# Check config.json for configured vault_dir
CONFIG_FILE="${PROJECT_ROOT}/data/runtime/config.json"
if [ ! -f "$CONFIG_FILE" ]; then
    CONFIG_FILE="${PROJECT_ROOT}/data/config.json"
fi

if [ -f "$CONFIG_FILE" ]; then
    VAULT_DIR=$(grep -o '"vault_dir"[^:]*:[^"]*"[^"]*"' "$CONFIG_FILE" 2>/dev/null | cut -d'"' -f4 || true)
    if [ -n "$VAULT_DIR" ] && [ -d "$VAULT_DIR" ]; then
        date -u +"%Y-%m-%dT%H:%M:%SZ" > "${VAULT_DIR}/.heartbeat"
        exit 0
    fi
fi

# Silent exit if drive is currently unmounted/offline
exit 0
