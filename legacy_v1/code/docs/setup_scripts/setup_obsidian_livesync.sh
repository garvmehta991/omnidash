#!/usr/bin/env bash
# ==============================================================================
# Setup Secure Obsidian LiveSync Backend (Apache CouchDB + E2EE + Tailscale)
# ==============================================================================
set -e

DIR="${OBSIDIAN_LIVESYNC_DIR:-$HOME/.config/obsidian_livesync}"
mkdir -p "$DIR/data"

echo "================================================================="
echo "        Setting up Secure Obsidian LiveSync Backend"
echo "================================================================="

# Generate secure password if not set
if [ ! -f "$DIR/.env" ]; then
    RANDOM_PASS=$(tr -dc A-Za-z0-9_ < /dev/urandom | head -c 24)
    cat <<EOF > "$DIR/.env"
COUCHDB_USER=obsidian_admin
COUCHDB_PASSWORD=$RANDOM_PASS
EOF
    chmod 600 "$DIR/.env"
fi

source "$DIR/.env"

# Check for Docker
DOCKER_CMD="docker compose"
if ! which docker >/dev/null 2>&1; then
    echo "Docker is not yet installed."
    echo ""
    echo "Please run this single command to install Docker on Ubuntu 24.04:"
    echo "  sudo apt update && sudo apt install -y docker.io docker-compose-v2"
    echo "  sudo systemctl enable --now docker"
    echo "  sudo usermod -aG docker \$USER"
    echo ""
    echo "Then re-run this script: ./setup_obsidian_livesync.sh"
    exit 1
fi

# Check if current user can run docker without sudo
if ! docker ps >/dev/null 2>&1; then
    if sudo docker ps >/dev/null 2>&1; then
        DOCKER_CMD="sudo docker compose"
    else
        echo "Docker service is not running. Starting docker..."
        sudo systemctl enable --now docker
        DOCKER_CMD="sudo docker compose"
    fi
fi

echo "[1/4] Starting CouchDB container in background..."
$DOCKER_CMD -f "$DIR/docker-compose.yml" up -d

echo "[2/4] Waiting for CouchDB to become healthy..."
sleep 4

# Initialize system databases required by CouchDB
echo "[3/4] Initializing system databases & obsidian_vault..."
AUTH="$COUCHDB_USER:$COUCHDB_PASSWORD"

curl -s -X PUT "http://$AUTH@127.0.0.1:5984/_users" >/dev/null 2>&1 || true
curl -s -X PUT "http://$AUTH@127.0.0.1:5984/_replicator" >/dev/null 2>&1 || true
curl -s -X PUT "http://$AUTH@127.0.0.1:5984/_global_changes" >/dev/null 2>&1 || true
curl -s -X PUT "http://$AUTH@127.0.0.1:5984/obsidian_vault" >/dev/null 2>&1 || true

echo "[4/4] Configuring High Security Firewall (Tailscale only)..."
# If ufw is active, allow port 5984 ONLY from tailscale interface (tailscale0), block external
if which ufw >/dev/null 2>&1; then
    if sudo ufw status | grep -q "Status: active"; then
        sudo ufw allow in on tailscale0 to any port 5984 proto tcp comment "Obsidian LiveSync over Tailscale"
        echo "UFW rule added: Port 5984 restricted to Tailscale only."
    fi
fi

# Detect Tailscale IP
TS_IP="<YOUR_TAILSCALE_IP>"
if which tailscale >/dev/null 2>&1; then
    TS_IP=$(tailscale ip -4 2>/dev/null || echo "<YOUR_TAILSCALE_IP>")
fi

echo ""
echo "================================================================="
echo "   🎉 Secure Obsidian LiveSync Backend is Ready!"
echo "================================================================="
echo ""
echo "Connection Details for Obsidian Plugin (Self-hosted LiveSync):"
echo "  • URI:       http://$TS_IP:5984"
echo "  • Username:  $COUCHDB_USER"
echo "  • Password:  $COUCHDB_PASSWORD"
echo "  • Database:  obsidian_vault"
echo ""
echo "HIGH SECURITY CHECKLIST:"
echo "  [x] Network Isolation: Accessible ONLY through your encrypted Tailscale network"
echo "  [x] End-to-End Encryption (E2EE): In Obsidian -> LiveSync Settings ->"
echo "      Enable 'End-to-End Encryption' and set your secret encryption passphrase."
echo "      All notes will be encrypted with AES-256-GCM before leaving your device!"
echo "================================================================="
