"""
OmniDash v2 FastAPI Main Entrypoint.
Orchestrates async lifespan, security perimeter, WebSocket telemetry, resilient storage, and API routers.
"""

import asyncio
from contextlib import asynccontextmanager
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from v2.backend.core.config import get_settings
from v2.backend.core.security import (
    SecurityPerimeterMiddleware,
    build_cors_origin_regex,
    get_local_tailscale_origins,
)
from v2.backend.db.database import init_db
from v2.backend.ws.gateway import router as ws_router, background_telemetry_broadcaster
from v2.backend.routers.vitals import router as vitals_router
from v2.backend.routers.contests import router as contests_router
from v2.backend.routers.timetable import router as timetable_router
from v2.backend.routers.academic import router as academic_router
from v2.backend.routers.projects import router as projects_router
from v2.backend.routers.arena import router as arena_router
from v2.backend.routers.vault import router as vault_router
from v2.backend.routers.inbox import router as inbox_router
from v2.backend.routers.integrations import router as integrations_router
from v2.backend.routers.system import router as system_router


def _watchers_disabled() -> bool:
    flag = os.environ.get("OMNIDASH_DISABLE_WATCHERS", "").strip().lower()
    return bool(os.environ.get("PYTEST_CURRENT_TEST")) or flag in ("1", "true", "yes")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: validate settings, initialize database tables, watchers (non-test), and telemetry broadcaster
    get_settings()
    await init_db()
    watchers_active = not _watchers_disabled()
    if watchers_active:
        from v2.backend.services.watchers import start_watchers, stop_watchers
        await asyncio.to_thread(start_watchers)
    telemetry_task = asyncio.create_task(background_telemetry_broadcaster())
    yield
    # Shutdown
    telemetry_task.cancel()
    try:
        await telemetry_task
    except asyncio.CancelledError:
        pass
    if watchers_active:
        await asyncio.to_thread(stop_watchers)


_startup_settings = get_settings()

app = FastAPI(
    title="OmniDash v2 Instrument Panel API",
    version="2.0.0",
    description="Greenfield Single-Page Application & High-Performance Telemetry Engine",
    lifespan=lifespan,
)

# Strict CORS allowlist (localhost + Tailscale IPs/MagicDNS + configured origins; never "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys([*_startup_settings.CORS_ALLOWED_ORIGINS, *get_local_tailscale_origins()])),
    allow_origin_regex=build_cors_origin_regex(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With", "Accept"],
)

# Outermost ASGI security perimeter (Funnel block, IP allowlist, CSRF, 50MB cap, security headers)
app.add_middleware(SecurityPerimeterMiddleware)

# Include Routers
app.include_router(ws_router)
app.include_router(vitals_router)
app.include_router(contests_router)
app.include_router(timetable_router)
app.include_router(academic_router)
app.include_router(projects_router)
app.include_router(arena_router)
app.include_router(vault_router)
app.include_router(inbox_router)
app.include_router(integrations_router)
app.include_router(system_router)


# Health check endpoint
@app.api_route("/healthz", methods=["GET", "HEAD"])
async def healthz():
    return {"status": "ok", "version": "2.0.0", "engine": "FastAPI ASGI"}


# Static files mount and SPA fallback (when v2/frontend is built)
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    def _iter_routes(routes):
        for route in routes:
            nested = getattr(route, "routes", None)
            if nested is not None:
                yield from _iter_routes(nested)
            else:
                yield route

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"])
    async def serve_spa(full_path: str):
        dist_root = FRONTEND_DIST.resolve()
        rel = full_path.lstrip("/")
        if rel == "api" or rel.startswith("api/"):
            target_path = f"/{rel}"
            for route in _iter_routes(app.routes):
                route_path = getattr(route, "path", None)
                route_methods = getattr(route, "methods", None) or set()
                if route_path == target_path and route_methods and "GET" not in route_methods:
                    raise HTTPException(status_code=405, detail="Method Not Allowed")
            raise HTTPException(status_code=404, detail="API route not found")
        if rel:
            try:
                candidate = (dist_root / rel).resolve()
            except (ValueError, OSError):
                raise HTTPException(status_code=400, detail="Invalid path")
            if not candidate.is_relative_to(dist_root):
                raise HTTPException(status_code=403, detail="Forbidden")
            if candidate.is_file():
                return FileResponse(candidate)
        index_file = (dist_root / "index.html").resolve()
        if not index_file.is_relative_to(dist_root) or not index_file.is_file():
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(index_file)
