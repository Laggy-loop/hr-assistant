#!/usr/bin/env bash
# Release procedure (PLATFORM-STANDARDS §7.4). Usage: bash scripts/release.sh 0.1.0
set -euo pipefail
VERSION="${1:?usage: release.sh <version>}"
echo "NOTE: per §7.4 the first release v0.1.0 only happens after GATE 3."
printf "%s\n" "$VERSION" > VERSION
uv run --project backend python scripts/sync_version.py
uv run --project backend pytest backend/tests
git add -A
git commit -m "chore(release): v${VERSION}"
git tag -a "v${VERSION}" -m "v${VERSION}: prototype"
git push origin main --follow-tags
echo "then: gh release create v${VERSION} --notes-file docs/release-notes/v${VERSION}.md"
