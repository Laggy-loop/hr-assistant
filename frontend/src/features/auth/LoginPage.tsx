/**
 * Login (SRS v0.2.2 FR-AUTH-02 + FR-AUTH-08): username/password via
 * /auth/login, plus the guarded demo role buttons in dev/test/demo only.
 * The access token stays in memory; the refresh cookie is server-managed.
 */

import { useState } from "react";
import { demoLogin, login, type Role } from "../../shared/api/client";
import { fa } from "../../shared/i18n/fa";

const ROLES: { role: Role; label: string }[] = [
  { role: "employee", label: "کارمند" },
  { role: "manager", label: "مدیر" },
  { role: "hr", label: "منابع انسانی" },
  { role: "ceo", label: "مدیرعامل" },
];

export default function LoginPage({
  onLogin,
  demoAllowed,
}: {
  onLogin: (role: Role) => void;
  demoAllowed: boolean;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState<Role | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const resp = await login(username, password);
      onLogin(resp.role);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function demo(role: Role) {
    setDemoBusy(role);
    setError("");
    try {
      const resp = await demoLogin(role);
      onLogin(resp.role);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDemoBusy(null);
    }
  }

  return (
    <section className="mx-auto w-full max-w-md px-6 py-16">
      <h1 className="text-2xl font-bold">{fa.app.title}</h1>

      <form onSubmit={submit} className="mt-8 grid gap-3">
        <input
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder={fa.login.username}
          autoComplete="username"
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm focus:border-sky-500 focus:outline-none"
        />
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder={fa.login.password}
          autoComplete="current-password"
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm focus:border-sky-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy || !username || !password}
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
        >
          {fa.login.submit}
        </button>
        {error && <p className="text-sm text-red-700">{fa.login.error}: {error}</p>}
      </form>

      {demoAllowed && (
        <>
          <p className="mt-8 text-sm text-slate-600">{fa.login.subtitle}</p>
          <div className="mt-3 grid gap-3">
            {ROLES.map(({ role, label }) => (
              <button
                key={role}
                onClick={() => demo(role)}
                disabled={demoBusy !== null}
                className="rounded-lg border border-slate-300 bg-white px-4 py-3 text-start text-sm font-semibold hover:border-sky-500 hover:bg-sky-50 disabled:opacity-50"
              >
                {label}
                <span className="ms-2 text-xs font-normal text-slate-400">{role}</span>
              </button>
            ))}
          </div>
          <p className="mt-4 text-xs text-slate-400">{fa.login.note}</p>
        </>
      )}
    </section>
  );
}
