#!/usr/bin/env python
"""'No real data' guard (PLATFORM-STANDARDS §5.5): every tracked file under
data/ and e2e/ must carry a synthetic marker (synthetic: true, SYNTHETIC, or
'synthetic' in a header comment). CI fails otherwise."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKERS = ("synthetic: true", "SYNTHETIC", "synthetic")
# Dependency lockfiles are generated infrastructure, never fixtures: they hold
# no data and cannot carry a marker (npm rewrites them verbatim).
NOT_FIXTURES = {"package-lock.json"}


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "data/", "e2e/"], capture_output=True, text=True, check=True
    ).stdout
    return [line.strip() for line in out.splitlines() if line.strip()]


def main() -> int:
    missing: list[str] = []
    for rel in tracked_files():
        path = ROOT / rel
        if not path.is_file() or path.name in NOT_FIXTURES:
            continue
        if path.suffix not in {
            ".py",
            ".md",
            ".json",
            ".jsonl",
            ".yaml",
            ".yml",
            ".txt",
            ".csv",
        }:
            continue  # binary assets (fonts, images) are not fixtures
        head = path.read_text(encoding="utf-8", errors="ignore").lower()
        if not any(marker.lower() in head for marker in MARKERS):
            missing.append(rel)
    if missing:
        print("files missing a synthetic marker:")
        for rel in missing:
            print(" -", rel)
        return 1
    print(
        f"synthetic guard OK ({len(tracked_files())} tracked files under data/ + e2e/)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
