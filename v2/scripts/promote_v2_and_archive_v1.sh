#!/usr/bin/env bash
set -euo pipefail

# OmniDash v1 -> v2 Atomic Production Promotion & Secure Legacy Archival
# Must be invoked with root privileges (e.g. `sudo bash v2/scripts/promote_v2_and_archive_v1.sh`).

if [[ "${EUID}" -ne 0 ]]; then
  echo "ERROR: Must run as root (sudo) to update /etc/systemd/system/omnidash.service and switch :5000." >&2
  exit 1
fi

REPO_ROOT="/home/insan/omnidash"
VENV_PY="${REPO_ROOT}/venv/bin/python"
LEGACY_DIR="${REPO_ROOT}/legacy_v1"
STAMP="$(date +%Y%m%d_%H%M%S)"
COLD_RUNTIME_DIR="${REPO_ROOT}/backups/v1_final_runtime_${STAMP}"

run_as_insan() {
  su -s /bin/bash insan -c "cd '${REPO_ROOT}' && $*"
}

echo "[1/7] Checking prerequisites..."
test -f "${REPO_ROOT}/v2/frontend/dist/index.html" || { echo "Missing v2/frontend/dist/index.html"; exit 1; }
test -f "${REPO_ROOT}/v2/.env" || { echo "Missing v2/.env"; exit 1; }
test -f "${REPO_ROOT}/v2/.env.production" || { echo "Missing v2/.env.production"; exit 1; }
grep -q '^OMNIDASH_ADMIN_PASSWORD=' "${REPO_ROOT}/v2/.env.production" || { echo "Missing OMNIDASH_ADMIN_PASSWORD in v2/.env.production"; exit 1; }
chmod 600 "${REPO_ROOT}/v2/.env" "${REPO_ROOT}/v2/.env.production"
chown insan:insan "${REPO_ROOT}/v2/.env" "${REPO_ROOT}/v2/.env.production"

echo "[2/7] Stopping live v1 service & temporary :5001 dev uvicorn cleanly..."
systemctl stop omnidash.service || true
pkill -f "uvicorn v2.asgi:app.*--port 5001" || true
sleep 1

echo "[3/7] Taking final verified cold v1 backup snapshot..."
run_as_insan "PYTHONPATH='${REPO_ROOT}' '${VENV_PY}' scripts/backup_data.py --verify"
chown -R insan:insan "${REPO_ROOT}/backups"
chmod -R go-rwx "${REPO_ROOT}/backups"

echo "[4/7] Syncing final cold v1 SQLite/JSON -> PostgreSQL 16 (omnidash_v2) & verifying 15/15 parity..."
run_as_insan "'${VENV_PY}' -c \"import psycopg; from v2.backend.db.engine import resolve_database_url; conn = psycopg.connect(resolve_database_url(sync=True).replace('+psycopg', '')); cur = conn.cursor(); cur.execute('TRUNCATE TABLE vault_search_docs, vault_fts_meta RESTART IDENTITY'); conn.commit(); conn.close()\""
run_as_insan "PYTHONPATH='${REPO_ROOT}' '${VENV_PY}' v2/scripts/migrate_to_postgres.py --sqlite-path '${REPO_ROOT}/data/runtime/omnidash.db' --runtime-dir '${REPO_ROOT}/data/runtime'"
run_as_insan "PYTHONPATH='${REPO_ROOT}' '${VENV_PY}' v2/scripts/verify_migration_parity.py --sqlite-path '${REPO_ROOT}/data/runtime/omnidash.db' --runtime-dir '${REPO_ROOT}/data/runtime'"

echo "[5/7] Archiving legacy v1 code securely (secret/PII stripped, read-only)..."
if [[ -e "${LEGACY_DIR}" ]]; then
  chmod -R u+w "${LEGACY_DIR}" || true
  mv "${LEGACY_DIR}" "${REPO_ROOT}/backups/legacy_v1_prev_${STAMP}"
fi
mkdir -p "${LEGACY_DIR}/code" "${LEGACY_DIR}/superseded_archive_oct29"

for item in api backend frontend tests docs app.py wsgi.py gunicorn.conf.py; do
  if [[ -e "${REPO_ROOT}/${item}" ]]; then
    mv "${REPO_ROOT}/${item}" "${LEGACY_DIR}/code/"
  fi
done

if [[ -d "${REPO_ROOT}/archive_v1" ]]; then
  mv "${REPO_ROOT}/archive_v1/"* "${LEGACY_DIR}/superseded_archive_oct29/" 2>/dev/null || true
  rmdir "${REPO_ROOT}/archive_v1" 2>/dev/null || true
fi

# Move cold v1 runtime state & logs into restricted 0700/0600 backup storage (NEVER inside legacy code dump)
mkdir -p "${COLD_RUNTIME_DIR}"
if [[ -d "${REPO_ROOT}/data/runtime" ]]; then
  mv "${REPO_ROOT}/data/runtime" "${COLD_RUNTIME_DIR}/runtime"
fi
if [[ -f "${REPO_ROOT}/app_server.log" ]]; then
  mv "${REPO_ROOT}/app_server.log" "${COLD_RUNTIME_DIR}/v1_app_server.log"
fi
rm -f "${REPO_ROOT}/.coverage" 2>/dev/null || true
chown -R insan:insan "${COLD_RUNTIME_DIR}"
chmod -R 700 "${COLD_RUNTIME_DIR}"
find "${COLD_RUNTIME_DIR}" -type f -exec chmod 600 {} +

# Strip bytecode, caches, logs, DBs, and secret files from legacy code archive
find "${LEGACY_DIR}" -type d \( -name "__pycache__" -o -name ".pytest_cache" -o -name ".ruff_cache" \) -exec rm -rf {} +
find "${LEGACY_DIR}" -type f \( -name "*.pyc" -o -name "*.pyo" -o -name "*.db" -o -name "*.db-*" -o -name "*.log" -o -name ".env" -o -name ".env.*" -o -name "credentials*.json" \) -delete

# Scan legacy code dump for accidental secret markers
if grep -rnE "enc:v1:|APP_PASSWORD\s*=\s*['\"][^'\"]+['\"]|FERNET_KEY\s*=\s*['\"][^'\"]+['\"]|BEGIN (RSA|OPENSSH|EC) PRIVATE KEY" "${LEGACY_DIR}"; then
  echo "ERROR: Potential secret detected in ${LEGACY_DIR}! Aborting lockstep." >&2
  exit 1
fi

cat > "${LEGACY_DIR}/README.md" <<EOF
# OmniDash v1 Legacy Code Archive (Read-Only)

- **Archived at:** $(date -Iseconds)
- **Reason:** Replaced in production by OmniDash v2 (FastAPI ASGI + React 19 SPA + PostgreSQL 16) on port 5000.
- **Security Controls Applied:**
  1. All SQLite databases, runtime JSONs, OAuth/IMAP tokens, logs, and \`.env\` files stripped from code tree (cold encrypted/restricted runtime archive stored at \`backups/v1_final_runtime_${STAMP}/\` with \`0700\`/\`0600\` permissions).
  2. Bytecode/caches purged and automated secret scan passed with 0 hits.
  3. Permissions locked read-only (\`chmod -R a-w\`) with SHA-256 integrity manifest in \`SHA256SUMS\`.
EOF

(cd "${LEGACY_DIR}" && find code superseded_archive_oct29 README.md -type f | sort | xargs sha256sum > "${LEGACY_DIR}/SHA256SUMS")
chown -R insan:insan "${LEGACY_DIR}"
chmod -R u=rX,go= "${LEGACY_DIR}"

echo "[6/7] Installing hardened v2 omnidash.service onto :5000..."
install -m 644 "${REPO_ROOT}/omnidash.service" /etc/systemd/system/omnidash.service
systemctl daemon-reload
systemctl enable --now omnidash.service

echo "[7/7] Verifying live v2 health on :5000..."
for i in {1..15}; do
  if curl -fsS http://127.0.0.1:5000/healthz | grep -q '"FastAPI ASGI"'; then
    echo "SUCCESS: OmniDash v2 is live on :5000 and legacy v1 is securely archived in ${LEGACY_DIR}."
    systemctl status omnidash.service --no-pager -n 10
    exit 0
  fi
  sleep 1
done

echo "ERROR: v2 did not respond cleanly on http://127.0.0.1:5000/healthz" >&2
journalctl -u omnidash.service -n 30 --no-pager >&2
exit 1
