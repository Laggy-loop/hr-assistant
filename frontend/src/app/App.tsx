/**
 * App shell (PLATFORM-STANDARDS §6.1): RTL, Persian, routes/nav built from the
 * feature registry; the Test Console mounts only in dev/test/demo (§6.2).
 * Business logic stays out of components — data via the typed client.
 */

import { useEffect, useState, type ReactElement } from "react";
import ChatPage from "../features/chat/ChatPage";
import { getMeta, getRole, logout, tryRefresh, type Meta, type Role } from "../shared/api/client";
import { fa } from "../shared/i18n/fa";
import ConsolePage from "../console/ConsolePage";
import LlmStatusDot from "../shared/ui/LlmStatusDot";
import LoginPage from "../features/auth/LoginPage";

// Must mirror the backend DEMO_LOGIN_ENVS (core/settings.py): the local host
// default env is "development", which the demo short-cuts also allow.
const DEV_ENVS = new Set(["dev", "development", "test", "demo"]);

type Route = { path: string; render: () => ReactElement };

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [metaError, setMetaError] = useState(false);
  const [route, setRoute] = useState<string>(window.location.hash.replace("#", "") || "/");
  // FR-AUTH-10: on load, try the httpOnly refresh cookie for a fresh access
  // token in memory; without a session the login page shows.
  const [authReady, setAuthReady] = useState(false);
  const [role, setRole] = useState<Role | null>(getRole());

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
    const onHash = () => setRoute(window.location.hash.replace("#", "") || "/");
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Feature registry (§2.1 mirror): only enabled features get a nav entry.
  const chatEnabled = meta?.enabled_features.includes("qa") ?? false;
  // v0.2.3: the admin console is a role-gated header button (manager|hr|ceo);
  // the route itself stays dev-env-gated so pilot never mounts it.
  const consoleAllowed = meta ? DEV_ENVS.has(meta.env) : false;
  const consoleVisible = consoleAllowed && authReady && ["manager", "hr", "ceo"].includes(role ?? "");

  const routes: Route[] = [];
  if (chatEnabled) routes.push({ path: "/", render: () => <ChatPage /> });
  if (consoleVisible) routes.push({ path: "/console", render: () => <ConsolePage /> });
  const current = routes.find((r) => r.path === route) ?? routes[0];

  function navigate(path: string) {
    window.location.hash = path;
    setRoute(path);
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <div className="flex items-center gap-6">
          <span className="text-lg font-bold">{fa.shell.brand}</span>
          <nav className="flex gap-4 text-sm">
            {chatEnabled && (
              <button
                onClick={() => navigate("/")}
                className={`rounded-md px-2 py-1 ${route === "/" ? "bg-sky-50 text-sky-700" : "text-slate-600 hover:text-slate-900"}`}
              >
                {fa.shell.navChat}
              </button>
            )}

          </nav>
        </div>
        <div className="flex items-center gap-4">
          <LlmStatusDot />
          {authReady && role && ["manager", "hr", "ceo"].includes(role) && (
            <button
              onClick={() => navigate("/console")}
              className={`rounded-md border px-2.5 py-1 text-xs font-semibold ${
                route === "/console"
                  ? "border-sky-500 bg-sky-50 text-sky-700"
                  : "border-slate-300 text-slate-600 hover:bg-slate-50"
              }`}
            >
              {fa.shell.navConsole}
            </button>
          )}
          {authReady && role && (
            <>
              <span className="text-xs text-slate-500">
                {fa.shell.roleLabel}: {role}
              </span>
              <button
                onClick={async () => {
                  await logout();
                  setRole(null);
                  setAuthReady(false);
                }}
                className="rounded-md border border-slate-300 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50"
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
    </div>
  );
}
