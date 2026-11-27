/**
 * App shell (PLATFORM-STANDARDS §6.1): RTL, Persian, routes/nav built from the
 * feature registry; the Test Console mounts only in dev/test/demo (§6.2).
 * Business logic stays out of components — data via the typed client.
 */

import { useEffect, useState, type ReactElement } from "react";
import ChatPage from "../features/chat/ChatPage";
import { getMeta, type Meta } from "../shared/api/client";
import { fa } from "../shared/i18n/fa";
import ConsolePage from "../console/ConsolePage";
import LlmStatusDot from "../shared/ui/LlmStatusDot";

const DEV_ENVS = new Set(["dev", "test", "demo"]);

type Route = { path: string; render: () => ReactElement };

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [metaError, setMetaError] = useState(false);
  const [route, setRoute] = useState<string>(window.location.hash.replace("#", "") || "/");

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
  const consoleAllowed = meta ? DEV_ENVS.has(meta.env) : false;

  const routes: Route[] = [];
  if (chatEnabled) routes.push({ path: "/", render: () => <ChatPage /> });
  if (consoleAllowed) routes.push({ path: "/console", render: () => <ConsolePage /> });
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
            {consoleAllowed && (
              <button
                onClick={() => navigate("/console")}
                className={`rounded-md px-2 py-1 ${route === "/console" ? "bg-sky-50 text-sky-700" : "text-slate-600 hover:text-slate-900"}`}
              >
                {fa.shell.navConsole}
              </button>
            )}
          </nav>
        </div>
        <div className="flex items-center gap-4">
          <LlmStatusDot />
          <span className="text-sm text-slate-500">{fa.shell.footer}</span>
        </div>
      </header>

      <main className="flex-1">
        {metaError && (
          <p className="mx-auto mt-6 max-w-2xl px-6 text-sm text-red-700">{fa.shell.metaError}</p>
        )}
        {!metaError && current && current.render()}
        {!metaError && !current && (
          <p className="mx-auto mt-10 max-w-2xl px-6 text-sm text-slate-500">{fa.chat.empty}</p>
        )}
      </main>
    </div>
  );
}
