"""Identity provider factory (SRS v0.2.2 §5.2): selected by IDENTITY_PROVIDER.

local (alpha default) | erp | saman. Non-local selection raises NotImplementedError
at startup (AT-AUTH-06) — the port is wired, the connectors come later.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.engine import Engine

from hr_assistant.platform.identity.local import LocalIdentityProvider

KNOWN_IDENTITY_PROVIDERS = ("local", "erp", "saman")


def get_identity_provider(engine: Engine) -> Any:
    from hr_assistant.core.settings import get_settings

    name = (getattr(get_settings(), "identity_provider", "local") or "local").strip().lower()
    if name not in KNOWN_IDENTITY_PROVIDERS:
        raise ValueError(
            f"IDENTITY_PROVIDER={name!r} is unknown - expected one of {KNOWN_IDENTITY_PROVIDERS}"
        )
    if name == "local":
        return LocalIdentityProvider(engine)
    if name == "erp":
        from hr_assistant.platform.identity.remote import ErpIdentityProvider

        return ErpIdentityProvider(engine)
    from hr_assistant.platform.identity.remote import SamanIdentityProvider

    return SamanIdentityProvider(engine)
