#!/usr/bin/env bash
# Release procedure (PLATFORM-STANDARDS §7.4).
#   make release VERSION=0.2.4-alpha
#
# 1. refuses on a dirty tree, off main, behind origin/main, an existing tag or
#    missing release notes (docs/release-notes/v<VERSION>.md)
# 2. writes VERSION and syncs pyproject.toml, uv.lock, package.json, openapi.json,
#    the generated frontend API types
# 3. renames the CHANGELOG "Unreleased" section to the version + today's date
# 4. runs the full backend suite first (needs the dev Postgres up)
# 5. commits, tags and pushes main with the tag
# Then prints the `gh release create` line to run by hand.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="${1:?usage: make release VERSION=<version>   (e.g. 0.2.4-alpha)}"
TAG="v${VERSION}"

fail() {
  echo "ERROR: $1" >&2
  exit 1
}

[ -z "$(git status --porcelain)" ] || fail "uncommitted changes - commit or stash first."
[ "$(git branch --show-current)" = "main" ] || fail "releases are cut from main."
git fetch --quiet origin
[ -z "$(git rev-list "HEAD..origin/main")" ] || fail "main is behind origin/main - pull first."
! git rev-parse -q --verify "refs/tags/${TAG}" >/dev/null || fail "tag ${TAG} already exists."
[ -f "docs/release-notes/${TAG}.md" ] || fail "docs/release-notes/${TAG}.md is missing - write the release notes first."

printf "%s\n" "${VERSION}" > VERSION
uv run --project backend python scripts/sync_version.py
# uv.lock carries the project's own version: bump it here, not as a stray
# working-tree change on the first uv run after the release
uv lock --project backend
uv run --project backend python scripts/release_changelog.py "${VERSION}"
# openapi.json carries info.version (CI fails on drift) and the frontend types
# are generated from it
uv run --project backend python scripts/gen_openapi.py
(cd frontend && npm run gen:api)
bash scripts/test.sh

git add VERSION backend/pyproject.toml backend/uv.lock frontend/package.json CHANGELOG.md openapi.json frontend/src/shared/api/schema.d.ts
git commit -m "chore(release): ${TAG}"
git tag -a "${TAG}" -m "${TAG}"
git push origin main --follow-tags
echo
echo "next: gh release create ${TAG} --title ${TAG} --notes-file docs/release-notes/${TAG}.md"
