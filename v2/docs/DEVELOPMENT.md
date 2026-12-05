# OmniDash v2 — Development, Testing & Git Workflow

## 1. Local Environment Setup

### Prerequisites
- Python 3.14+ (`python3`)
- Node.js 20+ & npm
- PostgreSQL 16 Docker container `omnidash-postgres` listening on `127.0.0.1:5432`
- `v2/.env` and `v2/.env.production` configured (see `v2/.env.example`)

### Python Virtual Environment
```bash
python3 -m venv /home/insan/omnidash/venv
/home/insan/omnidash/venv/bin/pip install -r /home/insan/omnidash/v2/requirements.txt
```

### Database Migrations
```bash
cd /home/insan/omnidash
./venv/bin/alembic -c v2/alembic.ini upgrade head
```

---

## 2. Running & Building

### Development Servers (Hot Reload)
Starts FastAPI (`127.0.0.1:5001`) + Vite (`127.0.0.1:5173`, or `--remote` for Tailscale IP):
```bash
cd /home/insan/omnidash
./v2/run_dev.sh
```

### Production Frontend Build
```bash
cd /home/insan/omnidash/v2/frontend
npx tsc -b && npm run build
```

### Production Service (`:5000`)
Static frontend edits in `v2/frontend/dist/` take effect immediately after `npm run build`. Backend Python changes require restarting systemd:
```bash
sudo systemctl restart omnidash.service
sudo systemctl status omnidash.service --no-pager
curl -fsS http://127.0.0.1:5000/healthz
```

---

## 3. Verification & Test Commands

### Backend Unit, Integration & Security Suite
Runs cleanly against `omnidash_test` (never touches `omnidash_v2`):
```bash
cd /home/insan/omnidash
./venv/bin/python -m pytest v2/tests/ --ignore=v2/tests/e2e -v
```

> **Note on Legacy Playwright E2E Selectors (`v2/tests/e2e/`)**: Following the clean-slate frontend UI redesign, legacy Playwright tests under `v2/tests/e2e/` that assert removed terminal v1 DOM IDs/CSS classes need selector updates before being re-enabled as UI gates.

---

## 4. Keeping Docs & Git Updated on Minor Changes
Whenever adding features or minor changes:
1. Update `v2/docs/API_CONTRACTS.md` if any REST/WebSocket endpoint or payload changes.
2. Update `v2/docs/DB_SCHEMA.md` and create an Alembic revision if `v2/backend/db/models.py` changes.
3. Update `v2/docs/DESIGN_SYSTEM.md` or `v2/docs/ARCHITECTURE.md` if routes, modules, or CSS tokens change.
4. Run TypeScript + Vite build and backend tests before committing:
   ```bash
   (cd v2/frontend && npx tsc -b && npm run build)
   ./venv/bin/python -m pytest v2/tests/ --ignore=v2/tests/e2e -q
   ```
5. Verify `.env`, `v2/pgdata/`, `venv/`, `user_vault/`, and `v2/data/runtime/` are never tracked (`git status`), then commit and push:
   ```bash
   git add -A
   git commit -m "feat/fix: concise summary of change"
   git push origin main
   ```
