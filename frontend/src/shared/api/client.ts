/**
 * Typed API client (PLATFORM-STANDARDS §6.1): the only module allowed to talk
 * to the backend. Types come from the generated OpenAPI schema — never
 * hand-written DTOs. Auth state (demo JWT) lives here too.
 */

import type { operations } from "./schema";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

export type Meta = {
  version: string;
  env: string;
  enabled_features: string[];
};

export type Role = "employee" | "manager" | "hr" | "ceo";

export type Citation = {
  chunk_id: string;
  doc_id: string;
  doc_title: string;
  clause_no: string;
  version: string;
  effective_date: string;
};

export type Answer = {
  status: "answered" | "unknown" | "escalated";
  text_fa: string;
  citations: Citation[];
  escalation_id: string | null;
};

type ChatOperation = operations["chat_api_v1_qa_chat_post"];

export type ChatRequest = NonNullable<ChatOperation["requestBody"]>["content"]["application/json"];

export type ChatResponse = { answer: Answer };

export type EvidenceItem = {
  signal: string;
  window: [string, string];
  description_en: string;
  baseline_confidence: "low" | "medium" | "high";
};

export type AlertRow = {
  alert_id: string;
  pid: string;
  tier: "A" | "B" | "C";
  status: "pending_hr" | "visible" | "closed";
  signals: string[];
  explanation_fa: string;
  suggested_response_fa: string | null;
  evidence: EvidenceItem[];
};

export type AlertDetail = AlertRow & {
  feedback: { by_pid: string; label: string }[];
};

export type Notice = {
  version: string;
  title_fa: string;
  body_fa: string;
  data_categories_fa: string[];
  no_automated_decisions_fa: string;
  acknowledged: boolean;
};

export type UnansweredQuestion = {
  q_id: string;
  question: string;
  asked_at: string | null;
  escalation_status: string | null;
  summary_fa: string | null;
};

// --- auth state -------------------------------------------------------------

const TOKEN_KEY = "hr_token";
const ROLE_KEY = "hr_role";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getRole(): Role | null {
  const role = localStorage.getItem(ROLE_KEY);
  return role === "employee" || role === "manager" || role === "hr" || role === "ceo"
    ? role
    : null;
}

export function setAuth(token: string, role: Role): void {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(ROLE_KEY, role);
}

export function clearAuth(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(ROLE_KEY);
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { authorization: `Bearer ${token}` } : {};
}

async function parse<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    const body = (await resp.json().catch(() => null)) as
      | { detail?: { detail?: string; title?: string } | string }
      | null;
    // problem-details (§3): {type,title,status,detail,code} or FastAPI default {detail}
    const detail =
      typeof body?.detail === "string"
        ? body.detail
        : body?.detail?.detail ?? body?.detail?.title ?? `HTTP ${resp.status}`;
    if (resp.status === 401) clearAuth();
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

async function get<T>(path: string): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, { headers: { ...authHeaders() } });
  return parse<T>(resp);
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json", ...authHeaders() },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return parse<T>(resp);
}

// --- product endpoints --------------------------------------------------------

export async function getMeta(): Promise<Meta> {
  const resp = await fetch(`${API_BASE}/api/v1/meta`);
  return parse<Meta>(resp);
}

// LLM status dot (SRS v0.2.2 FR-LIVE-06): ok | degraded | down (+ detail when
// the backend exposes it — pilot hides detail from non-HR).
export type LlmHealth = {
  llm: "ok" | "degraded" | "down";
  ok?: boolean | null;
  error?: string | null;
};

export async function getLlmHealth(): Promise<LlmHealth> {
  const resp = await fetch(`${API_BASE}/api/v1/health/llm`, {
    headers: { ...authHeaders() },
  });
  return parse<LlmHealth>(resp);
}

export async function demoLogin(role: Role): Promise<{ token: string; pid: string; role: Role }> {
  return post("/api/v1/auth/demo-login", { role });
}

export async function askChat(body: ChatRequest): Promise<ChatResponse> {
  return post("/api/v1/qa/chat", body);
}

export async function listAlerts(): Promise<{ alerts: AlertRow[]; count: number }> {
  return get("/api/v1/alerts");
}

export async function getAlert(id: string): Promise<AlertDetail> {
  return get(`/api/v1/alerts/${id}`);
}

export async function giveFeedback(
  id: string,
  label: "useful" | "not_relevant",
): Promise<unknown> {
  return post(`/api/v1/alerts/${id}/feedback`, { label });
}

export async function approveAlert(id: string): Promise<{ alert_id: string; status: string }> {
  return post(`/api/v1/alerts/${id}/approve`);
}

export async function getNotice(): Promise<Notice> {
  return get("/api/v1/me/notice");
}

export async function ackNotice(): Promise<{ acknowledged: boolean; version: string }> {
  return post("/api/v1/me/notice/ack");
}

export type DataCategories = { pid: string; categories_fa: string[]; note_fa: string };

export async function getDataCategories(): Promise<DataCategories> {
  return get("/api/v1/me/data-categories");
}

export async function listUnanswered(): Promise<{ questions: UnansweredQuestion[] }> {
  return get("/api/v1/qa/questions/unanswered");
}

// --- console endpoints (dev/test/demo only; §6.2) ------------------------------

export type LlmPayload = Record<string, unknown>;

export type AuditRow = {
  id: number;
  actor_pid: string | null;
  action: string;
  object_type: string;
  object_id: string;
  at: string | null;
};

export type F2Inspection = {
  pid: string;
  series: { signal: string; week: string; value: number }[];
  baselines: Record<string, { center: number; scale: number; confidence: string }>;
  deviations: Record<string, unknown>[];
  deviating_signals: string[];
  why_no_alert: string[];
};

export type RetrievalTrace = {
  chunks: Record<string, unknown>[];
  verdict: string;
  answer: string;
};

export const consoleApi = {
  seed: () => post<{ seeded_people: number }>("/dev/seed"),
  reset: () => post<{ reset: boolean; seeded_people: number }>("/dev/reset"),
  clockAdvance: (days = 0, weeks = 0) => post<{ now: string }>("/dev/clock/advance", { days, weeks }),
  impersonate: (role: Role) =>
    post<{ token: string; pid: string; role: Role }>(`/dev/impersonate?role=${role}`),
  llmPayloads: () => get<{ payloads: LlmPayload[] }>("/dev/llm-payloads"),
  audit: (limit = 50) => get<{ rows: AuditRow[] }>(`/dev/audit?limit=${limit}`),
  retrievalTrace: (question: string) =>
    get<RetrievalTrace>(`/dev/retrieval-trace/${encodeURIComponent(question)}`),
  f2Inspector: (pid: string) =>
    get<F2Inspection>(`/dev/f2-inspector/${encodeURIComponent(pid)}`),
  evalRun: () =>
    post<{ hit_rate: number; target: number; active_versions: string[] }>("/dev/eval/run"),
};
