"""
OmniDash v2 Profile Projects & Live Reachability Router (M4a).
Persists tracked services/projects in PostgreSQL `projects` (with optional `repo_url`
metadata in `app_state_kv`) and enforces strict SSRF validation on all URLs and probes.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import ipaddress
import os
import socket
import time
import urllib.parse
import uuid
from typing import Any, Dict, List, Optional, Set, Union

from fastapi import APIRouter, Depends, HTTPException
import httpcore
import httpx
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from v2.backend.core.timeutil import IST
from v2.backend.db.engine import get_db
from v2.backend.db.models import AppStateKV, Project

router = APIRouter(prefix="/api/v2", tags=["projects"])

FORBIDDEN_LOOPBACK_PORTS = frozenset({5000, 5001, 5173, 5432})
BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)
PROJECT_REPO_KV_KEY = "project_repo_urls"
PROJECT_VAULT_KV_KEY = "project_vault_paths"
PROBE_TIMEOUT_SECONDS = 3.0


def _parse_allowed_probe_ports() -> Set[int]:
    raw = os.environ.get("OMNIDASH_PROJECT_PROBE_ALLOW_PORTS", "")
    ports: Set[int] = set()
    for part in raw.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        try:
            port = int(cleaned)
        except ValueError:
            continue
        if 1024 <= port <= 65535 and port not in FORBIDDEN_LOOPBACK_PORTS:
            ports.add(port)
    return ports


def _is_allowed_loopback_probe_port(port: int) -> bool:
    if port <= 1023 or port in FORBIDDEN_LOOPBACK_PORTS:
        return False
    if "OMNIDASH_PROJECT_PROBE_ALLOW_PORTS" in os.environ:
        return port in _parse_allowed_probe_ports()
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return True
    return False


def _unwrap_ip(
    ip_obj: Union[ipaddress.IPv4Address, ipaddress.IPv6Address],
) -> Union[ipaddress.IPv4Address, ipaddress.IPv6Address]:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        return ip_obj.ipv4_mapped
    return ip_obj


def _validate_resolved_ip(
    raw_ip: Union[ipaddress.IPv4Address, ipaddress.IPv6Address],
    port: int,
    *,
    allow_loopback_probe: bool = True,
) -> None:
    addr = _unwrap_ip(raw_ip)

    if addr.is_unspecified:
        raise HTTPException(status_code=422, detail="Target IP address is unspecified")
    if addr.is_link_local:
        raise HTTPException(
            status_code=422, detail="Link-local / cloud metadata addresses are blocked"
        )
    if addr.is_multicast:
        raise HTTPException(status_code=422, detail="Multicast addresses are blocked")
    if addr.is_reserved:
        raise HTTPException(status_code=422, detail="Reserved addresses are blocked")
    if getattr(addr, "is_site_local", False):
        raise HTTPException(status_code=422, detail="Site-local addresses are blocked")

    if addr.is_loopback:
        if allow_loopback_probe and _is_allowed_loopback_probe_port(port):
            return
        raise HTTPException(
            status_code=422,
            detail=f"Loopback target port {port} is blocked by SSRF policy",
        )

    if addr.is_private or not addr.is_global:
        raise HTTPException(
            status_code=422, detail="Private / RFC1918 / non-global addresses are blocked"
        )


def validate_project_url_with_pinned_ip(
    url: str,
    *,
    require_dns: bool = False,
    allow_loopback_probe: bool = True,
) -> tuple[str, Optional[str], str]:
    """Validate project URL and return (cleaned_url, pinned_ip_or_None, normalized_host)."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail="URL is required")
    if "\\" in cleaned or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise HTTPException(status_code=422, detail="URL contains invalid characters")

    try:
        parsed = urllib.parse.urlsplit(cleaned)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Malformed URL") from exc

    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(
            status_code=422, detail="URL must use http:// or https:// with a valid host"
        )

    if parsed.username is not None or parsed.password is not None:
        raise HTTPException(status_code=422, detail="URL credentials are not permitted")

    try:
        explicit_port = parsed.port
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid URL port") from exc

    effective_port = (
        explicit_port if explicit_port is not None else (443 if scheme == "https" else 80)
    )

    raw_host = parsed.hostname or ""
    if "%" in raw_host:
        raise HTTPException(status_code=422, detail="Zone identifiers are not permitted")
    host = raw_host.strip(".").lower()
    if not host:
        raise HTTPException(status_code=422, detail="URL hostname is required")

    if host in ("metadata.google.internal", "metadata") or host.endswith(".internal"):
        raise HTTPException(
            status_code=422, detail="Internal metadata hostnames are blocked"
        )

    # Check direct canonical IPv4/IPv6 literals first.
    direct_ip: Optional[Union[ipaddress.IPv4Address, ipaddress.IPv6Address]] = None
    try:
        direct_ip = ipaddress.ip_address(host)
    except ValueError:
        direct_ip = None

    if direct_ip is not None:
        _validate_resolved_ip(
            direct_ip, effective_port, allow_loopback_probe=allow_loopback_probe
        )
        return cleaned, str(direct_ip), host

    # Reject integer/hex/octal/shorthand IPv4 obfuscation (e.g. 2130706433, 0x7f000001).
    try:
        packed = socket.inet_aton(host)
    except OSError:
        packed = None
    if packed is not None:
        obfuscated_ip = ipaddress.IPv4Address(int.from_bytes(packed, "big"))
        _validate_resolved_ip(
            obfuscated_ip, effective_port, allow_loopback_probe=allow_loopback_probe
        )
        raise HTTPException(
            status_code=422, detail="Non-canonical numeric/hex IP hostnames are blocked"
        )

    if host in ("localhost", "ip6-localhost", "ip6-loopback") or host.endswith(".localhost"):
        if not (allow_loopback_probe and _is_allowed_loopback_probe_port(effective_port)):
            raise HTTPException(
                status_code=422,
                detail=f"Loopback hostname {host!r} on port {effective_port} is blocked",
            )

    try:
        addr_infos = socket.getaddrinfo(
            host, effective_port, type=socket.SOCK_STREAM
        )
    except socket.gaierror as exc:
        if require_dns:
            raise HTTPException(
                status_code=422, detail=f"DNS resolution failed for host {host!r}"
            ) from exc
        return cleaned, None, host

    if not addr_infos and require_dns:
        raise HTTPException(
            status_code=422, detail=f"No DNS records resolved for host {host!r}"
        )

    first_valid_ip: Optional[str] = None
    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = str(sockaddr[0]).split("%", 1)[0]
        resolved_ip = ipaddress.ip_address(ip_str)
        _validate_resolved_ip(
            resolved_ip, effective_port, allow_loopback_probe=allow_loopback_probe
        )
        if first_valid_ip is None:
            first_valid_ip = str(resolved_ip)

    return cleaned, first_valid_ip, host


def validate_project_url(
    url: str,
    *,
    require_dns: bool = False,
    allow_loopback_probe: bool = True,
) -> str:
    """Validate project URL against scheme, obfuscated-IP, and SSRF IP/port rules."""
    cleaned, _, _ = validate_project_url_with_pinned_ip(
        url, require_dns=require_dns, allow_loopback_probe=allow_loopback_probe
    )
    return cleaned


def _normalize_tech_stack(raw: Any) -> List[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [item.strip() for item in raw.split(",") if item.strip()]
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    raise HTTPException(status_code=422, detail="tech_stack must be a list of strings")


class ProjectCreatePayload(BaseModel):
    name: str
    description: str = ""
    url: str
    health_url: Optional[str] = None
    repo_url: Optional[str] = None
    category: str = "web"
    tech_stack: Union[List[str], str] = []
    display_order: int = 0
    is_pinned: bool = False
    vault_path: Optional[str] = None

    @field_validator("health_url", "repo_url", "vault_path", mode="before")
    @classmethod
    def _empty_to_none(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return str(value)


class ProjectPatchPayload(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    url: Optional[str] = None
    health_url: Optional[str] = None
    repo_url: Optional[str] = None
    category: Optional[str] = None
    tech_stack: Optional[Union[List[str], str]] = None
    display_order: Optional[int] = None
    is_pinned: Optional[bool] = None
    vault_path: Optional[str] = None

    @field_validator("health_url", "repo_url", "vault_path", mode="before")
    @classmethod
    def _empty_to_none(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        return str(value)


async def _load_repo_url_map(db: AsyncSession) -> Dict[str, str]:
    res = await db.execute(
        select(AppStateKV).where(AppStateKV.key == PROJECT_REPO_KV_KEY)
    )
    row = res.scalar_one_or_none()
    if row is None or not isinstance(row.value, dict):
        return {}
    return {str(k): str(v) for k, v in row.value.items() if v}


async def _set_repo_url_entry(
    db: AsyncSession, project_id: str, repo_url: Optional[str]
) -> Dict[str, str]:
    current = await _load_repo_url_map(db)
    if repo_url:
        current[project_id] = repo_url
    else:
        current.pop(project_id, None)

    now_dt = datetime.now(IST)
    stmt = (
        pg_insert(AppStateKV)
        .values(key=PROJECT_REPO_KV_KEY, value=current, updated_at=now_dt)
        .on_conflict_do_update(
            index_elements=["key"],
            set_={"value": current, "updated_at": now_dt},
        )
    )
    await db.execute(stmt)
    return current


async def _load_vault_path_map(db: AsyncSession) -> Dict[str, str]:
    res = await db.execute(
        select(AppStateKV).where(AppStateKV.key == PROJECT_VAULT_KV_KEY)
    )
    row = res.scalar_one_or_none()
    if row is None or not isinstance(row.value, dict):
        return {}
    return {str(k): str(v) for k, v in row.value.items() if v}


async def _set_vault_path_entry(
    db: AsyncSession, project_id: str, vault_path: Optional[str]
) -> Dict[str, str]:
    current = await _load_vault_path_map(db)
    if vault_path:
        current[project_id] = vault_path
    else:
        current.pop(project_id, None)

    now_dt = datetime.now(IST)
    stmt = (
        pg_insert(AppStateKV)
        .values(key=PROJECT_VAULT_KV_KEY, value=current, updated_at=now_dt)
        .on_conflict_do_update(
            index_elements=["key"],
            set_={"value": current, "updated_at": now_dt},
        )
    )
    await db.execute(stmt)
    return current


def _serialize_project(
    project: Project,
    repo_url: Optional[str] = None,
    vault_path: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description or "",
        "url": project.url,
        "health_url": project.health_url,
        "repo_url": repo_url,
        "vault_path": vault_path or "",
        "category": project.category or "web",
        "tech_stack": list(project.tech_stack or []),
        "display_order": int(project.display_order or 0),
        "is_pinned": bool(project.is_pinned),
        "last_status": project.last_status or "unknown",
        "last_status_code": project.last_status_code,
        "last_latency_ms": project.last_latency_ms,
        "last_checked_at": (
            project.last_checked_at.isoformat() if project.last_checked_at else None
        ),
        "last_error": project.last_error,
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
    }


class _PinnedDNSTransport(httpx.AsyncHTTPTransport):
    """HTTP transport that pins TCP connections for `orig_host` to the pre-validated IP."""

    def __init__(self, pinned_ip: str, orig_host: str, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.pinned_ip = pinned_ip
        self.orig_host = orig_host.lower().rstrip(".")
        orig_backend = self._pool._network_backend  # type: ignore[attr-defined]

        class _PinnedBackend(httpcore.AsyncNetworkBackend):
            async def connect_tcp(
                _self,
                host: str,
                port: int,
                timeout: Optional[float] = None,
                local_address: Optional[str] = None,
                socket_options: Any = None,
            ) -> Any:
                norm_host = (host or "").lower().rstrip(".")
                target_host = self.pinned_ip if norm_host == self.orig_host else host
                return await orig_backend.connect_tcp(
                    target_host,
                    port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )

            async def connect_unix_socket(
                _self,
                path: str,
                timeout: Optional[float] = None,
                socket_options: Any = None,
            ) -> Any:
                return await orig_backend.connect_unix_socket(
                    path, timeout=timeout, socket_options=socket_options
                )

            async def sleep(_self, seconds: float) -> None:
                await orig_backend.sleep(seconds)

        self._pool._network_backend = _PinnedBackend()  # type: ignore[attr-defined]


async def _probe_single_target(target_url: str) -> Dict[str, Any]:
    """Re-validate target URL once and pin resolved IP during HTTP probe (anti-DNS-rebinding)."""
    checked_at = datetime.now(IST)
    try:
        safe_url, pinned_ip, orig_host = await asyncio.to_thread(
            validate_project_url_with_pinned_ip, target_url, require_dns=True
        )
    except HTTPException as exc:
        return {
            "last_status": "offline",
            "last_status_code": None,
            "last_latency_ms": None,
            "last_checked_at": checked_at,
            "last_error": str(exc.detail)[:300],
        }

    t0 = time.monotonic()
    transport = _PinnedDNSTransport(pinned_ip, orig_host) if pinned_ip else None
    try:
        client_kwargs: Dict[str, Any] = {
            "timeout": PROBE_TIMEOUT_SECONDS,
            "follow_redirects": False,
        }
        if transport is not None:
            client_kwargs["transport"] = transport
        async with httpx.AsyncClient(**client_kwargs) as client:
            resp = await client.get(safe_url)
        latency_ms = max(0, int((time.monotonic() - t0) * 1000))
        if 200 <= resp.status_code < 400:
            status = "online"
            err = None
        else:
            status = "degraded"
            err = f"HTTP {resp.status_code}"
        return {
            "last_status": status,
            "last_status_code": int(resp.status_code),
            "last_latency_ms": latency_ms,
            "last_checked_at": checked_at,
            "last_error": err,
        }
    except httpx.TimeoutException:
        latency_ms = max(0, int((time.monotonic() - t0) * 1000))
        return {
            "last_status": "offline",
            "last_status_code": None,
            "last_latency_ms": latency_ms,
            "last_checked_at": checked_at,
            "last_error": f"Probe timed out after {PROBE_TIMEOUT_SECONDS:.1f}s",
        }
    except (httpx.RequestError, OSError) as exc:
        latency_ms = max(0, int((time.monotonic() - t0) * 1000))
        return {
            "last_status": "offline",
            "last_status_code": None,
            "last_latency_ms": latency_ms,
            "last_checked_at": checked_at,
            "last_error": str(exc)[:300],
        }


def _apply_probe_result(project: Project, probe: Dict[str, Any]) -> None:
    project.last_status = probe["last_status"]
    project.last_status_code = probe["last_status_code"]
    project.last_latency_ms = probe["last_latency_ms"]
    project.last_checked_at = probe["last_checked_at"]
    project.last_error = probe["last_error"]
    project.updated_at = probe["last_checked_at"]


@router.get("/projects")
async def api_list_projects(db: AsyncSession = Depends(get_db)):
    """List tracked projects ordered by pin state and display_order."""
    res = await db.execute(
        select(Project).order_by(
            Project.is_pinned.desc(),
            Project.display_order.asc(),
            Project.created_at.asc(),
        )
    )
    projects = list(res.scalars().all())
    repo_map = await _load_repo_url_map(db)
    vault_map = await _load_vault_path_map(db)
    serialized = [
        _serialize_project(p, repo_url=repo_map.get(p.id), vault_path=vault_map.get(p.id))
        for p in projects
    ]
    return {"status": "success", "projects": serialized, "count": len(serialized)}


@router.post("/projects", status_code=201)
async def api_create_project(
    payload: ProjectCreatePayload,
    db: AsyncSession = Depends(get_db),
):
    """Create a tracked project after strict URL/SSRF validation."""
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Project name is required")
    if len(name) > 255:
        raise HTTPException(
            status_code=422, detail="Project name must be at most 255 characters"
        )

    safe_url = await asyncio.to_thread(validate_project_url, payload.url)
    safe_health_url = (
        await asyncio.to_thread(validate_project_url, payload.health_url)
        if payload.health_url
        else None
    )
    safe_repo_url = (
        await asyncio.to_thread(
            validate_project_url, payload.repo_url, allow_loopback_probe=False
        )
        if payload.repo_url
        else None
    )
    from v2.backend.services.vault_workspace import validate_workspace_link_value

    safe_vault_path = (
        await asyncio.to_thread(validate_workspace_link_value, payload.vault_path)
        if payload.vault_path
        else None
    )

    tech_stack = _normalize_tech_stack(payload.tech_stack)
    category = (payload.category or "web").strip() or "web"
    now_dt = datetime.now(IST)
    proj_id = f"proj-{uuid.uuid4().hex[:12]}"

    project = Project(
        id=proj_id,
        name=name,
        description=(payload.description or "").strip(),
        url=safe_url,
        health_url=safe_health_url,
        category=category,
        tech_stack=tech_stack,
        display_order=int(payload.display_order),
        is_pinned=bool(payload.is_pinned),
        last_status="unknown",
        created_at=now_dt,
        updated_at=now_dt,
    )
    db.add(project)
    await db.flush()
    await db.refresh(project)

    if safe_repo_url:
        await _set_repo_url_entry(db, proj_id, safe_repo_url)
    if safe_vault_path:
        await _set_vault_path_entry(db, proj_id, safe_vault_path)

    return {
        "status": "success",
        "project": _serialize_project(
            project, repo_url=safe_repo_url, vault_path=safe_vault_path
        ),
    }


@router.patch("/projects/{project_id}")
@router.put("/projects/{project_id}")
async def api_update_project(
    project_id: str,
    payload: ProjectPatchPayload,
    db: AsyncSession = Depends(get_db),
):
    """Update a tracked project after validating any updated URLs."""
    res = await db.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    updates = payload.model_dump(exclude_unset=True)

    if "name" in updates:
        cleaned_name = (updates["name"] or "").strip()
        if not cleaned_name:
            raise HTTPException(status_code=422, detail="Project name cannot be empty")
        if len(cleaned_name) > 255:
            raise HTTPException(
                status_code=422, detail="Project name must be at most 255 characters"
            )
        project.name = cleaned_name

    if "url" in updates:
        if not updates["url"]:
            raise HTTPException(status_code=422, detail="Project url cannot be empty")
        project.url = await asyncio.to_thread(validate_project_url, updates["url"])

    if "health_url" in updates:
        project.health_url = (
            await asyncio.to_thread(validate_project_url, updates["health_url"])
            if updates["health_url"]
            else None
        )

    repo_map = await _load_repo_url_map(db)
    repo_url = repo_map.get(project_id)
    if "repo_url" in updates:
        repo_url = (
            await asyncio.to_thread(
                validate_project_url, updates["repo_url"], allow_loopback_probe=False
            )
            if updates["repo_url"]
            else None
        )
        await _set_repo_url_entry(db, project_id, repo_url)

    vault_map = await _load_vault_path_map(db)
    vault_path = vault_map.get(project_id)
    if "vault_path" in updates:
        from v2.backend.services.vault_workspace import validate_workspace_link_value

        vault_path = (
            await asyncio.to_thread(validate_workspace_link_value, updates["vault_path"])
            if updates["vault_path"]
            else None
        )
        await _set_vault_path_entry(db, project_id, vault_path)

    if "description" in updates and updates["description"] is not None:
        project.description = str(updates["description"]).strip()
    if "category" in updates and updates["category"] is not None:
        project.category = str(updates["category"]).strip() or "web"
    if "tech_stack" in updates:
        project.tech_stack = _normalize_tech_stack(updates["tech_stack"])
    if "display_order" in updates and updates["display_order"] is not None:
        project.display_order = int(updates["display_order"])
    if "is_pinned" in updates and updates["is_pinned"] is not None:
        project.is_pinned = bool(updates["is_pinned"])

    project.updated_at = datetime.now(IST)
    await db.flush()
    await db.refresh(project)

    return {
        "status": "success",
        "project": _serialize_project(project, repo_url=repo_url, vault_path=vault_path),
    }


@router.delete("/projects/{project_id}")
async def api_delete_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Delete a tracked project from PostgreSQL."""
    res = await db.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    await db.delete(project)
    repo_map = await _load_repo_url_map(db)
    if project_id in repo_map:
        await _set_repo_url_entry(db, project_id, None)
    vault_map = await _load_vault_path_map(db)
    if project_id in vault_map:
        await _set_vault_path_entry(db, project_id, None)

    return {"status": "success", "deleted": project_id}


@router.post("/projects/check-status")
async def api_check_all_projects_status(db: AsyncSession = Depends(get_db)):
    """Probe reachability for all tracked projects concurrently with bounded timeout."""
    res = await db.execute(
        select(Project).order_by(
            Project.is_pinned.desc(),
            Project.display_order.asc(),
            Project.created_at.asc(),
        )
    )
    projects = list(res.scalars().all())
    repo_map = await _load_repo_url_map(db)

    sem = asyncio.Semaphore(5)

    async def _bounded_probe(proj: Project) -> Dict[str, Any]:
        async with sem:
            return await _probe_single_target(proj.health_url or proj.url)

    probe_results = await asyncio.gather(*(_bounded_probe(p) for p in projects))
    for proj, probe in zip(projects, probe_results):
        _apply_probe_result(proj, probe)

    await db.flush()
    serialized = [_serialize_project(p, repo_url=repo_map.get(p.id)) for p in projects]
    return {
        "status": "success",
        "projects": serialized,
        "checked_count": len(serialized),
    }


@router.post("/projects/{project_id}/check-status")
async def api_check_project_status(
    project_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Probe reachability for a single project and persist status/latency in PostgreSQL."""
    res = await db.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    probe = await _probe_single_target(project.health_url or project.url)
    _apply_probe_result(project, probe)
    await db.flush()
    await db.refresh(project)

    repo_map = await _load_repo_url_map(db)
    return {
        "status": "success",
        "project": _serialize_project(project, repo_url=repo_map.get(project.id)),
    }
