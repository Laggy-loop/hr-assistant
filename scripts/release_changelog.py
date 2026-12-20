#!/usr/bin/env python
"""Turn the CHANGELOG "Unreleased" section into a release (keep-a-changelog):
a fresh empty "Unreleased" heading is left above the released one.

Usage: python scripts/release_changelog.py <version>   (called by scripts/release.sh)
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
UNRELEASED = "## [Unreleased]"


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: release_changelog.py <version>", file=sys.stderr)
        return 2
    version = sys.argv[1]
    text = CHANGELOG.read_text(encoding="utf-8")
    if UNRELEASED not in text:
        print("CHANGELOG.md has no '## [Unreleased]' section", file=sys.stderr)
        return 1
    body = text.split(UNRELEASED, 1)[1]
    if "[Unreleased]" in body or not body.strip():
        print(
            "'## [Unreleased]' is empty or duplicated - nothing to release",
            file=sys.stderr,
        )
        return 1
    heading = f"{UNRELEASED}\n\n## [{version}] — {date.today().isoformat()}"
    CHANGELOG.write_text(
        text.replace(UNRELEASED, heading, 1), encoding="utf-8", newline="\n"
    )
    print(f"CHANGELOG: Unreleased -> [{version}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
