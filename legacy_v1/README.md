# OmniDash v1 Legacy Code Archive (Read-Only)

- **Archived at:** 2026-12-01T22:35:00+05:30
- **Reason:** Replaced in production by OmniDash v2 (FastAPI ASGI + React 19 SPA + PostgreSQL 16) on port 5000.
- **Security Controls Applied:**
  1. All SQLite databases, runtime JSONs, OAuth/IMAP tokens, logs, and `.env` files stripped from code tree (cold encrypted/restricted runtime archive stored at `backups/v1_final_runtime_20261201_223456/` with `0700`/`0600` permissions).
  2. Bytecode/caches purged and automated secret scan passed with 0 hits.
  3. Permissions locked read-only (`chmod -R a-w`) with SHA-256 integrity manifest in `SHA256SUMS`.
