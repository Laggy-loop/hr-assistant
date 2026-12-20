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
  /** who the alert is about — only for roles allowed alert details (BUILD-SPEC §2); null otherwise (CEO, Q7) */
  display_name: string | null;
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

// --- auth state (FR-AUTH-10: access token in MEMORY only, refresh in an
// httpOnly cookie managed by the server; nothing token-like in localStorage) --

let accessToken: string | null = null;
let currentRole: Role | null = null;

export function getToken(): string | null {
  return accessToken;
}

export function getRole(): Role | null {
  return currentRole;
}

export function setAuth(token: string, role: Role): void {
  accessToken = token;
  currentRole = role;
}

export function clearAuth(): void {
  accessToken = null;
  currentRole = null;
}

export type LoginResult = { access_token: string; expires_in: number; role: Role };

/** Username/password login (FR-AUTH-02); refresh cookie set by the server. */
export async function login(username: string, password: string): Promise<LoginResult> {
  const resp = await fetch(`${API_BASE}/api/v1/auth/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  const data = await parse<{
    access_token: string;
    expires_in: number;
    role: Role;
  }>(resp);
  setAuth(data.access_token, data.role);
  return data;
}

/** Silent refresh on load: the httpOnly cookie returns a fresh access token. */
export async function tryRefresh(): Promise<boolean> {
  try {
    const resp = await fetch(`${API_BASE}/api/v1/auth/refresh`, { method: "POST" });
    if (!resp.ok) return false;
    const data = (await resp.json()) as { access_token: string; role: Role };
    setAuth(data.access_token, data.role);
    return true;
  } catch {
    return false;
  }
}

export async function logout(): Promise<void> {
  try {
    await fetch(`${API_BASE}/api/v1/auth/logout`, {
      method: "POST",
      headers: { ...authHeaders() },
    });
  } finally {
    clearAuth();
  }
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

async function patch<T>(path: string, body?: unknown): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    method: "PATCH",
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

export async function demoLogin(role: Role): Promise<LoginResult> {
  const resp = await post<{
    access_token: string;
    expires_in: number;
    pid: string;
    role: Role;
  }>("/api/v1/auth/demo-login", { role });
  setAuth(resp.access_token, resp.role);
  return resp;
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

// --- admin users (FR-AUTH-07, HR-only) ---------------------------------------

export type AdminUser = {
  user_id: string;
  username: string;
  pid: string;
  role: Role;
  is_active: boolean;
  last_login_at: string | null;
};

export async function listUsers(): Promise<{ users: AdminUser[] }> {
  return get("/api/v1/admin/users");
}

export async function createUser(body: {
  username: string;
  password: string;
  pid: string;
  role: Role;
}): Promise<AdminUser> {
  return post("/api/v1/admin/users", body);
}

export async function updateUser(
  userId: string,
  body: { role?: Role; is_active?: boolean },
): Promise<{ user_id: string }> {
  return patch(`/api/v1/admin/users/${userId}`, body);
}

export async function resetPassword(
  userId: string,
  new_password: string,
): Promise<{ reset: boolean }> {
  return post(`/api/v1/admin/users/${userId}/reset-password`, { new_password });
}

// --- golden set (FR-GT-01: HR adds items from the UI) ------------------------

export type GoldenItem = {
  id: string;
  question_fa: string;
  expected_status: string;
  gold_chunk_ids: string[];
  kind: string;
  created_by: string | null;
};

export async function addToGoldenSet(body: {
  question_fa: string;
  expected_status: string;
  kind: string;
  gold_chunk_ids?: string[];
  gold_answer_fa?: string | null;
}): Promise<GoldenItem> {
  return post("/api/v1/qa/golden", body);
}

export async function listGolden(kind?: string): Promise<{ items: GoldenItem[] }> {
  return get(`/api/v1/qa/golden${kind ? `?kind=${kind}` : ""}`);
}

// --- knowledge base (v0.2.3: HR/CEO, review-before-register) -----------------

export type KbDocument = {
  doc_id: string;
  version: string;
  title: string;
  category: string;
  status: string;
  effective_date: string;
  uploaded_by: string | null;
};

export type KbPreview = {
  draft_id: string;
  doc_id: string;
  version: string;
  title: string;
  category: string;
  effective_date: string;
  clause_count: number;
  text_preview: string;
};

export async function previewDocument(
  file: File,
  category: string,
): Promise<KbPreview> {
  const form = new FormData();
  form.append("file", file);
  const resp = await fetch(
    `${API_BASE}/api/v1/qa/documents/preview?category=${encodeURIComponent(category)}`,
    { method: "POST", headers: { ...authHeaders() }, body: form },
  );
  return parse<KbPreview>(resp);
}

export async function confirmDocument(draftId: string): Promise<{
  doc_id: string;
  version: string;
  clauses: number;
}> {
  return post("/api/v1/qa/documents/confirm", { draft_id: draftId });
}

export async function listKbDocuments(): Promise<{ documents: KbDocument[] }> {
  return get("/api/v1/qa/documents");
}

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
  // F2 pipeline run — HR-only product endpoint (BUILD-SPEC §8), surfaced as a
  // console button so the "recompute signals" demo beat has a UI.
  recompute: () =>
    post<{ created_alerts: number; alerts: { alert_id: string; pid: string; tier: string }[] }>(
      "/api/v1/alerts/recompute",
    ),
  evalRun: () =>
    post<{ hit_rate: number; target: number; active_versions: string[] }>("/dev/eval/run"),
};
