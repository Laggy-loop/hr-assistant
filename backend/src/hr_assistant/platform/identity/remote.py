"""ERP / Saman identity adapters (SRS v0.2.2 §5.2): STUBS by decision.

The real connectors are a later-phase deliverable. Selecting either via
IDENTITY_PROVIDER raises a clear NotImplementedError at startup (AT-AUTH-06) —
the app never silently falls back to local auth.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.engine import Engine

from hr_assistant.platform.identity.ports import Principal


class ErpIdentityProvider:
    """Placeholder for the ERP (Hamkaran/Rahkaran) identity source."""

    source = "erp"

    def __init__(self, engine: Engine) -> None:
        raise NotImplementedError(
            "IDENTITY_PROVIDER=erp is not implemented in the alpha — the ERP "
            "connector is a later-phase adapter behind platform/identity ports"
        )

    def authenticate(self, username: str, password: str) -> Principal | None:
        raise NotImplementedError("ERP identity adapter is a later-phase deliverable")

    def get_principal(self, pid: str) -> Principal | None:
        raise NotImplementedError("ERP identity adapter is a later-phase deliverable")

    def list_team(self, manager_pid: str) -> set[str]:
        raise NotImplementedError("ERP identity adapter is a later-phase deliverable")

    def list_users(self) -> list[dict[str, Any]]:
        raise NotImplementedError("ERP identity adapter is a later-phase deliverable")


class SamanIdentityProvider(ErpIdentityProvider):
    """Placeholder for the Saman HR system identity source."""

    source = "saman"

    def __init__(self, engine: Engine) -> None:
        raise NotImplementedError(
            "IDENTITY_PROVIDER=saman is not implemented in the alpha — the "
            "Saman connector is a later-phase adapter behind platform/identity ports"
        )
