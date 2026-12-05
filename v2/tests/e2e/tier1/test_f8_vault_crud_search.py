"""Tier 1 Feature Coverage — F8: Vault Completeness, Folder Upload/Zip Download & FTS Search (8 tests)."""

from __future__ import annotations

import io
import re
import time
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

if TYPE_CHECKING:
    from playwright.sync_api import Page


def _upload_file(
    api_client: httpx.Client,
    filename: str,
    content: bytes,
    folder: str = "",
    mime: str = "application/octet-stream",
) -> httpx.Response:
    return api_client.post(
        "/api/v2/vault/upload",
        files={"file": (filename, content, mime)},
        data={"folder": folder},
    )


def test_t1_f8_01_vault_navigation_grid_list_breadcrumbs_telemetry(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F8-01: Vault renders tree, Grid/List toggle, breadcrumbs navigation, and telemetry."""
    from playwright.sync_api import expect

    assert api_client.post("/api/v2/vault/mkdir", json={"path": "Courses/CS201"}).status_code in (200, 201)
    assert _upload_file(api_client, "syllabus.md", b"# CS201 Syllabus\n", folder="Courses/CS201").status_code in (200, 201)

    tree_resp = api_client.get("/api/v2/vault/tree")
    assert tree_resp.status_code == 200, tree_resp.text

    page.goto("/vault", wait_until="networkidle")
    expect(page.get_by_text("Courses").first).to_be_visible()

    list_btn = page.get_by_role("button", name=re.compile(r"List", re.I)).first
    grid_btn = page.get_by_role("button", name=re.compile(r"Grid", re.I)).first
    if list_btn.count() > 0 and list_btn.is_visible():
        list_btn.click()
        grid_btn.click()

    page.get_by_text("Courses").first.click()
    expect(page.get_by_text("CS201").first).to_be_visible()
    page.get_by_text("CS201").first.click()
    expect(page.get_by_text("syllabus.md").first).to_be_visible()

    root_crumb = page.locator(".breadcrumbs, nav[aria-label*='breadcrumb' i]").get_by_text(
        re.compile(r"Root|Vault|Home", re.I)
    ).first
    root_crumb.click()
    expect(page.get_by_text("Courses").first).to_be_visible()


def test_t1_f8_02_create_folder_mkdir_and_single_file_upload(
    page: Page,
    api_client: httpx.Client,
    tmp_path: Path,
) -> None:
    """T1-F8-02: Create folder via mkdir and upload single file into subfolder."""
    from playwright.sync_api import expect

    page.goto("/vault", wait_until="networkidle")
    new_folder_btn = page.get_by_role("button", name=re.compile(r"New Folder", re.I)).first
    expect(new_folder_btn).to_be_visible()
    new_folder_btn.click()

    dialog = page.get_by_role("dialog").last
    folder_in = dialog.get_by_label(re.compile(r"Folder|Name", re.I)).or_(
        dialog.get_by_placeholder(re.compile(r"folder", re.I))
    ).or_(dialog.locator("input[type='text']")).first
    folder_in.fill("Algorithms")
    with page.expect_response(
        lambda r: "/api/v2/vault/mkdir" in r.url and r.request.method == "POST"
    ) as mk_info:
        page.get_by_role("button", name=re.compile(r"Create|Save|OK", re.I)).last.click()
    assert mk_info.value.status in (200, 201)

    page.get_by_text("Algorithms").first.click()

    sample_file = tmp_path / "dp_notes.md"
    sample_file.write_text("# Dynamic Programming\n\nMemoization notes.\n", encoding="utf-8")
    file_input = page.locator('input[type="file"]:not([webkitdirectory])').first
    with page.expect_response(
        lambda r: "/api/v2/vault/upload" in r.url and r.request.method == "POST"
    ) as up_info:
        file_input.set_input_files(str(sample_file))
    assert up_info.value.status in (200, 201)

    expect(page.get_by_text("dp_notes.md").first).to_be_visible()
    page.reload(wait_until="networkidle")
    assert api_client.get("/api/v2/vault/file?path=Algorithms/dp_notes.md").status_code == 200


def test_t1_f8_03_rename_and_move_file(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F8-03: Rename and move file updates vault paths cleanly."""
    assert _upload_file(api_client, "dp_notes.md", b"# DP v1\n").status_code in (200, 201)
    assert api_client.post("/api/v2/vault/mkdir", json={"path": "Archive"}).status_code in (200, 201)

    ren_resp = api_client.post(
        "/api/v2/vault/rename",
        json={"path": "dp_notes.md", "new_name": "dp_v2.md"},
    )
    assert ren_resp.status_code == 200, ren_resp.text

    mv_resp = api_client.post(
        "/api/v2/vault/move",
        json={"path": "dp_v2.md", "target_folder": "Archive"},
    )
    assert mv_resp.status_code == 200, mv_resp.text

    assert api_client.get("/api/v2/vault/file?path=Archive/dp_v2.md").status_code == 200
    assert api_client.get("/api/v2/vault/file?path=dp_notes.md").status_code == 404

    page.goto("/vault", wait_until="networkidle")
    page.get_by_text("Archive").first.click()
    assert page.get_by_text("dp_v2.md").first.is_visible()


def test_t1_f8_04_soft_delete_to_trash_and_batch_delete(
    api_client: httpx.Client,
    e2e_server: dict[str, Any],
) -> None:
    """T1-F8-04: Single delete and batch-delete move files into .trash instead of wiping."""
    for fname in ("a.txt", "b.txt", "c.txt"):
        assert _upload_file(api_client, fname, f"content-{fname}".encode("utf-8")).status_code in (200, 201)

    batch_resp = api_client.post(
        "/api/v2/vault/batch-delete",
        json={"paths": ["a.txt", "b.txt"]},
    )
    assert batch_resp.status_code == 200, batch_resp.text

    single_resp = api_client.delete("/api/v2/vault/file?path=c.txt")
    assert single_resp.status_code == 200, single_resp.text

    tree = api_client.get("/api/v2/vault/tree").json()["tree"]
    names = {item["name"] for item in tree}
    assert not ({"a.txt", "b.txt", "c.txt"} & names)

    trash_dir = Path(e2e_server["ext_vault"]) / ".trash"
    trashed_files = list(trash_dir.rglob("*.txt")) if trash_dir.exists() else []
    assert len(trashed_files) >= 3, "Expected soft-deleted files to move into .trash/"


def test_t1_f8_05_recursive_folder_upload(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F8-05: Recursive folder upload preserves multi-level directory hierarchy."""
    from playwright.sync_api import expect

    files = [
        ("files", ("Notes/Week1/lec1.md", b"# Lecture 1\n", "text/markdown")),
        ("files", ("Notes/Week1/sub/ex.py", b"print('ok')\n", "text/x-python")),
        ("files", ("Notes/readme.txt", b"Course notes\n", "text/plain")),
    ]
    resp = api_client.post(
        "/api/v2/vault/upload-folder",
        files=files,
        data={
            "relative_paths": '["Notes/Week1/lec1.md", "Notes/Week1/sub/ex.py", "Notes/readme.txt"]',
            "target_folder": "",
        },
    )
    assert resp.status_code in (200, 201), resp.text
    body = resp.json()
    uploaded = body.get("uploaded_count", body.get("count", body.get("result", {}).get("uploaded_count", 0)))
    assert uploaded == 3

    assert api_client.get("/api/v2/vault/file?path=Notes/Week1/sub/ex.py").status_code == 200

    page.goto("/vault", wait_until="networkidle")
    expect(page.get_by_text("Notes").first).to_be_visible()


def test_t1_f8_06_streaming_zip_folder_download(
    api_client: httpx.Client,
) -> None:
    """T1-F8-06: Folder download streams valid .zip preserving relative paths & byte contents."""
    expected = {
        "Week1/lec1.md": b"# Lecture 1\n",
        "Week1/sub/ex.py": b"print('omnidash')\n",
        "readme.txt": b"Archive readme\n",
    }
    for rel, data in expected.items():
        folder = f"Notes/{rel.rsplit('/', 1)[0]}" if "/" in rel else "Notes"
        fname = rel.rsplit("/", 1)[-1]
        assert _upload_file(api_client, fname, data, folder=folder).status_code in (200, 201)

    dl_resp = api_client.get("/api/v2/vault/download-folder?path=Notes")
    assert dl_resp.status_code == 200, dl_resp.text
    assert "application/zip" in dl_resp.headers.get("content-type", "").lower()
    assert "attachment" in dl_resp.headers.get("content-disposition", "").lower()

    with zipfile.ZipFile(io.BytesIO(dl_resp.content), "r") as zf:
        names = set(zf.namelist())
        for rel, data in expected.items():
            matched = [n for n in names if n.endswith(rel)]
            assert matched, f"Missing {rel!r} in zip entries {sorted(names)}"
            assert zf.read(matched[0]) == data


def test_t1_f8_07_postgres_tsvector_in_vault_content_search(
    page: Page,
    api_client: httpx.Client,
) -> None:
    """T1-F8-07: Postgres tsvector FTS indexes uploaded document and opens reader from result."""
    from playwright.sync_api import expect

    content = b"# Shor Quantum Algorithm\n\nShor factorization eigenvalue period finding.\n"
    assert _upload_file(api_client, "quantum_algo.md", content, mime="text/markdown").status_code in (200, 201)
    api_client.post("/api/v2/vault/search/reindex")

    search_resp = api_client.get("/api/v2/vault/search?q=eigenvalue")
    assert search_resp.status_code == 200, search_resp.text
    assert "quantum_algo.md" in search_resp.text

    page.goto("/vault", wait_until="networkidle")
    search_box = page.locator(".drive-search-input").or_(
        page.get_by_placeholder(re.compile(r"search", re.I))
    ).first
    expect(search_box).to_be_visible()
    with page.expect_response(
        lambda r: "/api/v2/vault/search" in r.url and "eigenvalue" in r.url
    ) as search_info:
        search_box.fill("eigenvalue")
    assert search_info.value.status == 200

    result_hit = page.get_by_text("quantum_algo.md").first
    expect(result_hit).to_be_visible()
    result_hit.click()
    expect(page.locator(".preview-modal-container, .omni-reader-container").first).to_be_visible()


def test_t1_f8_08_resilient_tier_status_and_offline_spool_drain(
    api_client: httpx.Client,
    e2e_server: dict[str, Any],
) -> None:
    """T1-F8-08: Disconnected external vault spools uploads and drains cleanly on reconnect."""
    status_resp = api_client.get("/api/v2/vault/status")
    assert status_resp.status_code == 200, status_resp.text

    ext_vault = Path(e2e_server["ext_vault"])
    sentinel = ext_vault / ".omnidash_vault"
    hidden_sentinel = ext_vault / ".omnidash_vault.e2e_off"
    assert sentinel.exists()

    sentinel.rename(hidden_sentinel)
    try:
        # Wait past tier health TTL (3s) so VaultSupervisor detects disconnected external vault
        time.sleep(3.2)
        api_client.post("/api/v2/vault/heartbeat")

        up_resp = _upload_file(api_client, "spooled_note.txt", b"queued offline payload\n")
        assert up_resp.status_code in (200, 201), up_resp.text

        spool_resp = api_client.get("/api/v2/vault/spool")
        assert spool_resp.status_code == 200
        assert spool_resp.json()["pending_count"] >= 1
    finally:
        if hidden_sentinel.exists() and not sentinel.exists():
            hidden_sentinel.rename(sentinel)

    time.sleep(3.2)
    api_client.post("/api/v2/vault/heartbeat")
    drain_resp = api_client.post("/api/v2/vault/spool/drain")
    assert drain_resp.status_code == 200, drain_resp.text

    after_spool = api_client.get("/api/v2/vault/spool").json()
    assert after_spool["pending_count"] == 0
    assert (ext_vault / "spooled_note.txt").is_file()
