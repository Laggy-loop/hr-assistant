/**
 * Test Console (§6.2) — dev/test/demo only. English labels OK; product code
 * must never import this module. Backed by guarded /dev/* routes.
 */

import { useCallback, useEffect, useState } from "react";
import {
  confirmDocument,
  consoleApi,
  createUser,
  getMeta,
  getRole,
  listKbDocuments,
  listUnanswered,
  listUsers,
  previewDocument,
  resetPassword,
  updateUser,
  type AuditRow,
  type F2Inspection,
  type KbDocument,
  type KbPreview,
  type LlmPayload,
  type Meta,
  type RetrievalTrace,
  type Role,
  type UnansweredQuestion,
} from "../shared/api/client";
import { formatJalaliDate } from "../shared/rtl/jalali";

const TABS = [
  "kb",
  "users",
  "data",
  "time",
  "f1",
  "f2",
  "unanswered",
  "llm",
  "eval",
  "audit",
  "flags",
] as const;

type Tab = (typeof TABS)[number];

const TAB_LABELS: Record<Tab, string> = {
  data: "۳ · Scenarios & data",
  time: "۴ · Time travel",
  f1: "۵ · F1 inspector",
  f2: "۶ · F2 inspector",
  unanswered: "۷ · پرسش‌های بی‌پاسخ (HR)",
  llm: "۸ · LLM payloads",
  eval: "۹ · Eval runner",
  kb: "۱ · پایگاه دانش (KB upload)",
  users: "۲ · User admin (FR-AUTH-07)",
  audit: "۱۰ · Audit viewer",
  flags: "۱۱ · Feature flags",
};

const PERSONAS = [
  ["P-INTRO", "introvert, low steady participation — no alert expected"],
  ["P-TALK", "talkative with gradual drop — alert tier B expected"],
  ["P-NEW", "new non-critical hire, slipping tasks — tier A expected"],
  ["P-MGR", "manager, multi-signal drift — tier C (pending HR)"],
  ["P-CTRL", "stable control — no alert expected"],
];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-slate-300 bg-white p-4">
      <h3 className="text-sm font-bold text-slate-700">{title}</h3>
      <div className="mt-3">{children}</div>
    </div>
  );
}

function Btn({
  label,
  onClick,
  disabled,
  testId,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  testId?: string;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      data-testid={testId}
      className="rounded bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
    >
      {label}
    </button>
  );
}

export default function ConsolePage() {
  const [tab, setTab] = useState<Tab>("kb");
  const [meta, setMeta] = useState<Meta | null>(null);
  const [log, setLog] = useState<string[]>([]);

  const say = useCallback(
    (line: string) => setLog((l) => [`${new Date().toLocaleTimeString()} — ${line}`, ...l].slice(0, 8)),
    [],
  );
  useEffect(() => {
    getMeta().then(setMeta).catch(() => setMeta(null));
  }, []);

  async function run(label: string, fn: () => Promise<string>) {
    try {
      say(`${label}: ${await fn()}`);
    } catch (err) {
      say(`${label} FAILED: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  return (
    <section dir="ltr" className="mx-auto w-full max-w-4xl px-6 py-8 text-slate-900">
      <h1 className="text-xl font-bold">Test Console</h1>
      <p className="mt-1 text-xs text-slate-500">
        env: {meta?.env ?? "?"} · version: {meta?.version ?? "?"} · enabled:{" "}
        {meta?.enabled_features.join(", ") ?? "?"}
      </p>

      <div className="mt-4 flex flex-wrap gap-1">
        {TABS.map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            data-testid={`console-tab-${t}`}
            className={`rounded px-2.5 py-1 text-xs font-semibold ${
              tab === t ? "bg-slate-800 text-white" : "bg-slate-100 text-slate-600"
            }`}
          >
            {TAB_LABELS[t]}
          </button>
        ))}
      </div>

      <div className="mt-4 space-y-4">
        {tab === "data" && (
          <Section title="Scenarios & data — one-click seed/reset (personas: P-INTRO, P-TALK, P-NEW, P-MGR, P-CTRL, informal)">
            <div className="flex flex-wrap gap-2">
              <Btn
                label="POST /dev/seed"
                onClick={() => run("seed", async () => `seeded people: ${(await consoleApi.seed()).seeded_people}`)}
              />
              <Btn
                label="POST /dev/reset"
                onClick={() => run("reset", async () => `reset ok, people: ${(await consoleApi.reset()).seeded_people}`)}
              />
            </div>
            <ul className="mt-3 space-y-1 text-xs text-slate-600">
              {PERSONAS.map(([id, note]) => (
                <li key={id}>
                  <b>{id}</b> — {note}
                </li>
              ))}
            </ul>
          </Section>
        )}

        {tab === "time" && (
          <Section title="Time travel — advance the fake clock, then recompute in the F2 inspector tab (log in as منابع انسانی)">
            <div className="flex flex-wrap gap-2">
              <Btn label="+1 week" onClick={() => run("clock+1w", async () => (await consoleApi.clockAdvance(0, 1)).now)} />
              <Btn label="+4 weeks" onClick={() => run("clock+4w", async () => (await consoleApi.clockAdvance(0, 4)).now)} />
              <Btn label="+1 day" onClick={() => run("clock+1d", async () => (await consoleApi.clockAdvance(1, 0)).now)} />
            </div>
          </Section>
        )}

        {tab === "f1" && <F1Inspector />}

        {tab === "f2" && <F2Inspector say={say} />}

        {tab === "unanswered" && <UnansweredQuestions say={say} />}

        {tab === "llm" && <LlmPayloads />}

        {tab === "eval" && <EvalRunner />}

        {tab === "kb" && <KnowledgeBase say={say} />}

        {tab === "users" && <UsersAdmin say={say} />}

        {tab === "audit" && <AuditViewer />}

        {tab === "flags" && (
          <Section title="Feature flags + /api/v1/meta (read-only)">
            <pre className="overflow-x-auto rounded bg-slate-900 p-3 text-xs text-emerald-300">
              {JSON.stringify(meta, null, 2)}
            </pre>
          </Section>
        )}

        {log.length > 0 && (
          <Section title="Console log">
            <ul className="space-y-1 text-xs text-slate-600">
              {log.map((line, i) => (
                <li key={i}>{line}</li>
              ))}
            </ul>
          </Section>
        )}
      </div>
    </section>
  );
}

function F1Inspector() {
  const [question, setQuestion] = useState("سهمیه مرخصی استحقاقی سالانه چند روز است؟");
  const [result, setRetrievalTrace] = useState<RetrievalTrace | null>(null);
  const [busy, setBusy] = useState(false);

  async function trace() {
    setBusy(true);
    try {
      setRetrievalTrace(await consoleApi.retrievalTrace(question));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section title="F1 inspector — retrieved chunks (scores), verdict, answer for a question">
      <div className="flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          className="flex-1 rounded border border-slate-300 px-2 py-1 text-xs"
        />
        <Btn label="trace" onClick={trace} />
      </div>
      {busy && <p className="mt-2 text-xs">running…</p>}
      {result && (
        <div className="mt-3 space-y-2">
          <p className="text-xs">
            verdict: <b>{result.verdict}</b>
          </p>
          <p className="rounded bg-slate-50 p-2 text-xs">{result.answer || "—"}</p>
          <ul className="space-y-1 text-xs">
            {result.chunks.map((c, i) => (
              <li key={i} className="rounded bg-slate-50 p-2">
                {String(c.chunk_id)} · score {String(c.score)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  );
}

function F2Inspector({ say }: { say: (line: string) => void }) {
  const role = getRole();
  const [pid, setPid] = useState("");
  const [data, setData] = useState<F2Inspection | null>(null);
  const [busy, setBusy] = useState(false);
  const [recomputing, setRecomputing] = useState(false);

  async function inspect() {
    setBusy(true);
    try {
      setData(await consoleApi.f2Inspector(pid.trim()));
    } finally {
      setBusy(false);
    }
  }

  async function recompute() {
    setRecomputing(true);
    try {
      const result = await consoleApi.recompute();
      say(`recompute: created ${result.created_alerts} alert(s)`);
    } catch (err) {
      say(`recompute FAILED: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setRecomputing(false);
    }
  }

  return (
    <Section title="F2 inspector — run the signal pipeline (recompute), then inspect series, baseline, deviations and why-no-alert reasons">
      <div className="flex flex-wrap items-center gap-2">
        <Btn
          label="POST /api/v1/alerts/recompute"
          testId="console-recompute"
          disabled={role !== "hr" || recomputing}
          onClick={recompute}
        />
        {role !== "hr" && (
          <span className="text-xs text-slate-500">recompute is HR-only — log in as منابع انسانی</span>
        )}
      </div>
      <div className="mt-3 flex gap-2">
        <input
          value={pid}
          onChange={(e) => setPid(e.target.value)}
          placeholder="p-…"
          className="flex-1 rounded border border-slate-300 px-2 py-1 text-xs"
        />
        <Btn label="inspect" onClick={inspect} />
      </div>
      {busy && <p className="mt-2 text-xs">running…</p>}
      {data && (
        <div className="mt-3 space-y-2 text-xs">
          <p>
            deviating signals: <b>{data.deviating_signals.join(", ") || "none"}</b>
          </p>
          {data.why_no_alert.length > 0 && (
            <p className="rounded bg-amber-50 p-2">why no alert: {data.why_no_alert.join(" · ")}</p>
          )}
          <pre className="overflow-x-auto rounded bg-slate-900 p-2 text-emerald-300">
            {JSON.stringify({ baselines: data.baselines, deviations: data.deviations }, null, 1)}
          </pre>
        </div>
      )}
    </Section>
  );
}

function LlmPayloads() {
  const [payloads, setPayloads] = useState<LlmPayload[] | null>(null);
  return (
    <Section title="LLM payload recorder — outbound payloads (proves only pids are sent, AT-LLM-01)">
      <Btn label="GET /dev/llm-payloads" onClick={() => consoleApi.llmPayloads().then((r) => setPayloads(r.payloads))} />
      {payloads && (
        <pre className="mt-3 max-h-64 overflow-auto rounded bg-slate-900 p-2 text-xs text-emerald-300">
          {JSON.stringify(payloads, null, 1).slice(0, 4000)}
        </pre>
      )}
    </Section>
  );
}

function EvalRunner() {
  const [result, setResult] = useState<{ hit_rate: number; target: number; active_versions: string[] } | null>(null);
  return (
    <Section title="Eval runner — golden-set retrieval metrics (corpus must be ingested via make eval first)">
      <Btn label="POST /dev/eval/run" onClick={() => consoleApi.evalRun().then(setResult)} />
      {result && (
        <p className="mt-3 text-xs">
          hit_rate = <b>{result.hit_rate}</b> (target {result.target}) · active:{" "}
          {result.active_versions.join(", ")}
        </p>
      )}
    </Section>
  );
}

function KnowledgeBase({ say }: { say: (line: string) => void }) {
  const role = getRole();
  const allowed = role === "hr" || role === "ceo";
  const [category, setCategory] = useState("company_policy");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<KbPreview | null>(null);
  const [docs, setDocs] = useState<KbDocument[] | null>(null);
  const [busy, setBusy] = useState(false);

  const refreshDocs = () =>
    listKbDocuments().then((r) => setDocs(r.documents)).catch((err) => say(`list failed: ${String(err)}`));
  useEffect(() => {
    if (allowed) refreshDocs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [allowed]);

  if (!allowed) {
    return (
      <Section title="Knowledge base — HR/CEO only">
        <p className="text-xs text-slate-500">
          KB upload is restricted to the HR and CEO roles (log in as منابع انسانی / مدیرعامل).
        </p>
      </Section>
    );
  }

  return (
    <Section title="پایگاه دانش — آپلود سند (PDF/DOCX) با بازبینی متن پیش از ثبت">
      <div className="flex flex-wrap items-end gap-2">
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          data-testid="kb-category"
          className="rounded border border-slate-300 px-2 py-1 text-xs"
        >
          <option value="company_policy">آیین‌نامه‌های شرکت</option>
          <option value="labor_ministry">قوانین وزارت کار</option>
        </select>
        <input
          type="file"
          accept=".pdf,.docx"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          data-testid="kb-file-input"
          className="text-xs"
        />
        <Btn
          label="استخراج متن (پیش‌نمایش)"
          testId="kb-preview-btn"
          disabled={!file || busy}
          onClick={async () => {
            if (!file) return;
            setBusy(true);
            try {
              const p = await previewDocument(file, category);
              setPreview(p);
              say(`preview ok: ${p.doc_id}@${p.version}, ${p.clause_count} clauses`);
            } catch (err) {
              say(`preview failed: ${String(err)}`);
              setPreview(null);
            } finally {
              setBusy(false);
            }
          }}
        />
        <Btn label="refresh docs" onClick={refreshDocs} />
      </div>

      {preview && (
        <div className="mt-3 rounded border border-amber-200 bg-amber-50 p-3">
          <p className="text-xs font-semibold text-amber-900">
            متن استخراج‌شده — بازبینی کنید، سپس ثبت کنید ({preview.doc_id}@{preview.version} ·{" "}
            {preview.clause_count} بند/صفحه)
          </p>
          <pre
            className="mt-2 max-h-60 overflow-auto whitespace-pre-wrap rounded bg-white p-2 text-[11px] leading-5"
            data-testid="kb-preview-text"
          >
            {preview.text_preview}
          </pre>
          <div className="mt-2 flex gap-2">
            <Btn
              label="تأیید و ثبت در پایگاه دانش"
              testId="kb-confirm-btn"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  const r = await confirmDocument(preview.draft_id);
                  say(`ingested ${r.doc_id}@${r.version} (${r.clauses} clauses)`);
                  setPreview(null);
                  setFile(null);
                  refreshDocs();
                } catch (err) {
                  say(`confirm failed: ${String(err)}`);
                } finally {
                  setBusy(false);
                }
              }}
            />
            <Btn label="انصراف" onClick={() => setPreview(null)} />
          </div>
        </div>
      )}

      {docs && (
        <table className="mt-3 w-full text-xs" data-testid="kb-docs-table">
          <thead>
            <tr className="text-left text-slate-500">
              <th>doc</th>
              <th>version</th>
              <th>status</th>
              <th>category</th>
              <th>effective</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={`${d.doc_id}@${d.version}`} className="border-t border-slate-100" data-testid="kb-doc-row">
                <td>{d.doc_id}</td>
                <td>{d.version}</td>
                <td>{d.status}</td>
                <td>{d.category}</td>
                <td>{d.effective_date}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Section>
  );
}

function UnansweredQuestions({ say }: { say: (line: string) => void }) {
  const allowed = getRole() === "hr";
  const [rows, setRows] = useState<UnansweredQuestion[] | null>(null);

  const refresh = () =>
    listUnanswered()
      .then((r) => setRows(r.questions))
      .catch((err) => say(`unanswered failed: ${String(err)}`));
  useEffect(() => {
    if (allowed) refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [allowed]);

  if (!allowed) {
    return (
      <Section title="Unanswered questions — HR only (BUILD-SPEC §9 view 6)">
        <p className="text-xs text-slate-500">
          Log in as منابع انسانی to see the questions the assistant escalated.
        </p>
      </Section>
    );
  }

  return (
    <Section title="Unanswered questions (HR) — the assistant said نمی‌دانم and escalated each one">
      <Btn label="refresh" onClick={refresh} />
      {rows && rows.length === 0 && (
        <p className="mt-3 text-xs text-slate-500" data-testid="unanswered-empty">
          No unanswered questions yet.
        </p>
      )}
      {rows && rows.length > 0 && (
        <table className="mt-3 w-full text-xs" data-testid="unanswered-table">
          <thead>
            <tr className="text-left text-slate-500">
              <th>asked</th>
              <th>question</th>
              <th>escalation</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((q) => (
              <tr key={q.q_id} className="border-t border-slate-100" data-testid="unanswered-row">
                <td>{formatJalaliDate(q.asked_at)}</td>
                <td dir="rtl">{q.question}</td>
                <td dir="rtl">
                  {q.escalation_status ?? "-"}
                  {q.summary_fa ? ` — ${q.summary_fa}` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Section>
  );
}

function UsersAdmin({ say }: { say: (line: string) => void }) {
  const [users, setUsers] = useState<Awaited<ReturnType<typeof listUsers>>["users"] | null>(null);
  const [form, setForm] = useState({ username: "", password: "", pid: "", role: "employee" });

  const refresh = () => listUsers().then((r) => setUsers(r.users)).catch((err) => say(`list failed: ${String(err)}`));
  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <Section title="User admin — HR-only (FR-AUTH-07): create / role / deactivate / reset password, all audited">
      <div className="flex flex-wrap items-end gap-2">
        {(["username", "password", "pid"] as const).map((k) => (
          <input
            key={k}
            value={form[k]}
            onChange={(e) => setForm({ ...form, [k]: e.target.value })}
            placeholder={k}
            className="rounded border border-slate-300 px-2 py-1 text-xs"
          />
        ))}
        <select
          value={form.role}
          onChange={(e) => setForm({ ...form, role: e.target.value })}
          className="rounded border border-slate-300 px-2 py-1 text-xs"
        >
          {["employee", "manager", "hr", "ceo"].map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
        <Btn
          label="create"
          onClick={() =>
            createUser({
              username: form.username,
              password: form.password,
              pid: form.pid,
              role: form.role as Role,
            })
              .then((u) => {
                say(`created ${u.username} (${u.role})`);
                refresh();
              })
              .catch((err) => say(`create failed: ${String(err)}`))
          }
        />
        <Btn label="refresh" onClick={refresh} />
      </div>
      {users && (
        <table className="mt-3 w-full text-xs">
          <thead>
            <tr className="text-left text-slate-500">
              <th>username</th>
              <th>role</th>
              <th>active</th>
              <th>last login</th>
              <th>actions</th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.user_id} className="border-t border-slate-100">
                <td>{u.username}</td>
                <td>{u.role}</td>
                <td>{u.is_active ? "yes" : "no"}</td>
                <td>{u.last_login_at?.slice(0, 19) ?? "-"}</td>
                <td className="flex flex-wrap gap-1">
                  <Btn
                    label={u.is_active ? "deactivate" : "activate"}
                    onClick={() =>
                      updateUser(u.user_id, { is_active: !u.is_active })
                        .then(() => {
                          say(`${u.username}: is_active=${!u.is_active}`);
                          refresh();
                        })
                        .catch((err) => say(`update failed: ${String(err)}`))
                    }
                  />
                  <Btn
                    label="reset pw"
                    onClick={() => {
                      const pw = window.prompt(`new password for ${u.username}`);
                      if (!pw) return;
                      resetPassword(u.user_id, pw)
                        .then(() => {
                          say(`${u.username}: password reset`);
                          refresh();
                        })
                        .catch((err) => say(`reset failed: ${String(err)}`));
                    }}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Section>
  );
}

function AuditViewer() {
  const [rows, setRows] = useState<AuditRow[] | null>(null);
  return (
    <Section title="Audit viewer — recent audit rows (FR-14)">
      <Btn label="refresh" onClick={() => consoleApi.audit().then((r) => setRows(r.rows))} />
      {rows && (
        <table className="mt-3 w-full text-xs">
          <thead>
            <tr className="text-left text-slate-500">
              <th>at</th>
              <th>actor</th>
              <th>action</th>
              <th>object</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-slate-100">
                <td>{r.at?.slice(0, 19)}</td>
                <td>{r.actor_pid?.slice(0, 10)}</td>
                <td>{r.action}</td>
                <td>
                  {r.object_type}/{r.object_id}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Section>
  );
}
