/**
 * Alerts view (BUILD-SPEC §9 view 5): RBAC-filtered list (manager own team,
 * hr/ceo all; employees never get here — server returns 403), evidence +
 * explanation + suggested response, feedback buttons (FR-11), HR approve for
 * tier C (pending_hr → visible, AT-F2-06).
 */

import { useCallback, useEffect, useState } from "react";
import {
  approveAlert,
  getRole,
  giveFeedback,
  listAlerts,
  type AlertRow,
} from "../../shared/api/client";
import { fa } from "../../shared/i18n/fa";

const TIER_STYLES: Record<string, string> = {
  A: "bg-slate-100 text-slate-700",
  B: "bg-amber-100 text-amber-800",
  C: "bg-violet-100 text-violet-800",
};

const SIGNAL_LABELS: Record<string, string> = {
  task_slip: "عقب‌افتادن تسک‌ها",
  meeting_participation: "مشارکت در جلسات",
  checkin_observation: "مشاهدات مدیر",
  leave: "مرخصی",
};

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
    return <p className="mx-auto mt-10 max-w-2xl px-6 text-sm text-red-700">{error}</p>;
  }

  return (
    <section className="mx-auto w-full max-w-3xl px-6 py-10">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">{fa.alerts.heading}</h1>
        <button
          onClick={() => refresh()}
          className="rounded-md border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50"
        >
          ↻
        </button>
      </div>
      {error && <p className="mt-3 text-sm text-red-700">{error}</p>}
      {alerts !== null && alerts.length === 0 && (
        <p className="mt-6 rounded-lg border border-slate-200 bg-white px-4 py-6 text-sm text-slate-500">
          {fa.alerts.empty}
        </p>
      )}
      <ul className="mt-6 space-y-4">
        {(alerts ?? []).map((a) => (
          <li key={a.alert_id} className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-center gap-2">
              <span className={`rounded-full px-2 py-0.5 text-xs font-bold ${TIER_STYLES[a.tier]}`}>
                {fa.alerts.tier} {a.tier}
              </span>
              {a.status === "pending_hr" && (
                <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-600">
                  {fa.alerts.pendingHr}
                </span>
              )}
              <span className="text-xs text-slate-400">{a.alert_id}</span>
            </div>
            <p className="mt-3 text-sm leading-6 text-slate-800">{a.explanation_fa}</p>
            {a.suggested_response_fa && (
              <p className="mt-2 rounded-md bg-sky-50 px-3 py-2 text-xs text-sky-900">
                {fa.alerts.suggested}: {a.suggested_response_fa}
              </p>
            )}
            <div className="mt-3 flex flex-wrap gap-1">
              {a.signals.map((s) => (
                <span key={s} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                  {SIGNAL_LABELS[s] ?? s}
                </span>
              ))}
            </div>

            {openId === a.alert_id ? (
              <div className="mt-4 rounded-lg bg-slate-50 p-4 text-xs text-slate-700">
                <p className="font-semibold">{fa.alerts.evidenceTitle}</p>
                <ul className="mt-2 space-y-1">
                  {a.evidence.map((e) => (
                    <li key={`${e.signal}-${e.window[0]}`}>
                      {SIGNAL_LABELS[e.signal] ?? e.signal} — {e.window[0]} تا {e.window[1]} (
                      {fa.alerts.confidence}: {e.baseline_confidence})
                    </li>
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
                <button onClick={() => setOpenId(null)} className="mt-3 text-sky-700 underline">
                  {fa.alerts.collapse}
                </button>
              </div>
            ) : (
              <button
                onClick={() => setOpenId(a.alert_id)}
                className="mt-3 text-sm text-sky-700 underline"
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
