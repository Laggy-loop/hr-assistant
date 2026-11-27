"""Identity ports (SRS v0.2.2 §5.2): the swap-local-for-ERP seam.

Alpha uses `LocalIdentityProvider` (app_user table). ERP / Saman systems are
stub adapters — selecting them via IDENTITY_PROVIDER raises a clear
NotImplementedError at startup (AT-AUTH-06), never a silent fallback.

`Principal.display_name` must NEVER reach an LLM payload (AGENTS.md rule 6):
the adapter layer's IdentityRegistry blocks registered display names.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

RoleName = Literal["employee", "manager", "hr", "ceo"]


@dataclass(frozen=True)
class Principal:
    pid: str
    role: RoleName
    display_name: str  # never sent to the LLM
    manager_pid: str | None
    source: str  # "local" | "erp" | "saman"


class IdentityProvider(Protocol):
    """The only seam between the app and the identity source (§5.2)."""

    def authenticate(self, username: str, password: str) -> Principal | None: ...

    def get_principal(self, pid: str) -> Principal | None: ...

    def list_team(self, manager_pid: str) -> set[str]: ...

    @property
    def source(self) -> str: ...
