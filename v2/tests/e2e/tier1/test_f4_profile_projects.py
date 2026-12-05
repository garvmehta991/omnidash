"""Tier 1 Feature Coverage — F4: Profile Dual Pages — Projects Tab & Live Status (6 tests)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import httpx

from v2.tests.e2e.helpers import assertions, fixtures_data

if TYPE_CHECKING:
    from playwright.sync_api import Page


def _extract_project(payload: dict[str, Any]) -> dict[str, Any]:
    val = payload.get("project")
    if isinstance(val, dict):
        return val
    return payload


def _extract_projects(payload: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    for key in ("projects", "items", "data"):
        val = payload.get(key)
        if isinstance(val, list):
            return val
    return []


def _seed_project(
    api_client: httpx.Client,
    base_url: str,
    **overrides: Any,
) -> dict[str, Any]:
    payload = fixtures_data.make_project(base_url, **overrides)
    resp = api_client.post("/api/v2/projects", json=payload)
    assert resp.status_code in (200, 201), f"Seed project failed: {resp.status_code} {resp.text}"
    return _extract_project(resp.json())


def test_t1_f4_01_switch_between_analytics_and_projects_tabs(
    page: Page,
) -> None:
    """T1-F4-01: Switching between Analytics and Projects tabs fetches projects and preserves theme."""
    from playwright.sync_api import expect

    page.goto("/profile", wait_until="networkidle")
    assertions.assert_section_theme(page, "profile", expect_radial=True)

    projects_tab = page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first
    with page.expect_response(
        lambda r: "/api/v2/projects" in r.url and r.request.method == "GET"
    ) as proj_info:
        projects_tab.click()
    assert proj_info.value.status == 200

    expect(page.get_by_role("button", name=re.compile(r"Add Project", re.I)).first).to_be_visible()
    assertions.assert_section_theme(page, "profile", expect_radial=True)

    analytics_tab = page.locator(".od-tabs").get_by_text(re.compile(r"Analytics", re.I)).first
    analytics_tab.click()
    expect(page.locator(".profile-hero-card")).to_be_visible()


def test_t1_f4_02_add_new_project_via_ui_modal(
    page: Page,
    api_client: httpx.Client,
    local_probe_server: dict[str, str],
) -> None:
    """T1-F4-02: Add Project modal creates project in Postgres and persists across reload."""
    from playwright.sync_api import expect

    page.goto("/profile", wait_until="networkidle")
    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()

    page.get_by_role("button", name=re.compile(r"Add Project", re.I)).first.click()
    page.get_by_label(re.compile(r"^Name", re.I)).or_(
        page.get_by_placeholder(re.compile(r"project name", re.I))
    ).first.fill("Local Mock")
    page.get_by_label(re.compile(r"^(App )?URL$", re.I)).or_(
        page.get_by_placeholder(re.compile(r"https?:", re.I))
    ).first.fill(local_probe_server["ok_url"])

    health_in = page.get_by_label(re.compile(r"Health", re.I)).first
    if health_in.count() > 0 and health_in.is_visible():
        health_in.fill(local_probe_server["ok_url"])

    desc_in = page.get_by_label(re.compile(r"Description", re.I)).first
    if desc_in.count() > 0 and desc_in.is_visible():
        desc_in.fill("E2E health monitored app")

    tags_in = page.get_by_label(re.compile(r"Tech|Tags|Stack", re.I)).first
    if tags_in.count() > 0 and tags_in.is_visible():
        tags_in.fill("fastapi,react")

    with page.expect_response(
        lambda r: "/api/v2/projects" in r.url and r.request.method == "POST"
    ) as create_info:
        page.get_by_role("button", name=re.compile(r"Save|Create|Add", re.I)).last.click()
    assert create_info.value.status in (200, 201)

    expect(page.get_by_text("Local Mock").first).to_be_visible()

    page.reload(wait_until="networkidle")
    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()
    expect(page.get_by_text("Local Mock").first).to_be_visible()

    projects = _extract_projects(api_client.get("/api/v2/projects").json())
    assert any(p.get("name") == "Local Mock" for p in projects)


def test_t1_f4_03_edit_project_metadata(
    page: Page,
    api_client: httpx.Client,
    local_probe_server: dict[str, str],
) -> None:
    """T1-F4-03: Edit project updates name and pinned flag via PATCH and persists."""
    from playwright.sync_api import expect

    created = _seed_project(api_client, local_probe_server["base_url"], name="Local Mock")
    proj_id = created["id"]

    page.goto("/profile", wait_until="networkidle")
    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()
    expect(page.get_by_text("Local Mock").first).to_be_visible()

    page.get_by_role("button", name=re.compile(r"Edit", re.I)).first.click()
    name_in = page.get_by_label(re.compile(r"^Name", re.I)).first
    expect(name_in).to_be_visible()
    name_in.fill("Local Mock v2")

    pin_box = page.get_by_label(re.compile(r"Pin", re.I)).first
    if pin_box.count() > 0 and pin_box.is_visible():
        pin_box.check()

    with page.expect_response(
        lambda r: f"/api/v2/projects/{proj_id}" in r.url
        and r.request.method in ("PATCH", "PUT")
    ) as patch_info:
        page.get_by_role("button", name=re.compile(r"Save|Update", re.I)).last.click()
    assert patch_info.value.status == 200

    page.reload(wait_until="networkidle")
    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()
    expect(page.get_by_text("Local Mock v2").first).to_be_visible()


def test_t1_f4_04_delete_project(
    page: Page,
    api_client: httpx.Client,
    local_probe_server: dict[str, str],
) -> None:
    """T1-F4-04: Delete project removes card from UI and Postgres projects table."""
    from playwright.sync_api import expect

    created = _seed_project(api_client, local_probe_server["base_url"], name="Disposable App")
    proj_id = created["id"]

    page.goto("/profile", wait_until="networkidle")
    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()
    expect(page.get_by_text("Disposable App").first).to_be_visible()

    with page.expect_response(
        lambda r: f"/api/v2/projects/{proj_id}" in r.url and r.request.method == "DELETE"
    ) as del_info:
        page.get_by_role("button", name=re.compile(r"Delete|Remove", re.I)).first.click()
        confirm = page.get_by_role("button", name=re.compile(r"Confirm|Yes|Delete", re.I))
        if confirm.count() > 1:
            confirm.last.click()
    assert del_info.value.status == 200

    expect(page.get_by_text("Disposable App")).to_have_count(0)
    page.reload(wait_until="networkidle")
    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()
    expect(page.get_by_text("Disposable App")).to_have_count(0)
    assert not _extract_projects(api_client.get("/api/v2/projects").json())


def test_t1_f4_05_live_reachability_status_poll(
    page: Page,
    api_client: httpx.Client,
    local_probe_server: dict[str, str],
) -> None:
    """T1-F4-05: Live reachability check reports online (200) vs degraded (503) accurately."""
    from playwright.sync_api import expect

    _seed_project(
        api_client,
        local_probe_server["base_url"],
        name="Healthy Probe",
        url=local_probe_server["ok_url"],
        health_url=local_probe_server["ok_url"],
    )
    _seed_project(
        api_client,
        local_probe_server["base_url"],
        name="Degraded Probe",
        url=local_probe_server["degraded_url"],
        health_url=local_probe_server["degraded_url"],
    )

    page.goto("/profile", wait_until="networkidle")
    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()

    check_btn = page.get_by_role("button", name=re.compile(r"Check Status|Refresh All", re.I)).first
    expect(check_btn).to_be_visible()
    with page.expect_response(
        lambda r: "/api/v2/projects/check-status" in r.url and r.request.method == "POST"
    ) as poll_info:
        check_btn.click()
    assert poll_info.value.status == 200

    projects = _extract_projects(api_client.get("/api/v2/projects").json())
    by_name = {p["name"]: p for p in projects}
    assert by_name["Healthy Probe"]["last_status"] == "online"
    assert by_name["Healthy Probe"]["last_status_code"] == 200
    assert (by_name["Healthy Probe"].get("last_latency_ms") or 0) >= 0
    assert by_name["Degraded Probe"]["last_status"] in ("degraded", "offline")

    expect(page.get_by_text(re.compile(r"\bonline\b", re.I)).first).to_be_visible()
    expect(page.get_by_text(re.compile(r"\b(degraded|offline)\b", re.I)).first).to_be_visible()


def test_t1_f4_06_direct_visit_and_repo_link_security_attributes(
    page: Page,
    api_client: httpx.Client,
    local_probe_server: dict[str, str],
) -> None:
    """T1-F4-06: Visit and Repo external links enforce target=_blank and noopener noreferrer."""
    from playwright.sync_api import expect

    _seed_project(
        api_client,
        local_probe_server["base_url"],
        name="Linked Service",
        url=local_probe_server["ok_url"],
        health_url=local_probe_server["ok_url"],
        repo_url="https://github.com/example/omnidash-v2-e2e",
    )

    page.goto("/profile", wait_until="networkidle")
    page.locator(".od-tabs").get_by_text(re.compile(r"Projects", re.I)).first.click()

    visit_link = page.locator(f'a[href="{local_probe_server["ok_url"]}"]').first
    expect(visit_link).to_be_visible()
    assert visit_link.get_attribute("target") == "_blank"
    assert {"noopener", "noreferrer"} <= set((visit_link.get_attribute("rel") or "").lower().split())

    repo_link = page.locator('a[href="https://github.com/example/omnidash-v2-e2e"]').first
    expect(repo_link).to_be_visible()
    assert repo_link.get_attribute("target") == "_blank"
    assert {"noopener", "noreferrer"} <= set((repo_link.get_attribute("rel") or "").lower().split())
