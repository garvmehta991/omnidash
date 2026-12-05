# OmniDash

Self-hosted personal productivity, academic scheduling, competitive programming, and local file-vault workstation (**Terminal 4-Theme Instrument Panel**).

## Stack Overview
- **Backend**: Python FastAPI ASGI ([`v2/asgi.py`](v2/asgi.py) → [`v2/backend/main.py`](v2/backend/main.py)), served in production via Gunicorn + `UvicornWorker` (`omnidash.service`)
- **Database**: PostgreSQL 16 (`omnidash-postgres` on `127.0.0.1:5432`), SQLAlchemy 2.x (`asyncpg` + `psycopg`), Alembic migrations ([`v2/alembic/`](v2/alembic/))
- **Frontend**: React 19 + TypeScript + Vite 6 + Tailwind CSS v4 ([`v2/frontend/`](v2/frontend/)), 100% self-hosted fonts & vendor assets (`katex`, `DOMPurify`, `marked`, `highlight.js`, `pdfjs`)
- **UI Themes**: Terminal dark surfaces (`#0b0c0e` / `#111214`) with centered top-middle ambient tint driven by `body[data-section]` and quick `[` / `]` tab cycling:
  - **Dashboard** (`/`): `#00ff88`
  - **Profile & Projects** (`/profile`): `#6ea8fe`
  - **Practice Arena** (`/arena`): `#9d4edd`
  - **Drive Vault** (`/vault`): `#eab308`
- **Google Connections**: Unified Google OAuth2 / `.ics` / IMAP integration (`/reference?tab=connections`) for **Google Calendar**, **Gmail**, and selective **Google Drive** folder-to-Vault syncing.

## Repository Layout
```text
omnidash/
├── README.md
├── .gitignore
├── legacy_v1/                 # Locked read-only v1 archive (archived 2026-12-01)
├── user_vault/                # Local Vault fallback directory (gitignored)
├── venv/                      # Python virtual environment (gitignored)
└── v2/
    ├── asgi.py                # ASGI entry point
    ├── requirements.txt       # Python backend & test dependencies
    ├── alembic.ini            # Alembic config
    ├── gunicorn_v2.conf.py    # Gunicorn/Uvicorn production config (:5000)
    ├── run_dev.sh             # Local dev runner (:5001 backend + :5173 Vite)
    ├── backend/               # FastAPI routers, services, core security & storage
    ├── frontend/              # React 19 + Vite + Tailwind v4 SPA
    ├── docs/                  # Architecture, API, DB schema, Design System & Dev guides
    ├── scripts/               # Migration & parity tools
    └── tests/                 # Unit, security regression & E2E tests
```

## Quick Commands

### Development
```bash
# Start FastAPI (:5001) + Vite (:5173)
./v2/run_dev.sh
```

### Build Frontend for Production
```bash
cd v2/frontend
npx tsc -b && npm run build
```

### Run Backend Tests (Isolated `omnidash_test` DB)
```bash
./venv/bin/python -m pytest v2/tests/ --ignore=v2/tests/e2e -v
```

### Production Service (`:5000` + Tailnet)
```bash
sudo systemctl restart omnidash.service
curl http://127.0.0.1:5000/healthz
```

## Documentation Index
- [Architecture Overview](v2/docs/ARCHITECTURE.md)
- [API Contracts](v2/docs/API_CONTRACTS.md)
- [Database Schema & Migrations](v2/docs/DB_SCHEMA.md)
- [Design System & 4-Theme Tokens](v2/docs/DESIGN_SYSTEM.md)
- [Development, Testing & Git Workflow](v2/docs/DEVELOPMENT.md)
- [Security Architecture](v2/docs/SECURITY.md) & [Security Audit](v2/docs/SECURITY_AUDIT.md)
