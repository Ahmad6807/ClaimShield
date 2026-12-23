"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api, requireAuth } from "@/lib/api";
import type { CaseSummary, Page } from "@/lib/types";

export default function DashboardPage() {
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!requireAuth()) return;
    api<Page<CaseSummary>>("/api/v1/cases")
      .then((page) => setCases(page.items))
      .catch((e) => setError(e.message));
  }, []);

  return (
    <main className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">My Cases</h1>
        <Link className="rounded bg-blue-600 px-3 py-1 text-white" href="/cases/new">
          New case
        </Link>
      </div>
      {error && <p className="text-red-600">{error}</p>}
      <ul className="space-y-2">
        {cases.map((c) => (
          <li key={c.id} className="rounded border bg-white p-3">
            <Link href={`/cases/${c.id}`} className="font-semibold text-blue-600">
              {c.item_description || "Untitled case"}
            </Link>
            <div className="text-sm text-gray-600">
              {c.company_name} — {c.status}
            </div>
          </li>
        ))}
      </ul>
    </main>
  );
}
