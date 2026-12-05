"""
OmniDash v2 Contests & Developer Profile Telemetry Router.
Serves upcoming contests, Codeforces/LeetCode/GitHub telemetry, and Deep Work focus analytics.
"""

import asyncio
import concurrent.futures
import logging
import re
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

from v2.backend.core.security import scrub_sensitive_config
from v2.backend.services.contests import get_contest_data, refresh_contests
from v2.backend.services.config import load_config, save_config
from v2.backend.services.codeforces import (
    get_cf_stats,
    load_leetcode_cache,
    load_github_cache,
    fetch_cf_user_stats,
    fetch_leetcode_stats,
    fetch_github_stats,
)
from v2.backend.services.timer import get_timer_summary

logger = logging.getLogger("omnidash.v2.profile")
router = APIRouter(prefix="/api/v2", tags=["contests_and_profile"])


class ProfileEditPayload(BaseModel):
    display_name: Optional[str] = None
    batch: Optional[str] = None
    target_role: Optional[str] = None
    cf_handle: Optional[str] = None
    leetcode_handle: Optional[str] = None
    github_handle: Optional[str] = None
    codechef_handle: Optional[str] = None
    atcoder_handle: Optional[str] = None
    hackerrank_handle: Optional[str] = None
    handles: Optional[Dict[str, str]] = None


@router.get("/contests")
async def api_get_contests():
    data = await asyncio.to_thread(get_contest_data)
    return data


@router.post("/contests/refresh")
async def api_refresh_contests():
    res = await asyncio.to_thread(refresh_contests, load_config)
    return res


def _do_background_sync(cf_handle: str, lc_handle: str, gh_handle: str):
    import os
    if (
        os.environ.get("PYTEST_CURRENT_TEST")
        or os.environ.get("OMNIDASH_DISABLE_WATCHERS", "").lower() in ("1", "true", "yes")
    ):
        logger.info("Skipping live external sync under test/watcher-disabled runtime")
        return
    logger.info("Starting live background sync for %s, %s, %s", cf_handle, lc_handle, gh_handle)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = []
        if cf_handle:
            futures.append(executor.submit(fetch_cf_user_stats, cf_handle, force_profile_scrape=True))
        if lc_handle:
            futures.append(executor.submit(fetch_leetcode_stats, lc_handle))
        if gh_handle:
            futures.append(executor.submit(fetch_github_stats, gh_handle))
        concurrent.futures.wait(futures, timeout=12)
    logger.info("Completed live background sync")


@router.get("/profile/cp")
async def api_get_cp_profile():
    cfg = await asyncio.to_thread(load_config)
    handles = cfg.get("handles", {})
    cf_handle = handles.get("codeforces") or cfg.get("cf_handle", "garvmehta991")
    lc_handle = handles.get("leetcode", "garv-iitr")
    gh_handle = handles.get("github", "garvmehta991")

    cf_stats = await asyncio.to_thread(get_cf_stats)
    leetcode_stats = await asyncio.to_thread(load_leetcode_cache, lc_handle)
    github_stats = await asyncio.to_thread(load_github_cache, gh_handle)
    timer_summary = await asyncio.to_thread(get_timer_summary, "365d")

    return {
        "status": "success",
        "profile": {
            "display_name": cfg.get("display_name", "Garv Mehta"),
            "batch": cfg.get("batch", "25CS2"),
            "target_role": cfg.get("target_role", "High-Frequency Quantitative Trader & Core Systems Engineer"),
            "handle": cf_handle,
            "handles": handles,
        },
        "codeforces": cf_stats,
        "leetcode": leetcode_stats,
        "github": github_stats,
        "focus_summary": timer_summary,
    }


@router.post("/profile/sync")
async def api_sync_profile():
    cfg = await asyncio.to_thread(load_config)
    handles = cfg.get("handles", {})
    cf_handle = handles.get("codeforces") or cfg.get("cf_handle", "garvmehta991")
    lc_handle = handles.get("leetcode", "garv-iitr")
    gh_handle = handles.get("github", "garvmehta991")

    # Perform concurrent sync in thread pool
    await asyncio.to_thread(_do_background_sync, cf_handle, lc_handle, gh_handle)

    # Return refreshed stats
    cf_stats = await asyncio.to_thread(get_cf_stats)
    leetcode_stats = await asyncio.to_thread(load_leetcode_cache, lc_handle)
    github_stats = await asyncio.to_thread(load_github_cache, gh_handle)
    timer_summary = await asyncio.to_thread(get_timer_summary, "365d")

    return {
        "status": "success",
        "message": "Stats successfully synchronized",
        "codeforces": cf_stats,
        "leetcode": leetcode_stats,
        "github": github_stats,
        "focus_summary": timer_summary,
    }


_HANDLE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def _validate_handle(raw: str, field_name: str) -> str:
    cleaned = raw.strip()
    if cleaned and not _HANDLE_RE.match(cleaned):
        raise HTTPException(
            status_code=422,
            detail=f"{field_name} may contain only letters, digits, underscores, hyphens, and dots",
        )
    return cleaned


@router.post("/profile/edit")
async def api_edit_profile(payload: ProfileEditPayload):
    cfg = await asyncio.to_thread(load_config)
    if "handles" not in cfg or not isinstance(cfg["handles"], dict):
        cfg["handles"] = {}

    if payload.display_name is not None:
        clean_name = payload.display_name.strip()
        if not clean_name or len(clean_name) > 120:
            raise HTTPException(
                status_code=422, detail="display_name must be 1..120 non-whitespace chars"
            )
        cfg["display_name"] = clean_name
    if payload.batch is not None:
        clean_batch = payload.batch.strip()
        if clean_batch and len(clean_batch) > 64:
            raise HTTPException(status_code=422, detail="batch must be <= 64 chars")
        if clean_batch:
            cfg["batch"] = clean_batch
    if payload.target_role is not None:
        clean_role = payload.target_role.strip()
        if clean_role and len(clean_role) > 160:
            raise HTTPException(status_code=422, detail="target_role must be <= 160 chars")
        if clean_role:
            cfg["target_role"] = clean_role
    if payload.cf_handle:
        clean_cf = _validate_handle(payload.cf_handle, "cf_handle")
        cfg["cf_handle"] = clean_cf
        cfg["handles"]["codeforces"] = clean_cf
    if payload.leetcode_handle:
        cfg["handles"]["leetcode"] = _validate_handle(payload.leetcode_handle, "leetcode_handle")
    if payload.github_handle:
        cfg["handles"]["github"] = _validate_handle(payload.github_handle, "github_handle")
    if payload.codechef_handle:
        cfg["handles"]["codechef"] = _validate_handle(payload.codechef_handle, "codechef_handle")
    if payload.atcoder_handle:
        cfg["handles"]["atcoder"] = _validate_handle(payload.atcoder_handle, "atcoder_handle")
    if payload.hackerrank_handle:
        cfg["handles"]["hackerrank"] = _validate_handle(payload.hackerrank_handle, "hackerrank_handle")
    if payload.handles and isinstance(payload.handles, dict):
        for k, v in payload.handles.items():
            if isinstance(v, str) and v.strip():
                cfg["handles"][str(k)] = _validate_handle(v, f"handles.{k}")
            else:
                cfg["handles"][str(k)] = v

    await asyncio.to_thread(save_config, cfg)

    # Trigger background sync with new handles
    cf_h = cfg["handles"].get("codeforces") or cfg.get("cf_handle", "garvmehta991")
    lc_h = cfg["handles"].get("leetcode", "garv-iitr")
    gh_h = cfg["handles"].get("github", "garvmehta991")
    asyncio.create_task(asyncio.to_thread(_do_background_sync, cf_h, lc_h, gh_h))

    return {"status": "success", "profile": scrub_sensitive_config(cfg)}
