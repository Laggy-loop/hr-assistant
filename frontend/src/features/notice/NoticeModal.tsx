/**
 * Notice modal (FR-15): shown at first login until acknowledged; the ack is
 * stored server-side (AT-NOTICE-01) and audited.
 */

import { useState } from "react";
import { ackNotice, type Notice } from "../../shared/api/client";
import { fa } from "../../shared/i18n/fa";

export default function NoticeModal({
  notice,
  onAcked,
}: {
  notice: Notice;
  onAcked: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function ack() {
    setBusy(true);
    try {
      await ackNotice();
      onAcked();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="notice-title"
      data-testid="notice-modal"
    >
      <div className="w-full max-w-lg rounded-xl bg-white p-6 shadow-xl">
        <h2 className="text-lg font-bold" id="notice-title" data-testid="notice-title">
          {notice.title_fa}
        </h2>
        <p className="mt-3 text-sm leading-6 text-slate-700">{notice.body_fa}</p>
        <ul className="mt-4 list-disc space-y-1 ps-6 text-sm text-slate-600" data-testid="notice-categories">
          {notice.data_categories_fa.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
        <p className="mt-4 rounded-md bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
          {notice.no_automated_decisions_fa}
        </p>
        {error && <p className="mt-3 text-sm text-red-700">{error}</p>}
        <button
          onClick={ack}
          disabled={busy}
          data-testid="notice-ack"
          className="mt-5 w-full rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
        >
          {fa.notice.ackButton}
        </button>
      </div>
    </div>
  );
}
