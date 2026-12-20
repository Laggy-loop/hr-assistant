/**
 * LLM status dot (SRS v0.2.2 FR-LIVE-06): a small colored dot in the app
 * header fed by GET /api/v1/health/llm. Polls on mount only — the backend
 * re-probes in the background, so the page reload gives fresh status.
 * Persian labels come from i18n (AGENTS.md rule); no logic beyond mapping.
 */

import { useEffect, useState } from "react";
import { getLlmHealth, type LlmHealth } from "../api/client";
import { fa } from "../i18n/fa";

const DOT_CLASS: Record<"ok" | "degraded" | "down", string> = {
  ok: "bg-emerald-500",
  degraded: "bg-amber-500",
  down: "bg-red-500",
};

const LABEL: Record<"ok" | "degraded" | "down", string> = {
  ok: fa.shell.llmStatusOk,
  degraded: fa.shell.llmStatusDegraded,
  down: fa.shell.llmStatusDown,
};

export default function LlmStatusDot() {
  const [health, setHealth] = useState<LlmHealth | null>(null);

  useEffect(() => {
    getLlmHealth()
      .then(setHealth)
      .catch(() => setHealth({ llm: "down" }));
  }, []);

  const state = health?.llm ?? "degraded";
  const tooltip = `${fa.shell.llmStatusTitle}: ${LABEL[state]}`;

  return (
    <span
      className="inline-flex items-center gap-1.5"
      title={tooltip}
      aria-label={tooltip}
      role="status"
      data-testid="llm-status"
      data-state={state}
    >
      <span className={`inline-block h-2.5 w-2.5 rounded-full ${DOT_CLASS[state]}`} />
      <span className="text-xs text-slate-500">{LABEL[state]}</span>
    </span>
  );
}
