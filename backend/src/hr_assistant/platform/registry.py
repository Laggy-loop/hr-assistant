"""FeatureModule contract + in-process events (PLATFORM-STANDARDS §2).

Each feature exposes one FeatureModule; the app factory mounts only features
enabled in config/flags.yaml. Events are a minimal in-process pub/sub for
cross-feature decoupling (subscribers registered at startup; no broker).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter

from hr_assistant.core.settings import Settings


@dataclass(frozen=True)
class FeatureModule:
    """The single registration surface of a feature (§2.1)."""

    name: str
    version: str
    router: Callable[[], APIRouter]
    permissions: tuple[str, ...] = ()
    # dict of graph-name -> lazy factory (compiled only when actually used)
    graphs: Callable[[], dict[str, Callable[[], Any]]] | None = None
    healthcheck: Callable[[], bool] | None = None
    # config_model: Pydantic section of config/*.yaml (added per feature when needed)
    config_model: type | None = None


@dataclass
class Registry:
    modules: list[FeatureModule] = field(default_factory=list)

    def register(self, module: FeatureModule) -> None:
        if any(m.name == module.name for m in self.modules):
            raise ValueError(f"feature already registered: {module.name}")
        self.modules.append(module)

    def enabled(self, flags: dict[str, bool]) -> list[FeatureModule]:
        return [m for m in self.modules if flags.get(m.name, False)]

    def names(self) -> list[str]:
        return [m.name for m in self.modules]


def load_flags(settings: Settings) -> dict[str, bool]:
    """Feature flags from config/flags.yaml (default off; env override HR_FLAG_<NAME>=1/0)."""
    from hr_assistant.core.settings import load_tunable

    cfg = load_tunable("flags.yaml")
    flags = {
        name: bool(spec.get("enabled", False)) for name, spec in (cfg.get("features") or {}).items()
    }
    prefix = "HR_FLAG_"
    for key, value in (os_overrides() or {}).items():
        if key.startswith(prefix):
            flags[key[len(prefix) :].lower()] = value.strip().lower() in ("1", "true", "yes")
    return flags


def os_overrides() -> dict[str, str]:
    import os

    return {k: v for k, v in os.environ.items() if k.startswith("HR_FLAG_")}


class EventBus:
    """Tiny synchronous pub/sub. Handlers receive the payload dict."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[Callable[[dict[str, Any]], None]]] = defaultdict(list)

    def subscribe(self, event: str, handler: Callable[[dict[str, Any]], None]) -> None:
        self._subscribers[event].append(handler)

    def publish(self, event: str, payload: dict[str, Any]) -> None:
        for handler in self._subscribers[event]:
            handler(payload)


_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus
