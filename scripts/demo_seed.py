#!/usr/bin/env python
"""Seed a RUNNING stack with the M7 demo dataset through its HTTP API.

`make demo` calls this, so the human demo and the automated e2e share ONE data
path (the e2e spec's beforeAll makes the same POST /dev/reset):

  1. POST /dev/reset                         people, demo accounts, golden set,
                                             policy corpus at v1
  2. POST /api/v1/alerts/recompute (as HR)  signal events, baselines, alerts

Synthetic data only; it cannot touch a pilot stack (the /dev routes do not
exist there). The stack must already be up. Output is ASCII so it survives any
Windows console code page - the Persian walkthrough is docs/DEMO-fa.md.

Usage:
  uv run --project backend python scripts/demo_seed.py [--base-url URL] [--no-recompute]
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from hr_assistant.platform.identity.local import DEMO_ACCOUNTS, DEMO_PASSWORD

from data.synthetic.generate import DEFAULT_OUT, generate

READY_TIMEOUT_S = 120


def ensure_synthetic_data() -> None:
    """The corpus must exist on the host (compose mounts it into the api), in
    its current shape: meta.json pins the date the frozen timeline is read at."""
    if not (DEFAULT_OUT / "meta.json").exists():
        generate(out_dir=DEFAULT_OUT)
        print(f"generated synthetic data in {DEFAULT_OUT}")


def wait_ready(client: httpx.Client) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_S
    while True:
        try:
            if client.get("/health").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() > deadline:
            raise SystemExit(
                f"the stack at {client.base_url} did not answer /health in time"
            )
        time.sleep(2)


def login(client: httpx.Client, role: str) -> dict[str, str]:
    """Bearer headers for the demo account of `role` (HR's is the one we need)."""
    username = next(
        name for name, _, account_role in DEMO_ACCOUNTS if account_role == role
    )
    resp = client.post(
        "/api/v1/auth/login", json={"username": username, "password": DEMO_PASSWORD}
    )
    resp.raise_for_status()
    return {"authorization": f"Bearer {resp.json()['access_token']}"}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Seed a running stack with the demo dataset."
    )
    parser.add_argument("--base-url", default="http://localhost:4173")
    parser.add_argument(
        "--no-recompute",
        action="store_true",
        help="skip the signal recompute (leave that demo beat to the presenter)",
    )
    args = parser.parse_args()
    ensure_synthetic_data()

    with httpx.Client(base_url=args.base_url, timeout=120) as client:
        wait_ready(client)
        reset = client.post("/dev/reset")
        reset.raise_for_status()
        seeded: dict[str, Any] = reset.json()

        tiers: Counter[str] = Counter()
        pending_hr = 0
        if not args.no_recompute:
            recompute = client.post(
                "/api/v1/alerts/recompute", headers=login(client, "hr")
            )
            recompute.raise_for_status()
            alerts = recompute.json()["alerts"]
            tiers.update(alert["tier"] for alert in alerts)
            pending_hr = sum(alert["status"] == "pending_hr" for alert in alerts)

    print("== demo dataset seeded (synthetic data only) ==")
    print(f"  base url       : {args.base_url}")
    print(f"  people         : {seeded['seeded_people']}")
    print(f"  demo accounts  : {len(DEMO_ACCOUNTS)} (employee, manager, hr, ceo)")
    print(f"  policies (v1)  : {seeded['policies_ingested']}")
    if args.no_recompute:
        print("  alerts         : not computed (--no-recompute)")
    else:
        by_tier = ", ".join(
            f"tier {tier}: {count}" for tier, count in sorted(tiers.items())
        )
        print(
            f"  alerts         : {sum(tiers.values())} ({by_tier or 'none'}; pending HR: {pending_hr})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
