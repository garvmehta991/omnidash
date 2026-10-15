#!/usr/bin/env bash
# OmniDash — Tailscale HTTPS Setup Helper
# Configures Tailscale Serve to proxy https://<node-name>.<tailnet>.ts.net -> http://127.0.0.1:5000
# This provides a valid TLS certificate inside your private Tailnet, enabling PWA install and Service Workers on mobile.

set -euo pipefail

if ! command -v tailscale >/dev/null 2>&1; then
    echo "Error: tailscale CLI is not installed or not in PATH."
    exit 1
fi

echo "Configuring Tailscale Serve for private HTTPS proxy..."
# Run serve in background on port 5000
tailscale serve --bg 5000

echo "Tailscale Serve active status:"
tailscale serve status
echo ""
echo "OmniDash is now available over HTTPS inside your private Tailnet!"
echo "Open https://dashboard.tail11e35e.ts.net on your phone."
