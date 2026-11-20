# ADR-0003 — Repo tooling: pre-commit/gitleaks + import-linter

- **Status:** Accepted (platform-standards adoption, 2026-11-20)
- Decides the §4/§5.4 "choose in ADR" points.

## Secret scanning: gitleaks
detect-secrets ( Yelp) is lighter but gitleaks has the strongest pattern set, runs as a
single pre-commit binary, and is the de-facto standard (checked v8.30.1, 2026-11-20).
Runs on every commit AND in CI.

## Import boundaries: import-linter
Simplest declarative contracts over the actual package layout; no build-system coupling.
Contracts (see `.importlinter`):
1. layers: features → platform → core (never reversed);
2. feature independence (qa ⊥ alerts ⊥ _template) with the registry import ignored;
3. features must not import the api composition layer.

## Type checking: mypy
`disallow_untyped_defs` + `check_untyped_defs` over `src/hr_assistant`; library stubs
via types-PyYAML; untyped third parties (hazm/docx/fastembed/pgvector) ignore-missing.
Full `strict = true` deferred until M4+ (tracked in the milestone, not silently dropped).

## Consequence
CI fails on lint/type/boundary violations; the same gates run locally via
`make lint` / `make typecheck`.
