#!/usr/bin/env python3
"""
One-time idempotent migration script to separate read-only seed fixtures
from mutable runtime state in OmniDash.

Seed (tracked in git):
  data/seed/quant_puzzles.json
  data/seed/typing/snippets.json
  data/seed/typing/decision_lab.json
  data/seed/typing/complexity_explorables.json

Runtime (gitignored):
  data/runtime/omnidash.db*
  data/runtime/config.json
  data/runtime/courses.json
  data/runtime/deadlines.json
  data/runtime/ritual_history.json
  data/runtime/timer_sessions.json
  data/runtime/cf_cache.json
  data/runtime/leetcode_cache.json
  data/runtime/github_cache.json
  data/runtime/contests_cache.json
  data/runtime/typing/stats.json
"""
import os
import shutil

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
SEED_DIR = os.path.join(DATA_DIR, "seed")
RUNTIME_DIR = os.path.join(DATA_DIR, "runtime")

SEED_FILES = [
    "quant_puzzles.json",
    ("typing/snippets.json", "typing/snippets.json"),
    ("typing/decision_lab.json", "typing/decision_lab.json"),
    ("typing/complexity_explorables.json", "typing/complexity_explorables.json"),
]

RUNTIME_FILES = [
    "omnidash.db",
    "omnidash.db-shm",
    "omnidash.db-wal",
    "config.json",
    "courses.json",
    "deadlines.json",
    "ritual_history.json",
    "timer_sessions.json",
    "cf_cache.json",
    "leetcode_cache.json",
    "github_cache.json",
    "contests_cache.json",
    ("typing/stats.json", "typing/stats.json"),
]


def migrate():
    os.makedirs(os.path.join(SEED_DIR, "typing"), exist_ok=True)
    os.makedirs(os.path.join(RUNTIME_DIR, "typing"), exist_ok=True)

    # 1. Relocate seed files
    for item in SEED_FILES:
        src_rel = item if isinstance(item, str) else item[0]
        dst_rel = item if isinstance(item, str) else item[1]
        src = os.path.join(DATA_DIR, src_rel)
        dst = os.path.join(SEED_DIR, dst_rel)

        # If source is an actual file (not already a symlink), copy to seed
        if os.path.exists(src) and not os.path.islink(src):
            if not os.path.exists(dst):
                shutil.copy2(src, dst)
                print(f"[SEED] Copied {src_rel} -> data/seed/{dst_rel}")
            # Replace legacy src with relative symlink for backwards compatibility
            os.remove(src)
            rel_target = os.path.relpath(dst, os.path.dirname(src))
            os.symlink(rel_target, src)
            print(f"[SYMLINK] data/{src_rel} -> {rel_target}")
        elif not os.path.exists(src) and os.path.exists(dst):
            # Create symlink back if missing
            rel_target = os.path.relpath(dst, os.path.dirname(src))
            os.symlink(rel_target, src)
            print(f"[SYMLINK] data/{src_rel} -> {rel_target}")

    # 2. Relocate runtime files
    for item in RUNTIME_FILES:
        src_rel = item if isinstance(item, str) else item[0]
        dst_rel = item if isinstance(item, str) else item[1]
        src = os.path.join(DATA_DIR, src_rel)
        dst = os.path.join(RUNTIME_DIR, dst_rel)

        # If source is an actual file (not already a symlink), move to runtime
        if os.path.exists(src) and not os.path.islink(src):
            if not os.path.exists(dst):
                shutil.move(src, dst)
                print(f"[RUNTIME] Moved {src_rel} -> data/runtime/{dst_rel}")
            else:
                os.remove(src)
            # Create backward-compatibility symlink
            rel_target = os.path.relpath(dst, os.path.dirname(src))
            os.symlink(rel_target, src)
            print(f"[SYMLINK] data/{src_rel} -> {rel_target}")
        elif not os.path.exists(src) and os.path.exists(dst):
            # Create symlink back if missing
            rel_target = os.path.relpath(dst, os.path.dirname(src))
            os.symlink(rel_target, src)
            print(f"[SYMLINK] data/{src_rel} -> {rel_target}")

    print("Data layout migration completed successfully.")


if __name__ == "__main__":
    migrate()
