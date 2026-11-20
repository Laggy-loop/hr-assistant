/**
 * Typed API client (PLATFORM-STANDARDS §6.1): the only module allowed to talk
 * to the backend. Types come from the generated OpenAPI schema — never
 * hand-written DTOs.
 */

import type { operations } from "./schema";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

export type Meta = {
  version: string;
  env: string;
  enabled_features: string[];
};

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

async function parse<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    const body = (await resp.json().catch(() => null)) as { detail?: unknown } | null;
    // problem-details (§3): {type,title,status,detail,code} or FastAPI default {detail}
    const detail =
      body && typeof body.detail === "string" ? body.detail : `HTTP ${resp.status}`;
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export async function getMeta(): Promise<Meta> {
  const resp = await fetch(`${API_BASE}/api/v1/meta`);
  return parse<Meta>(resp);
}

export async function askChat(body: ChatRequest): Promise<ChatResponse> {
  const resp = await fetch(`${API_BASE}/api/v1/qa/chat`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  return parse<ChatResponse>(resp);
}

export type ChatResponse = {
  answer: Answer;
};
