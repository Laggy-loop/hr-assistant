/**
 * Login (SRS v0.2.2 FR-AUTH-02 + FR-AUTH-08): username/password via
 * /auth/login; in dev/test/demo a hint lists the seeded demo accounts.
 * The access token stays in memory; the refresh cookie is server-managed.
 */

import { useState } from "react";
import { login, type Role } from "../../shared/api/client";
import { fa } from "../../shared/i18n/fa";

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

  return (
    <section className="mx-auto w-full max-w-md px-6 py-16">
      <h1 className="text-2xl font-bold">{fa.app.title}</h1>

      <form onSubmit={submit} className="mt-8 grid gap-3">
        <input
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder={fa.login.username}
          aria-label={fa.login.username}
          autoComplete="username"
          data-testid="login-username"
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm focus:border-sky-500 focus:outline-none"
        />
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder={fa.login.password}
          aria-label={fa.login.password}
          autoComplete="current-password"
          data-testid="login-password"
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm focus:border-sky-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy || !username || !password}
          data-testid="login-submit"
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-700 disabled:opacity-50"
        >
          {fa.login.submit}
        </button>
        {error && (
          <p className="text-sm text-red-700" data-testid="login-error">
            {fa.login.error}: {error}
          </p>
        )}
      </form>

      {demoAllowed && (
        <div className="mt-8 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs leading-6 text-amber-900">
          <p className="font-semibold">{fa.login.demoAccountsTitle}</p>
          <p>{fa.login.demoAccountsList}</p>
        </div>
      )}
    </section>
  );
}
