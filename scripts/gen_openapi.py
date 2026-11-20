#!/usr/bin/env python
"""Dump the OpenAPI schema (offline, via FastAPI's app.openapi()) to openapi.json.

The committed openapi.json is the contract snapshot: the frontend generates its
typed client from it (openapi-typescript) and CI fails if either drifts
(PLATFORM-STANDARDS §3/§5.4).

Usage: uv run --project backend python scripts/gen_openapi.py [--check]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "openapi.json"


def build_schema() -> dict:
    from hr_assistant.api.app import create_app
    from hr_assistant.core.settings import Settings

    app = create_app(Settings(environment="test", _env_file=None))
    return app.openapi()


def main() -> int:
    schema = build_schema()
    new = json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != new:
            print(
                "openapi.json is stale — run: uv run --project backend python scripts/gen_openapi.py"
            )
            return 1
        print("openapi.json up to date")
        return 0
    OUT.write_text(new, encoding="utf-8")
    print(f"wrote {OUT} ({len(new)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
