/**
 * AT-DEMO-01 (BUILD-SPEC §14) — the end-to-end story over the built product:
 * login, chat with a citation, «نمی‌دانم» + the HR list, HR uploads v2 through
 * the admin console, signal recompute, the manager's alerts view, RBAC, audit
 * rows and the employee's transparency notice.
 *
 * One SERIAL story: later steps depend on the state earlier steps create (the
 * v2 upload, the computed alerts). `beforeAll` resets the stack to the seeded
 * demo dataset through POST /dev/reset, so every run starts from the same state.
 *
 * Default target: the disposable fake-LLM stack (infra/docker-compose.test.yml),
 * where e2e/llm-script.json scripts the two demo questions. With E2E_BASE_URL
 * the same story runs against a real-model stack.
 *
 * Synthetic data only (synthetic: true): the demo accounts, the generated
 * personas (people.json) and the generated policy corpus.
 */

import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test, type APIRequestContext, type APIResponse, type Page } from "@playwright/test";

// --- synthetic demo inputs ------------------------------------------------------

const CORPUS_DIR = path.resolve(__dirname, "..", "..", "data", "synthetic", "generated");
const POLICIES_DIR = path.resolve(CORPUS_DIR, "policies");

/** Demo test accounts seeded in dev/test/demo (v0.2.3) — public, not secrets. */
const ACCOUNTS = {
  employee: { username: "کاربر", password: "تست", label: "کارمند" },
  manager: { username: "مدیر", password: "تست", label: "مدیر" },
  hr: { username: "منابع انسانی", password: "تست", label: "منابع انسانی" },
  ceo: { username: "مدیرعامل", password: "تست", label: "مدیرعامل" },
} as const;
type Role = keyof typeof ACCOUNTS;

/** Demo questions (scripted for the fake LLM in e2e/llm-script.json). */
const LEAVE_Q = "سهمیه مرخصی استحقاقی سالانه چند روز است؟";
const OUT_OF_CORPUS_Q = "سیاست دورکاری چند روز در هفته است؟";

type Person = {
  internal_id: string;
  display_name: string;
  manager_internal_id: string | null;
};
const PEOPLE = JSON.parse(
  readFileSync(path.resolve(CORPUS_DIR, "people.json"), "utf8"),
) as Person[];

function displayName(internalId: string): string {
  const person = PEOPLE.find((p) => p.internal_id === internalId);
  if (!person) throw new Error(`synthetic persona ${internalId} missing from people.json`);
  return person.display_name;
}

const P_TALK = displayName("talk");
const P_INTRO = displayName("intro");
/** everyone reporting to the demo manager (persona "mgr") */
const MANAGER_TEAM = new Set(
  PEOPLE.filter((p) => p.manager_internal_id === "mgr").map((p) => p.display_name),
);
const ALL_NAMES = PEOPLE.map((p) => p.display_name);

// --- helpers -------------------------------------------------------------------

type AlertSummary = { alert_id: string; display_name: string | null };
type AuditRow = { action: string };
type Unanswered = { q_id: string; question: string };

async function body<T>(resp: APIResponse): Promise<T> {
  return (await resp.json()) as T;
}

async function submitCredentials(page: Page, role: Role): Promise<void> {
  await page.getByTestId("login-username").fill(ACCOUNTS[role].username);
  await page.getByTestId("login-password").fill(ACCOUNTS[role].password);
  await page.getByTestId("login-submit").click();
  await expect(page.getByTestId("role-label")).toHaveText(`نقش: ${ACCOUNTS[role].label}`);
  // the first-login notice is fetched right after the session starts
  await page.waitForLoadState("networkidle");
}

/** Log in and clear the first-login notice for roles whose notice is not under test. */
async function login(page: Page, role: Role): Promise<void> {
  await page.goto("/");
  await submitCredentials(page, role);
  const notice = page.getByTestId("notice-modal");
  if (await notice.isVisible()) {
    await notice.getByTestId("notice-ack").click();
    await expect(notice).toBeHidden();
  }
  await expect(page.getByTestId("chat-input")).toBeVisible();
}

async function logout(page: Page): Promise<void> {
  await page.getByTestId("nav-logout").click();
  await expect(page.getByTestId("login-username")).toBeVisible();
}

async function ask(page: Page, question: string): Promise<void> {
  await page.getByTestId("chat-input").fill(question);
  await page.getByTestId("chat-send").click();
  await expect(page.getByTestId("chat-loading")).toBeHidden();
  await expect(page.getByTestId("chat-answer")).toBeVisible();
}

async function openConsoleTab(page: Page, tab: string): Promise<void> {
  await page.getByTestId("nav-console").click();
  await page.getByTestId(`console-tab-${tab}`).click();
}

/** Access token of a demo account, for calling the API as that role. */
async function tokenFor(request: APIRequestContext, role: Role): Promise<string> {
  const resp = await request.post("/api/v1/auth/login", {
    data: { username: ACCOUNTS[role].username, password: ACCOUNTS[role].password },
  });
  const { access_token } = await body<{ access_token: string }>(resp);
  expect(access_token, `login as ${role}`).toBeTruthy();
  return access_token;
}

/** Per-call options that authenticate as the given token. */
const as = (token: string) => ({ headers: { authorization: `Bearer ${token}` } });

const listAlerts = async (request: APIRequestContext, token: string): Promise<AlertSummary[]> =>
  (await body<{ alerts: AlertSummary[] }>(await request.get("/api/v1/alerts", as(token)))).alerts;

// --- the story -----------------------------------------------------------------

test.describe.serial("AT-DEMO-01 — end-to-end (synthetic data only)", () => {
  test.beforeAll(async ({ request }) => {
    const reset = await request.post("/dev/reset");
    expect(reset.ok(), await reset.text()).toBeTruthy();
    const seeded = await body<{ demo_users_created: number; policies_ingested: number }>(reset);
    expect(seeded.demo_users_created, "demo accounts after reset").toBeGreaterThanOrEqual(4);
    expect(seeded.policies_ingested, "policy corpus at v1").toBeGreaterThanOrEqual(3);
  });

  test("(7) employee: notice at first login, my data categories, never alerts", async ({ page }) => {
    await page.goto("/");
    await submitCredentials(page, "employee");

    // AT-NOTICE-01: the transparency notice shows until acknowledged
    const notice = page.getByTestId("notice-modal");
    await expect(notice).toBeVisible();
    await expect(notice.getByTestId("notice-title")).not.toBeEmpty();
    // web-first assertions retry: lists arrive asynchronously, slower on a CI runner
    await expect(notice.getByTestId("notice-categories").locator("li").first()).toBeVisible();
    await notice.getByTestId("notice-ack").click();
    await expect(notice).toBeHidden();

    // AT-NOTICE-02: "my data categories" — about the caller, never alert content
    await page.getByTestId("nav-my-data").click();
    await expect(page.getByTestId("my-data-heading")).toBeVisible();
    await expect(page.getByTestId("my-data-category").first()).toBeVisible();
    await expect(page.getByTestId("alerts-heading")).toHaveCount(0);

    // employees have no alerts entry, and the route itself falls back to chat
    await expect(page.getByTestId("nav-alerts")).toHaveCount(0);
    await page.goto("/#/alerts");
    await expect(page.getByTestId("alerts-heading")).toHaveCount(0);
    await expect(page.getByTestId("chat-input")).toBeVisible();
  });

  test("(1) employee asks a policy question → cited answer", async ({ page }) => {
    await login(page, "employee");
    // AT-DEMO-02: the model status dot is green on the logged-in shell
    await expect(page.getByTestId("llm-status")).toHaveAttribute("data-state", "ok");

    await ask(page, LEAVE_Q);
    await expect(page.getByTestId("chat-answer")).not.toBeEmpty();
    await expect(page.getByTestId("chat-unknown-notice")).toHaveCount(0);
    // citation chip: title · clause · VERSION · effective date
    const citation = page.getByTestId("chat-citation").first();
    await expect(citation).toContainText("ماده");
    await expect(citation).toContainText("نسخه v1");
    await expect(citation).toContainText("اعمال از");
  });

  test("(2) out-of-corpus question → نمی‌دانم + appears in the HR unanswered list", async ({
    page,
    request,
  }) => {
    await login(page, "employee");
    await ask(page, OUT_OF_CORPUS_Q);
    await expect(page.getByTestId("chat-answer")).toContainText("نمی‌دانم");
    await expect(page.getByTestId("chat-unknown-notice")).toBeVisible();
    await expect(page.getByTestId("chat-citation")).toHaveCount(0);
    await logout(page);

    const hr = await tokenFor(request, "hr");
    const list = await body<{ questions: Unanswered[] }>(
      await request.get("/api/v1/qa/questions/unanswered", as(hr)),
    );
    expect(list.questions.some((q) => q.question === OUT_OF_CORPUS_Q)).toBe(true);

    // the human path: HR opens the list in the admin console
    await login(page, "hr");
    await openConsoleTab(page, "unanswered");
    await expect(
      page.getByTestId("unanswered-row").filter({ hasText: OUT_OF_CORPUS_Q }),
    ).toHaveCount(1);
  });

  test("(3) HR uploads v2 → the same question is answered from v2", async ({ page }) => {
    await login(page, "hr");
    await openConsoleTab(page, "kb");
    await page.getByTestId("kb-category").selectOption("company_policy");
    await page
      .getByTestId("kb-file-input")
      .setInputFiles(path.resolve(POLICIES_DIR, "doc-leave-v2.docx"));

    // review-before-register: the extracted text shows first, nothing is stored
    const preview = page.getByTestId("kb-preview-text");
    await page.getByTestId("kb-preview-btn").click();
    await expect(preview).toBeVisible();
    expect((await preview.textContent())?.length ?? 0).toBeGreaterThan(50);

    await page.getByTestId("kb-confirm-btn").click();
    await expect(preview).toBeHidden();
    const leaveRow = (version: string) =>
      page
        .getByTestId("kb-doc-row")
        .filter({ hasText: "doc-leave" })
        .filter({ hasText: version });
    await expect(leaveRow("v2")).toContainText("active");
    await expect(leaveRow("v1")).toContainText("superseded");
    await logout(page);

    await login(page, "employee");
    await ask(page, LEAVE_Q);
    await expect(page.getByTestId("chat-answer")).toBeVisible();
    await expect(page.getByTestId("chat-citation").first()).toContainText("نسخه v2");
    await expect(page.getByTestId("chat-citation").filter({ hasText: "v1" })).toHaveCount(0);
  });

  test("(4)+(5) recompute → the manager sees the P-TALK alert with evidence; P-INTRO none", async ({
    page,
    request,
  }) => {
    await login(page, "hr");
    await openConsoleTab(page, "f2");
    await page.getByTestId("console-recompute").click();
    await expect(page.getByText(/recompute: created [1-9]\d* alert/)).toBeVisible();
    await logout(page);

    await login(page, "manager");
    await page.getByTestId("nav-alerts").click();
    await expect(page.getByTestId("alerts-heading")).toBeVisible();

    const alertAbout = (name: string) =>
      page
        .getByTestId("alert-card")
        .filter({ has: page.getByTestId("alert-person").filter({ hasText: name }) });
    const talkCard = alertAbout(P_TALK);
    await expect(talkCard).toHaveCount(1);
    await expect(talkCard.getByTestId("alert-tier")).toHaveText("سطح B");

    // explainable evidence against the person's OWN baseline — never a verdict
    const explanation = (await talkCard.getByTestId("alert-explanation").textContent()) ?? "";
    expect(explanation.trim().length).toBeGreaterThan(0);
    expect(explanation).not.toMatch(/می‌رود|استعفا می‌دهد|ترک خواهد کرد/);
    // dates are shown in Jalali (AGENTS.md): no raw ISO date inside a Persian sentence,
    // but a Jalali one with Persian digits (the demo windows fall in 1405)
    expect(explanation).not.toMatch(/\d{4}-\d{2}-\d{2}/);
    expect(explanation).toMatch(/۱۴۰۵\/[۰-۹]{1,2}\/[۰-۹]{1,2}/);
    await talkCard.getByTestId("alert-expand").click();
    await expect(talkCard.getByTestId("alert-evidence")).toBeVisible();
    await expect(talkCard.getByTestId("alert-evidence-item").first()).toBeVisible();
    await expect(talkCard.getByTestId("alert-evidence-item").first()).toContainText("خط مبنا");

    // (5) the stable persona produces no alert at all
    await expect(alertAbout(P_INTRO)).toHaveCount(0);

    // AT-RBAC-02: the manager sees the own team only
    const shownNames = await page.getByTestId("alert-person").allTextContents();
    expect(shownNames.length).toBeGreaterThan(0);
    for (const name of shownNames) {
      expect(MANAGER_TEAM.has(name), `${name} is not in the manager's team`).toBe(true);
    }

    const hrAlerts = await listAlerts(request, await tokenFor(request, "hr"));
    expect(hrAlerts.some((a) => a.display_name === P_TALK)).toBe(true);
    expect(hrAlerts.some((a) => a.display_name === P_INTRO)).toBe(false);
  });

  test("(6) roles respected per §2, audit rows written, no name reaches the model", async ({
    request,
  }) => {
    const employee = await tokenFor(request, "employee");
    const manager = await tokenFor(request, "manager");
    const ceo = await tokenFor(request, "ceo");

    // employee: never alerts, never HR tools
    expect((await request.get("/api/v1/alerts", as(employee))).status()).toBe(403);
    expect((await request.get("/api/v1/qa/questions/unanswered", as(employee))).status()).toBe(
      403,
    );
    expect((await request.post("/api/v1/alerts/recompute", as(employee))).status()).toBe(403);
    expect(
      (
        await request.post(
          "/api/v1/qa/documents/confirm",
          { ...as(employee), data: { draft_id: "x" } },
        )
      ).status(),
    ).toBe(403);

    // manager: the own team's alerts; no recompute, no HR lists
    const managerAlerts = await listAlerts(request, manager);
    expect(managerAlerts.length).toBeGreaterThan(0);
    for (const a of managerAlerts) expect(MANAGER_TEAM.has(a.display_name ?? "")).toBe(true);
    expect((await request.post("/api/v1/alerts/recompute", as(manager))).status()).toBe(403);
    expect((await request.get("/api/v1/qa/questions/unanswered", as(manager))).status()).toBe(
      403,
    );

    // ceo: every alert, but alert-detail granularity is an open decision
    // (QUESTIONS.md Q7): names withheld and feedback refused until decided
    const ceoAlerts = await listAlerts(request, ceo);
    expect(ceoAlerts.length).toBeGreaterThanOrEqual(managerAlerts.length);
    expect(ceoAlerts.every((a) => a.display_name === null)).toBe(true);
    const feedback = await request.post(
      `/api/v1/alerts/${ceoAlerts[0].alert_id}/feedback`,
      { ...as(ceo), data: { label: "useful" } },
    );
    expect(feedback.status()).toBe(403);

    // FR-14: the story's actions are audited (dev route, unauthenticated by design)
    const audit = await body<{ rows: AuditRow[] }>(await request.get("/dev/audit?limit=200"));
    const actions = new Set(audit.rows.map((r) => r.action));
    for (const action of ["document.upload", "alert.list", "notice.ack"]) {
      expect(actions.has(action), `audit row for ${action}`).toBe(true);
    }

    // AGENTS.md rule 6 (AT-LLM-01): a colleague's name in a question is refused
    // BEFORE any model call — the running app loads the identity registry.
    const named = await request.post("/api/v1/qa/chat", {
      ...as(employee),
      data: { question: `آیین‌نامه مرخصی درباره‌ی ${P_TALK} چه می‌گوید؟` },
    });
    expect(named.status()).toBe(200);
    const namedBody = await body<{ meta: { reason: string | null } }>(named);
    expect(namedBody.meta.reason).toBe("person_name");

    // and nothing the (fake) model received in this whole story carries a name
    const recorded = await body<{ payloads: unknown[] }>(
      await request.get("/dev/llm-payloads"),
    );
    const wire = JSON.stringify(recorded.payloads);
    for (const name of ALL_NAMES) {
      expect(wire.includes(name), `display name "${name}" reached the LLM`).toBe(false);
    }
  });
});
