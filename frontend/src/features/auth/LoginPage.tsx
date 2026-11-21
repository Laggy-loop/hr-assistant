/**
 * Login (demo): pick a seeded demo user per role (BUILD-SPEC §9 view 1).
 * No password — documented demo auth mode; real SSO is TBD (QUESTIONS.md).
 */

import { useState } from "react";
import { demoLogin, setAuth, type Role } from "../../shared/api/client";
import { fa } from "../../shared/i18n/fa";

const ROLES: { role: Role; label: string }[] = [
  { role: "employee", label: "کارمند" },
  { role: "manager", label: "مدیر" },
  { role: "hr", label: "منابع انسانی" },
  { role: "ceo", label: "مدیرعامل" },
];

export default function LoginPage({ onLogin }: { onLogin: (role: Role) => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<Role | null>(null);

  async function login(role: Role) {
    setBusy(role);
    setError("");
    try {
      const resp = await demoLogin(role);
      setAuth(resp.token, resp.role);
      onLogin(resp.role);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="mx-auto w-full max-w-md px-6 py-16">
      <h1 className="text-2xl font-bold">{fa.app.title}</h1>
      <p className="mt-2 text-sm text-slate-600">{fa.login.subtitle}</p>
      <div className="mt-8 grid gap-3">
        {ROLES.map(({ role, label }) => (
          <button
            key={role}
            onClick={() => login(role)}
            disabled={busy !== null}
            className="rounded-lg border border-slate-300 bg-white px-4 py-3 text-start text-sm font-semibold hover:border-sky-500 hover:bg-sky-50 disabled:opacity-50"
          >
            {label}
            <span className="ms-2 text-xs font-normal text-slate-400">{role}</span>
          </button>
        ))}
      </div>
      {error && <p className="mt-4 text-sm text-red-700">{fa.login.error}: {error}</p>}
      <p className="mt-6 text-xs text-slate-400">{fa.login.note}</p>
    </section>
  );
}
