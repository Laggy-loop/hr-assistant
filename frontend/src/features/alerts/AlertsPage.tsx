/**
 * Alerts view (BUILD-SPEC §9 view 5): RBAC-filtered list (manager own team,
 * hr/ceo all; employees never get here — the server returns 403), evidence +
 * explanation + suggested response, feedback buttons (FR-11), HR approve for
 * tier C (pending_hr → visible, AT-F2-06).
 *
 * Who an alert is about comes from the server (`display_name`) and only for
 * the roles allowed alert details; otherwise a neutral label is shown (CEO —
 * open decision Q7). Evidence is always stated against the person's OWN
 * baseline and never as a verdict.
 */

import { useCallback, useEffect, useState } from "react";
import {
  approveAlert,
  getRole,
  giveFeedback,
  listAlerts,
  type AlertRow,
  type EvidenceItem,
} from "../../shared/api/client";
import { fa } from "../../shared/i18n/fa";
import { formatJalaliDate, formatJalaliDates } from "../../shared/rtl/jalali";

const TIER_STYLES: Record<string, string> = {
  A: "bg-slate-100 text-slate-700",
  B: "bg-amber-100 text-amber-800",
  C: "bg-violet-100 text-violet-800",
};

const signalLabel = (signal: string) => fa.alerts.signals[signal] ?? signal;
const confidenceLabel = (confidence: string) => fa.alerts.confidenceLabels[confidence] ?? confidence;

function EvidenceRow({ evidence }: { evidence: EvidenceItem }) {
  const [from, to] = evidence.window;
  return (
    <li data-testid="alert-evidence-item">
      {fa.alerts.evidenceRow({
        signal: signalLabel(evidence.signal),
        from: formatJalaliDate(from),
        to: formatJalaliDate(to),
        confidence: confidenceLabel(evidence.baseline_confidence),
      })}
    </li>
  );
}

export default function AlertsPage() {
  const [alerts, setAlerts] = useState<AlertRow[] | null>(null);
  const [error, setError] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const role = getRole();

  const refresh = useCallback(() => {
    listAlerts()
      .then((resp) => setAlerts(resp.alerts))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await fn();
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (error && !alerts) {
    return (
      <p className="mx-auto mt-10 max-w-2xl px-6 text-sm text-red-700" data-testid="alerts-error">
        {error}
      </p>
    );
  }

  return (
    <section className="mx-auto w-full max-w-3xl px-6 py-10">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold" data-testid="alerts-heading">
          {fa.alerts.heading}
        </h1>
        <button
          onClick={() => refresh()}
          aria-label={fa.alerts.refresh}
          className="rounded-md border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50"
          data-testid="alerts-refresh"
        >
          ↻
        </button>
      </div>
      {error && <p className="mt-3 text-sm text-red-700">{error}</p>}
      {alerts === null && !error && (
        <p className="mt-6 text-sm text-slate-500" data-testid="alerts-loading">
          {fa.alerts.loading}
        </p>
      )}
      {alerts !== null && alerts.length === 0 && (
        <p
          className="mt-6 rounded-lg border border-slate-200 bg-white px-4 py-6 text-sm text-slate-500"
          data-testid="alerts-empty"
        >
          {fa.alerts.empty}
        </p>
      )}
      <ul className="mt-6 space-y-4" data-testid="alerts-list">
        {(alerts ?? []).map((a) => (
          <li
            key={a.alert_id}
            className="rounded-xl border border-slate-200 bg-white p-5"
            data-testid="alert-card"
            data-alert-id={a.alert_id}
          >
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-bold ${TIER_STYLES[a.tier]}`}
                data-testid="alert-tier"
              >
                {fa.alerts.tier} {a.tier}
              </span>
              {a.status === "pending_hr" && (
                <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600">
                  {fa.alerts.pendingHr}
                </span>
              )}
              <span className="text-sm font-semibold text-slate-800" data-testid="alert-person">
                {a.display_name ?? fa.alerts.unnamedPerson}
              </span>
              <span className="text-xs text-slate-400">{a.alert_id}</span>
            </div>
            <p className="mt-3 text-sm leading-6 text-slate-800" data-testid="alert-explanation">
              {formatJalaliDates(a.explanation_fa)}
            </p>
            {a.suggested_response_fa && (
              <p className="mt-2 rounded-md bg-sky-50 px-3 py-2 text-xs text-sky-900">
                {fa.alerts.suggested}: {formatJalaliDates(a.suggested_response_fa)}
              </p>
            )}
            <div className="mt-3 flex flex-wrap gap-1" data-testid="alert-signals">
              {a.signals.map((s) => (
                <span key={s} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                  {signalLabel(s)}
                </span>
              ))}
            </div>

            {openId === a.alert_id ? (
              <div className="mt-4 rounded-lg bg-slate-50 p-4 text-xs text-slate-700" data-testid="alert-evidence">
                <p className="font-semibold">{fa.alerts.evidenceTitle}</p>
                <ul className="mt-2 space-y-1">
                  {a.evidence.map((e) => (
                    <EvidenceRow key={`${e.signal}-${e.window[0]}`} evidence={e} />
                  ))}
                </ul>
                <div className="mt-3 flex flex-wrap gap-2">
                  {(role === "manager" || role === "hr") && (
                    <>
                      <button
                        disabled={busy}
                        onClick={() => act(() => giveFeedback(a.alert_id, "useful"))}
                        className="rounded-md bg-emerald-600 px-3 py-1 text-white disabled:opacity-50"
                      >
                        {fa.alerts.useful}
                      </button>
                      <button
                        disabled={busy}
                        onClick={() => act(() => giveFeedback(a.alert_id, "not_relevant"))}
                        className="rounded-md bg-slate-400 px-3 py-1 text-white disabled:opacity-50"
                      >
                        {fa.alerts.notRelevant}
                      </button>
                    </>
                  )}
                  {role === "hr" && a.tier === "C" && a.status === "pending_hr" && (
                    <button
                      disabled={busy}
                      onClick={() => act(() => approveAlert(a.alert_id))}
                      className="rounded-md bg-violet-600 px-3 py-1 text-white disabled:opacity-50"
                    >
                      {fa.alerts.approve}
                    </button>
                  )}
                </div>
                <button
                  onClick={() => setOpenId(null)}
                  aria-expanded={true}
                  className="mt-3 text-sky-700 underline"
                >
                  {fa.alerts.collapse}
                </button>
              </div>
            ) : (
              <button
                onClick={() => setOpenId(a.alert_id)}
                aria-expanded={false}
                className="mt-3 text-sm text-sky-700 underline"
                data-testid="alert-expand"
              >
                {fa.alerts.expand}
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
