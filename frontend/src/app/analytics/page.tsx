"use client";
import { useCallback, useEffect, useState } from "react";
import { api, requireAuth } from "@/lib/api";

interface LeaderRow {
  company_name?: string;
  company?: string;
  state?: string | null;
  incident_count?: number;
  distinct_users?: number;
  total_claim_cents?: number;
  [key: string]: any;
}

interface PatternRow {
  denial_reason?: string;
  reason?: string;
  incident_count?: number;
  [key: string]: any;
}

export default function AnalyticsPage() {
  const [leaderboard, setLeaderboard] = useState<LeaderRow[]>([]);
  const [patterns, setPatterns] = useState<PatternRow[]>([]);
  const [company, setCompany] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!requireAuth()) return;
    try {
      const rows = await api<LeaderRow[]>("/api/v3/analytics/leaderboard?limit=50");
      setLeaderboard(rows || []);
    } catch (e: any) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function searchPatterns(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const query = company ? `?company=${encodeURIComponent(company)}` : "";
      const rows = await api<PatternRow[]>(`/api/v3/analytics/patterns${query}`);
      setPatterns(rows || []);
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <main className="space-y-4">
      <h1 className="text-2xl font-bold">Denial pattern analytics</h1>
      {error && <p className="rounded border border-red-300 bg-red-50 p-2 text-sm text-red-700">{error}</p>}

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Company leaderboard</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b">
                <th className="py-1 pr-3">Company</th>
                <th className="py-1 pr-3">State</th>
                <th className="py-1 pr-3">Incidents</th>
                <th className="py-1 pr-3">Users</th>
              </tr>
            </thead>
            <tbody>
              {leaderboard.map((row, i) => (
                <tr key={i} className="border-b">
                  <td className="py-1 pr-3">{row.company_name || row.company || "—"}</td>
                  <td className="py-1 pr-3">{row.state || "—"}</td>
                  <td className="py-1 pr-3">{row.incident_count ?? "—"}</td>
                  <td className="py-1 pr-3">{row.distinct_users ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {leaderboard.length === 0 && (
          <p className="mt-2 text-sm text-gray-500">
            No aggregated data yet. Results appear after enough cases pass the privacy threshold.
          </p>
        )}
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Denial reasons</h2>
        <form onSubmit={searchPatterns} className="mb-3 flex gap-2">
          <input
            className="flex-1 rounded border p-2 text-sm"
            placeholder="Company name (optional)"
            value={company}
            onChange={(e) => setCompany(e.target.value)}
          />
          <button className="rounded bg-blue-600 px-3 py-1 text-sm text-white" type="submit">
            Search
          </button>
        </form>
        <ul className="space-y-1 text-sm">
          {patterns.map((row, i) => (
            <li key={i} className="rounded border p-2">
              {row.denial_reason || row.reason || JSON.stringify(row)}
              {row.incident_count !== undefined ? ` — ${row.incident_count} incidents` : ""}
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
