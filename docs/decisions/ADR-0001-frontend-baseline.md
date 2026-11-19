# ADR-0001 — Frontend baseline: Vazirmatn font, Tailwind v4, Vite 7

- **Status:** Accepted (M0)
- **Date:** 2026-11-19
- **Deciders:** ZCode (scaffold), product owner approved plan

## Context

BUILD-SPEC §9 requires React + TypeScript + RTL Persian UI. It does not pin: the Persian font, the Tailwind major version, or the Vite version. AGENTS.md forbids hard-coding library versions from memory; versions are checked against current official docs and pinned in lockfiles.

The dev machine (Windows) initially lacked Docker and make; Docker Desktop + GNU make were installed via Chocolatey during M0 (Phase A of the approved plan). The Makefile still delegates logic to `scripts/*.sh` so targets work anywhere `make` exists.

## Decision

1. **Font: Vazirmatn** bundled via the npm package `vazirmatn` (self-hosted, no CDN dependency at runtime).
   - License: SIL Open Font License 1.1 — verified from the font's official repository at build time. OFL explicitly permits bundling and redistribution with the font's own license file retained.
   - Rationale: most widely used open-source Persian UI font; good RTL rendering and ZWNJ handling.
2. **Tailwind v4** (CSS-first configuration, `@tailwindcss/vite` plugin) with logical properties (`ps-`/`pe-`/`ms-`/`me-`, `start/end`) only — never physical `left/right` — per AGENTS.md RTL rules.
3. **Vite (current major)** with `react-ts` template, TypeScript strict mode.
4. Versions are resolved by `npm install` and pinned in `frontend/package-lock.json`; no versions are asserted from memory in docs or code.

## Consequences

- The font license file ships with the bundle (license check satisfied for offline demos).
- Tailwind v4 needs no `tailwind.config.js` for basic use; theme tokens live in CSS.
- If the pilot host later mandates a different font (e.g., corporate brand), swap the npm package — isolated to `src/index.css` and `index.html`.
