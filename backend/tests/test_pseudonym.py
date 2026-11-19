"""Tests for pseudonymization (BUILD-SPEC FR-16, M1)."""

from backend.agents.pseudonym import DEV_ONLY_DEFAULT_SECRET, pseudonymize


def test_deterministic_same_secret() -> None:
    assert pseudonymize("intro") == pseudonymize("intro")


def test_distinct_internal_ids_get_distinct_pids() -> None:
    pids = {pseudonymize(k) for k in ("intro", "talk", "new", "mgr", "ctrl")}
    assert len(pids) == 5


def test_pid_format() -> None:
    pid = pseudonymize("intro")
    assert pid.startswith("p-")
    assert len(pid) == len("p-") + 16


def test_secret_changes_output(monkeypatch) -> None:
    monkeypatch.delenv("PID_SECRET", raising=False)
    default_pid = pseudonymize("intro")
    monkeypatch.setenv("PID_SECRET", "another-secret")
    assert pseudonymize("intro") != default_pid


def test_default_secret_is_not_empty() -> None:
    # Deterministic local generation relies on the default; real deployments
    # must override PID_SECRET (documented in .env.example).
    assert DEV_ONLY_DEFAULT_SECRET
