#!/usr/bin/env bash
# ==============================================================================
# Setup Automatic Fullscreen Kiosk Mode on Laptop Boot (Ubuntu / Linux)
# ==============================================================================
set -e

AUTOSTART_DIR="$HOME/.config/autostart"
mkdir -p "$AUTOSTART_DIR"

DESKTOP_FILE="$AUTOSTART_DIR/omnidash.desktop"

# Use launch wrapper to wait for port 5000 before opening browser
BROWSER_CMD="/home/insan/omnidash/scripts/launch_kiosk.sh"

cat <<EOF > "$DESKTOP_FILE"
[Desktop Entry]
Type=Application
Version=1.0
Name=OmniDash
Comment=Launch OmniDash in Fullscreen Kiosk Mode
Exec=$BROWSER_CMD
Terminal=false
StartupNotify=false
X-GNOME-Autostart-enabled=true
EOF

chmod +x "$DESKTOP_FILE"

echo "================================================================="
echo "Kiosk Autostart successfully configured!"
echo "Entry created at: $DESKTOP_FILE"
echo "Command: $BROWSER_CMD"
echo ""
echo "Whenever you log into your laptop, your browser will launch"
echo "immediately in borderless fullscreen kiosk mode on the dashboard."
echo "================================================================="
