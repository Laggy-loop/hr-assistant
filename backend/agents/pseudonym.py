"""Pseudonymization: internal person ids -> stable pseudonymous `pid` values.

BUILD-SPEC §3: "All person references use a pseudonymous id `pid` (HMAC of
internal id with a server secret). Real names live only in `person_identity`
(never joined into anything sent to an LLM)."

The secret comes from the PID_SECRET env var (see .env.example). A fixed
development-only default keeps synthetic generation deterministic locally;
deployments must override it.

HMAC is one-way: the internal id cannot be recovered from a pid, and the
pid -> display_name mapping lives only in the `person_identity` table.
"""

from __future__ import annotations

import hashlib
import hmac
import os

DEV_ONLY_DEFAULT_SECRET = "dev-only-synthetic-secret-not-for-deployment"


def _secret() -> bytes:
    raw = os.environ.get("PID_SECRET", DEV_ONLY_DEFAULT_SECRET)
    return raw.encode("utf-8")


def pseudonymize(internal_id: str) -> str:
    """Return the stable pseudonymous id for an internal person id.

    Deterministic for a given secret: same input -> same pid across runs,
    which the synthetic generator and tests rely on.
    """
    digest = hmac.new(_secret(), internal_id.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"p-{digest[:16]}"
