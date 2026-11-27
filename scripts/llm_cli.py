"""LLM dev CLI (SRS v0.2.2 FR-LLM-03, §9 M6.1): `make llm-models` / `make llm-smoke`.

Dev tool only — product code never imports this. Prints no secrets: ids and
latency only. Reads .env at the repo root like the backend does.
"""

from __future__ import annotations

import sys


def _models() -> int:
    from hr_assistant.platform.llm.adapter import list_models
    from hr_assistant.platform.llm.errors import AppError

    try:
        ids = list_models()
    except AppError as exc:
        print(f"FAIL: {exc.title} ({exc.code})", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - dev tool: report, never traceback-dump keys
        print(f"FAIL: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
        return 1
    if not ids:
        print("FAIL: provider returned no models", file=sys.stderr)
        return 1
    for model_id in ids:
        print(model_id)
    print(f"-- {len(ids)} model(s)", file=sys.stderr)
    return 0


def _smoke() -> int:
    from hr_assistant.platform.llm.adapter import get_llm_adapter, probe_llm

    try:
        result = probe_llm(get_llm_adapter())
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
        return 1
    if not result["ok"]:
        print(
            f"FAIL: model={result['model']} latency_ms={result['latency_ms']} "
            f"error={result['error']}",
            file=sys.stderr,
        )
        return 1
    print(
        f"PASS: model={result['model']} latency_ms={result['latency_ms']} "
        f"checked_at={result['checked_at']}"
    )
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("models", "smoke"):
        print("usage: python -m scripts.llm_cli models|smoke", file=sys.stderr)
        return 2
    return _models() if argv[1] == "models" else _smoke()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
