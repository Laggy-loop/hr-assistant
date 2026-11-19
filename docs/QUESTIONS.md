# QUESTIONS — open decisions (agents: add entries, never resolve)

Format: `- [ ] Qn — question — impact — who decides — status`

- [ ] Q2 — Unified F2 signal list. PRD F2 lists 4 signals; the real scenario lists 4 different ones. — defines F2 core — product owner
- [ ] Q3 — Should repeated questions in F1 chats feed F2 (flag `repeat_question`, default OFF)? — trust risk for F1 — product owner
- [ ] Q4 — Baseline for people with no personality test/history (cold start). — baseline quality — product owner
- [ ] Q5 — Source of personal data (leave, benefits) and what to do for informal staff. — FR-05 real integration — product owner / host org
- [ ] Q6 — Which test is "IQ Bar"? Does the assistant only analyze HR-administered test results? Licensing. — F7 (out of prototype scope) — product owner
- [ ] Q7 — CEO access to test analysis and alert details granularity; audit-log access. — RBAC — product owner
- [ ] Q13 — Hybrid transparency details: notice wording, employee objection/opt-out, "my data categories" page. — trust/legal — product owner
- [ ] Q14b — Pilot host must approve sending data to an external LLM API (external API itself is allowed). — deployment — host org
- [ ] Q17 — Anonymized sample of the real minutes .docx (format confirmed as .docx). — parser accuracy — product owner
- [ ] T1 — Persian quality of LLM and BGE-M3 on our golden set. — model choice — build team
- [ ] T5 — Persian PDF text extraction quality (prefer docx/md input). — ingest — build team
- [ ] T6 — LangGraph vs plain code for answer_graph. — complexity — product owner
