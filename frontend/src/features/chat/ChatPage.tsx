/**
 * Chat (F1) view: question form, answer with citation chips (title · clause ·
 * version), loading/empty/error states (PLATFORM-STANDARDS §6.1). Presentational
 * only — API access via the typed client.
 */

import { useState } from "react";
import { addToGoldenSet, askChat, getRole, type Answer } from "../../shared/api/client";
import { fa } from "../../shared/i18n/fa";
import { formatJalaliDate } from "../../shared/rtl/jalali";

type ChatState =
  | { kind: "empty" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "done"; answer: Answer };

function CitationChips({ answer }: { answer: Answer }) {
  if (answer.citations.length === 0) return null;
  return (
    <div className="mt-4" data-testid="chat-citations">
      <p className="text-sm font-semibold text-slate-600">{fa.chat.citationsTitle}</p>
      <ul className="mt-2 flex flex-wrap gap-2">
        {answer.citations.map((c) => (
          <li
            key={c.chunk_id}
            className="rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs text-sky-800"
            data-testid="chat-citation"
          >
            {fa.chat.citationChip({
              title: c.doc_title,
              clause: c.clause_no,
              version: c.version,
              date: formatJalaliDate(c.effective_date),
            })}
          </li>
        ))}
      </ul>
    </div>
  );
}

// FR-GRAPH-04: one conversation id per browser session — the backend keys the
// LangGraph checkpoint thread on qa:{pid}:{conversation_id}.
function sessionConversationId(): string {
  const KEY = "hr_conversation_id";
  let id = sessionStorage.getItem(KEY);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(KEY, id);
  }
  return id;
}

export default function ChatPage() {
  const [question, setQuestion] = useState("");
  const [state, setState] = useState<ChatState>({ kind: "empty" });
  const [goldenSaved, setGoldenSaved] = useState(false);
  const isHr = getRole() === "hr";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;
    setState({ kind: "loading" });
    try {
      const resp = await askChat({
        question: trimmed,
        conversation_id: sessionConversationId(),
      });
      setState({ kind: "done", answer: resp.answer });
    } catch (err) {
      setState({ kind: "error", message: err instanceof Error ? err.message : String(err) });
    }
  }

  return (
    <section className="mx-auto w-full max-w-2xl px-6 py-10">
      <h1 className="text-2xl font-bold">{fa.chat.heading}</h1>

      <form onSubmit={submit} className="mt-6 flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={fa.chat.placeholder}
          aria-label={fa.chat.heading}
          data-testid="chat-input"
          className="flex-1 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm focus:border-sky-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={state.kind === "loading"}
          data-testid="chat-send"
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
        >
          {fa.chat.send}
        </button>
      </form>

      <div
        className="mt-6 rounded-lg border border-slate-200 bg-white p-5"
        role="status"
        aria-live="polite"
        data-testid="chat-status"
      >
        {state.kind === "empty" && <p className="text-sm text-slate-500">{fa.chat.empty}</p>}
        {state.kind === "loading" && (
          <p className="text-sm text-slate-500" data-testid="chat-loading">
            {fa.chat.loading}
          </p>
        )}
        {state.kind === "error" && (
          <p className="text-sm text-red-700" data-testid="chat-error">
            {fa.chat.error} {state.message}
          </p>
        )}
        {state.kind === "done" && (
          <div>
            <p className="leading-7 text-slate-800" data-testid="chat-answer">
              {state.answer.text_fa}
            </p>
            {state.answer.status !== "answered" && (
              <p
                className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800"
                data-testid="chat-unknown-notice"
              >
                {fa.chat.unknownNotice}
              </p>
            )}
            <CitationChips answer={state.answer} />
            {isHr && (
              <div className="mt-3">
                <button
                  onClick={async () => {
                    try {
                      await addToGoldenSet({
                        question_fa: question.trim(),
                        expected_status:
                          state.kind === "done" && state.answer.status === "answered"
                            ? "answered"
                            : "unknown",
                        kind: state.kind === "done" && state.answer.status === "answered"
                          ? "in_scope"
                          : "out_of_scope",
                      });
                      setGoldenSaved(true);
                    } catch (err) {
                      setGoldenSaved(false);
                      setState({
                        kind: "error",
                        message: err instanceof Error ? err.message : String(err),
                      });
                    }
                  }}
                  className="rounded-md border border-slate-300 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50"
                >
                  {fa.golden.addToSet}
                </button>
                {goldenSaved && (
                  <span className="ms-2 text-xs text-emerald-700">{fa.golden.added}</span>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
