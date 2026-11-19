import { fa } from "./i18n/fa";

/**
 * M0 shell: verifies RTL layout, Persian rendering, and the bundled Vazirmatn font.
 * Chat (F1), alerts view (F2), notice modal and demo-login arrive in M3-M5.
 */
function App() {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
        <span className="text-lg font-bold">{fa.shell.brand}</span>
        <span className="text-sm text-slate-500">{fa.shell.footer}</span>
      </header>

      <main className="mx-auto w-full max-w-2xl px-6 py-10">
        <h1 className="text-2xl font-bold">{fa.home.heading}</h1>
        <p className="mt-3 leading-7 text-slate-700">{fa.home.body}</p>

        <h2 className="mt-8 text-lg font-semibold">{fa.home.checklistTitle}</h2>
        <ul className="mt-3 list-disc space-y-2 ps-6 text-slate-700">
          {fa.home.checklist.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </main>
    </div>
  );
}

export default App;
