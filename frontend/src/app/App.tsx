/**
 * App shell (PLATFORM-STANDARDS §6.1): RTL, Persian, routes/nav built from the
 * feature registry; the Test Console mounts only in dev/test/demo (§6.2).
 * Business logic stays out of components — data via the typed client.
 *
 * Routes are gated on the client for NAVIGATION only: the server enforces RBAC
 * on every endpoint, so an employee has no alerts route here AND gets 403
 * from /api/v1/alerts regardless (BUILD-SPEC §2).
 */

import { useEffect, useState, type ReactElement } from "react";
import AlertsPage from "../features/alerts/AlertsPage";
import ChatPage from "../features/chat/ChatPage";
import DataCategoriesPage from "../features/notice/DataCategoriesPage";
import NoticeModal from "../features/notice/NoticeModal";
import LoginPage from "../features/auth/LoginPage";
import ConsolePage from "../console/ConsolePage";
import LlmStatusDot from "../shared/ui/LlmStatusDot";
import {
  getMeta,
  getNotice,
  getRole,
  logout,
  tryRefresh,
  type Meta,
  type Notice,
  type Role,
} from "../shared/api/client";
import { fa } from "../shared/i18n/fa";

// Must mirror the backend DEMO_LOGIN_ENVS (core/settings.py): the local host
// default env is "development", which the demo short-cuts also allow.
const DEV_ENVS = new Set(["dev", "development", "test", "demo"]);
// BUILD-SPEC §2: who can open the alerts view (own team / all / all)
const ALERT_ROLES: Role[] = ["manager", "hr", "ceo"];

type Route = { path: string; render: () => ReactElement };

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [metaError, setMetaError] = useState(false);
  const [route, setRoute] = useState<string>(window.location.hash.replace("#", "") || "/");
  // FR-AUTH-10: on load, try the httpOnly refresh cookie for a fresh access
  // token in memory; without a session the login page shows.
  const [authReady, setAuthReady] = useState(false);
  const [role, setRole] = useState<Role | null>(getRole());
  // FR-15: the transparency notice shows until the signed-in user acknowledges it
  const [notice, setNotice] = useState<Notice | null>(null);

  useEffect(() => {
    tryRefresh().then((ok) => {
      setRole(getRole());
      setAuthReady(ok);
    });
  }, []);

  useEffect(() => {
    getMeta()
      .then((m) => {
        setMeta(m);
        setMetaError(false);
      })
      .catch(() => setMetaError(true));
  }, []);

  useEffect(() => {
    setNotice(null);
    if (!authReady) return;
    let cancelled = false;
    getNotice()
      .then((n) => {
        if (!cancelled && !n.acknowledged) setNotice(n);
      })
      // Never block work on a failing notice call: nothing can be shown
      // without the notice text, and an unacknowledged notice returns next load.
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [authReady, role]);

  useEffect(() => {
    const onHash = () => setRoute(window.location.hash.replace("#", "") || "/");
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Feature registry (§2.1 mirror): only enabled features get a nav entry.
  const chatEnabled = meta?.enabled_features.includes("qa") ?? false;
  // v0.2.3: the admin console is a role-gated header button (manager|hr|ceo);
  // the route itself stays dev-env-gated so pilot never mounts it.
  const consoleAllowed = meta ? DEV_ENVS.has(meta.env) : false;
  const signedIn = authReady && role !== null;
  const canSeeAlerts = signedIn && ALERT_ROLES.includes(role as Role);
  const consoleVisible = consoleAllowed && signedIn && ALERT_ROLES.includes(role as Role);

  const routes: Route[] = [];
  if (chatEnabled) routes.push({ path: "/", render: () => <ChatPage /> });
  if (canSeeAlerts) routes.push({ path: "/alerts", render: () => <AlertsPage /> });
  if (signedIn) routes.push({ path: "/my-data", render: () => <DataCategoriesPage /> });
  if (consoleVisible) routes.push({ path: "/console", render: () => <ConsolePage /> });
  // Unknown or not-permitted hash (e.g. "#/alerts" for an employee) -> first route
  const current = routes.find((r) => r.path === route) ?? routes[0];

  function navigate(path: string) {
    window.location.hash = path;
    setRoute(path);
  }

  async function signOut() {
    await logout();
    setRole(null);
    setAuthReady(false);
    navigate("/");
  }

  const navItem = (active: boolean) =>
    `rounded-md px-2 py-1 ${active ? "bg-sky-50 text-sky-700" : "text-slate-600 hover:text-slate-900"}`;

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <div className="flex items-center gap-6">
          <span className="text-lg font-bold">{fa.shell.brand}</span>
          {signedIn && (
            <nav className="flex gap-4 text-sm" aria-label="main">
              {chatEnabled && (
                <button onClick={() => navigate("/")} className={navItem(route === "/")} data-testid="nav-chat">
                  {fa.shell.navChat}
                </button>
              )}
              {canSeeAlerts && (
                <button
                  onClick={() => navigate("/alerts")}
                  className={navItem(route === "/alerts")}
                  data-testid="nav-alerts"
                >
                  {fa.shell.navAlerts}
                </button>
              )}
              <button
                onClick={() => navigate("/my-data")}
                className={navItem(route === "/my-data")}
                data-testid="nav-my-data"
              >
                {fa.shell.navData}
              </button>
            </nav>
          )}
        </div>
        <div className="flex items-center gap-4">
          <LlmStatusDot />
          {consoleVisible && (
            <button
              onClick={() => navigate("/console")}
              className={`rounded-md border px-2.5 py-1 text-xs font-semibold ${
                route === "/console"
                  ? "border-sky-500 bg-sky-50 text-sky-700"
                  : "border-slate-300 text-slate-600 hover:bg-slate-50"
              }`}
              data-testid="nav-console"
            >
              {fa.shell.navConsole}
            </button>
          )}
          {signedIn && (
            <>
              <span className="text-xs text-slate-500" data-testid="role-label">
                {fa.shell.roleLabel}: {fa.shell.roles[role ?? ""] ?? role}
              </span>
              <button
                onClick={signOut}
                className="rounded-md border border-slate-300 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50"
                data-testid="nav-logout"
              >
                {fa.shell.logout}
              </button>
            </>
          )}
          <span className="text-sm text-slate-500">{fa.shell.footer}</span>
        </div>
      </header>

      <main className="flex-1">
        {!authReady && !metaError && (
          <LoginPage
            onLogin={(r) => {
              setRole(r);
              setAuthReady(true);
            }}
            demoAllowed={meta ? DEV_ENVS.has(meta.env) : false}
          />
        )}
        {authReady && metaError && (
          <p className="mx-auto mt-6 max-w-2xl px-6 text-sm text-red-700">{fa.shell.metaError}</p>
        )}
        {authReady && !metaError && current && current.render()}
        {authReady && !metaError && !current && (
          <p className="mx-auto mt-10 max-w-2xl px-6 text-sm text-slate-500">{fa.chat.empty}</p>
        )}
      </main>

      {notice && <NoticeModal notice={notice} onAcked={() => setNotice(null)} />}
    </div>
  );
}
