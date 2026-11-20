# ADR-0004 — ID scheme: content-addressed document ids vs UUID entities

- **Status:** Accepted (platform-standards adoption, 2026-11-20)

## Context
PLATFORM-STANDARDS §3: "IDs: UUID strings for entities; person references are only
pid. Never expose internal numeric ids." BUILD-SPEC §11/AT-F1-04 require stable,
comparable policy-clause references ("expected_doc: doc-leave", chunk ids embedded
in LLM citations), and F1 citations must survive re-ingestion deterministically.

## Decision
- **Entities** (question q-…, answer, escalation, alert, feedback, checkin, notice
  ack, audit rows) use prefixed UUID string ids — no numeric ids are exposed.
- **Documents/chunks** keep content-addressed ids: `doc-leave` + `version` rows and
  chunk ids `doc-leave:v2:ماده-3`. These identify *policy content* (not software
  entities): the golden set, citations, and AT-F1-04 compare them across versions.
- Person references are only `pid` everywhere (core.ids HMAC), as before.

## Consequence
Cross-milestone tests and the golden set stay meaningful; the "entity ⇒ UUID" rule
is enforced going forward (any new entity id is a UUID string). If a future
requirement needs opaque document ids externally, add a separate public handle —
do not change the content ids, they are audit/eval anchors.
