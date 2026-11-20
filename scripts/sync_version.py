#!/usr/bin/env python
"""Keep VERSION (single source of truth) in sync with backend/pyproject.toml
and frontend/package.json (PLATFORM-STANDARDS §7.2).

Usage: python scripts/sync_version.py [--check]
  --check  exit 1 if out of sync (CI), no writes.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_version() -> str:
    return (ROOT / "VERSION").read_text(encoding="utf-8").strip()


def check_pyproject(v: str) -> list[str]:
    text = (ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return (
        []
        if m and m.group(1) == v
        else [f"backend/pyproject.toml version={m.group(1) if m else '?'!r} != {v!r}"]
    )


def check_package_json(v: str) -> list[str]:
    data = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    return (
        []
        if data.get("version") == v
        else [f"frontend/package.json version={data.get('version')!r} != {v!r}"]
    )


def write_pyproject(v: str) -> None:
    p = ROOT / "backend" / "pyproject.toml"
    text = p.read_text(encoding="utf-8")
    p.write_text(
        re.sub(
            r'^version\s*=\s*"[^"]+"',
            f'version = "{v}"',
            text,
            count=1,
            flags=re.MULTILINE,
        ),
        encoding="utf-8",
    )


def write_package_json(v: str) -> None:
    p = ROOT / "frontend" / "package.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    data["version"] = v
    p.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main() -> int:
    check = "--check" in sys.argv
    version = read_version()
    problems = check_pyproject(version) + check_package_json(version)
    if not problems:
        print(f"versions in sync: {version}")
        return 0
    if check:
        print("VERSION MISMATCH:")
        for problem in problems:
            print(" -", problem)
        return 1
    write_pyproject(version)
    write_package_json(version)
    print(f"synced to VERSION {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
