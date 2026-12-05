"""
Pytest configuration and isolation fixtures for OmniDash.
Guarantees tests run against an isolated temporary environment and never mutate data/.
"""

import os
import shutil
import tempfile
import pytest
from backend.core.config import settings
from backend.services.db import init_db


@pytest.fixture(scope="session", autouse=True)
def isolated_test_environment():
    temp_dir = tempfile.mkdtemp(prefix="omnidash_test_env_")
    test_db = os.path.join(temp_dir, "test_omnidash.db")
    test_config = os.path.join(temp_dir, "test_config.json")
    test_courses = os.path.join(temp_dir, "test_courses.json")
    test_deadlines = os.path.join(temp_dir, "test_deadlines.json")
    test_timer = os.path.join(temp_dir, "test_timer_sessions.json")
    test_typing_dir = os.path.join(temp_dir, "typing")
    os.makedirs(test_typing_dir, exist_ok=True)
    test_snippets = os.path.join(test_typing_dir, "snippets.json")
    test_typing_stats = os.path.join(test_typing_dir, "stats.json")
    test_math_mastery = os.path.join(temp_dir, "test_math_mastery.json")
    test_vault = os.path.join(temp_dir, "user_vault")
    os.makedirs(test_vault, exist_ok=True)

    # Copy initial files if they exist
    if os.path.exists(settings.DB_FILE):
        shutil.copy2(settings.DB_FILE, test_db)
    if os.path.exists(settings.CONFIG_FILE):
        shutil.copy2(settings.CONFIG_FILE, test_config)
    if os.path.exists(settings.TYPING_DIR):
        for fname in os.listdir(settings.TYPING_DIR):
            if fname.endswith(".json"):
                shutil.copy2(os.path.join(settings.TYPING_DIR, fname), os.path.join(test_typing_dir, fname))

    orig_db = settings.DB_FILE
    orig_config = settings.CONFIG_FILE
    orig_courses = settings.COURSES_FILE
    orig_deadlines = settings.DEADLINES_FILE
    orig_timer = settings.TIMER_SESSIONS_FILE
    orig_typing_snippets = settings.TYPING_SNIPPETS_FILE
    orig_typing_stats = settings.TYPING_STATS_FILE
    orig_typing_dir = settings.TYPING_DIR
    orig_math_mastery = getattr(settings, "MATH_MASTERY_FILE", None)
    orig_vault_env = os.environ.get("OMNIDASH_VAULT_DIR")

    settings.DB_FILE = test_db
    settings.CONFIG_FILE = test_config
    settings.COURSES_FILE = test_courses
    settings.DEADLINES_FILE = test_deadlines
    settings.TIMER_SESSIONS_FILE = test_timer
    settings.TYPING_DIR = test_typing_dir
    settings.TYPING_SNIPPETS_FILE = test_snippets
    settings.TYPING_STATS_FILE = test_typing_stats
    settings.MATH_MASTERY_FILE = test_math_mastery
    os.environ["OMNIDASH_VAULT_DIR"] = test_vault

    # Force re-init DB on test_db
    init_db(force=True)

    yield

    settings.DB_FILE = orig_db
    settings.CONFIG_FILE = orig_config
    settings.COURSES_FILE = orig_courses
    settings.DEADLINES_FILE = orig_deadlines
    settings.TIMER_SESSIONS_FILE = orig_timer
    settings.TYPING_DIR = orig_typing_dir
    settings.TYPING_SNIPPETS_FILE = orig_typing_snippets
    settings.TYPING_STATS_FILE = orig_typing_stats
    if orig_math_mastery:
        settings.MATH_MASTERY_FILE = orig_math_mastery
    if orig_vault_env is not None:
        os.environ["OMNIDASH_VAULT_DIR"] = orig_vault_env
    else:
        os.environ.pop("OMNIDASH_VAULT_DIR", None)
    shutil.rmtree(temp_dir, ignore_errors=True)
