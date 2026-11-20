/**
 * Test Console placeholder — the nine screens arrive with M5 (§6.2).
 * Internal tool: English labels are acceptable; RTL not required here.
 */

import { fa } from "../shared/i18n/fa";

export default function ConsolePage() {
  return (
    <section className="mx-auto w-full max-w-2xl px-6 py-10" dir="ltr">
      <h1 className="text-2xl font-bold text-slate-900">{fa.console.heading}</h1>
      <p className="mt-3 text-sm text-slate-600">{fa.console.body}</p>
      <p className="mt-4 text-xs text-slate-500">{fa.console.screensNote}</p>
    </section>
  );
}
