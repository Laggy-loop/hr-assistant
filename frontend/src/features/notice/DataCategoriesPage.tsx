/**
 * "My data categories" page (FR-15 / BUILD-SPEC §9 view 4): the categories used
 * about the caller — NEVER alert content (AT-NOTICE-02).
 */

import { useEffect, useState } from "react";
import { getDataCategories, type DataCategories } from "../../shared/api/client";
import { fa } from "../../shared/i18n/fa";

export default function DataCategoriesPage() {
  const [data, setData] = useState<DataCategories | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getDataCategories()
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  return (
    <section className="mx-auto w-full max-w-2xl px-6 py-10">
      <h1 className="text-2xl font-bold" data-testid="my-data-heading">
        {fa.dataCategories.heading}
      </h1>
      {error && <p className="mt-4 text-sm text-red-700">{error}</p>}
      {data && (
        <>
          <ul className="mt-6 space-y-2" data-testid="my-data-categories">
            {data.categories_fa.map((c) => (
              <li
                key={c}
                className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm"
                data-testid="my-data-category"
              >
                {c}
              </li>
            ))}
          </ul>
          <p className="mt-4 text-xs text-slate-500">{data.note_fa}</p>
        </>
      )}
    </section>
  );
}
