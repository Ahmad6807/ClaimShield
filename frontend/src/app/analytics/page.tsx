"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, requireAuth } from "@/lib/api";
import { Alert, EmptyState, Skeleton } from "@/components/ui";
import { BarChart, Building2, Info, Layers, Search } from "@/components/icons";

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

function companyOf(row: LeaderRow) {
  return row.company_name || row.company || "—";
}

export default function AnalyticsPage() {
  const [leaderboard, setLeaderboard] = useState<LeaderRow[]>([]);
  const [patterns, setPatterns] = useState<PatternRow[]>([]);
  const [company, setCompany] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [searched, setSearched] = useState(false);

  const load = useCallback(async () => {
    if (!requireAuth()) return;
    try {
      const rows = await api<LeaderRow[]>("/api/v3/analytics/leaderboard?limit=50");
      setLeaderboard(rows || []);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function searchPatterns(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setSearching(true);
    try {
      const query = company ? `?company=${encodeURIComponent(company)}` : "";
      const rows = await api<PatternRow[]>(`/api/v3/analytics/patterns${query}`);
      setPatterns(rows || []);
      setSearched(true);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSearching(false);
    }
  }

  const maxIncidents = useMemo(() => {
    const values = leaderboard.map((r) => Number(r.incident_count ?? 0));
    return Math.max(1, ...values);
  }, [leaderboard]);

  const maxPattern = useMemo(() => {
    const values = patterns.map((r) => Number(r.incident_count ?? 0));
    return Math.max(1, ...values);
  }, [patterns]);

  const totalIncidents = useMemo(
    () => leaderboard.reduce((sum, r) => sum + Number(r.incident_count ?? 0), 0),
    [leaderboard]
  );
  const totalCompanies = leaderboard.length;

  return (
    <main className="space-y-8">
      <div className="animate-fade-up">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          Denial pattern analytics
        </h1>
        <p className="mt-1.5 text-sm text-slate-500">
          Aggregate denial data across cases. Rows stay hidden until they pass
          the privacy threshold.
        </p>
      </div>

      {error && <Alert onClose={() => setError("")}>{error}</Alert>}

      <section className="grid gap-4 sm:grid-cols-3">
        {[
          { label: "Companies listed", value: totalCompanies, icon: Building2 },
          { label: "Reported incidents", value: totalIncidents, icon: BarChart },
          { label: "Denial reasons found", value: patterns.length, icon: Layers },
        ].map((stat, i) => {
          const Icon = stat.icon;
          return (
            <div
              key={stat.label}
              className="card animate-fade-up flex items-center gap-4 p-5"
              style={{ animationDelay: `${i * 50}ms` }}
            >
              <span className="bg-brand-50 text-brand-600 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl">
                <Icon className="h-5 w-5" />
              </span>
              <div>
                <p className="text-2xl leading-none font-bold text-slate-900">
                  {loading ? "—" : stat.value}
                </p>
                <p className="mt-1 text-xs font-medium text-slate-500">{stat.label}</p>
              </div>
            </div>
          );
        })}
      </section>

      <section className="card animate-fade-up p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="section-title">
            <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
              <Building2 className="h-4 w-4" />
            </span>
            Company leaderboard
          </h2>
          <span className="inline-flex items-center gap-1.5 text-xs text-slate-400">
            <Info className="h-3.5 w-3.5" />
            Minimum group size protects privacy
          </span>
        </div>

        {loading ? (
          <div className="mt-5 space-y-3">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-10 w-full" />
            ))}
          </div>
        ) : leaderboard.length === 0 ? (
          <div className="mt-5">
            <EmptyState
              icon={<BarChart className="h-5 w-5" />}
              title="No aggregated data yet"
              description="Results appear after enough cases pass the privacy threshold. Keep tracking your own cases in the dashboard."
            />
          </div>
        ) : (
          <div className="mt-5 overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs tracking-wide text-slate-500 uppercase">
                  <th className="py-2.5 pr-4 font-semibold">Company</th>
                  <th className="py-2.5 pr-4 font-semibold">State</th>
                  <th className="py-2.5 pr-4 font-semibold">Incidents</th>
                  <th className="py-2.5 pr-4 font-semibold">Users</th>
                </tr>
              </thead>
              <tbody>
                {leaderboard.map((row, i) => {
                  const incidents = Number(row.incident_count ?? 0);
                  const pct = Math.max(6, Math.round((incidents / maxIncidents) * 100));
                  return (
                    <tr
                      key={i}
                      className="border-b border-slate-100 transition last:border-0 hover:bg-slate-50/80"
                    >
                      <td className="py-3 pr-4 font-semibold text-slate-900">
                        {companyOf(row)}
                      </td>
                      <td className="py-3 pr-4 text-slate-600">{row.state || "—"}</td>
                      <td className="py-3 pr-4">
                        <div className="flex items-center gap-3">
                          <span className="w-10 font-semibold text-slate-900">
                            {row.incident_count ?? "—"}
                          </span>
                          <div className="h-2 w-32 overflow-hidden rounded-full bg-slate-100 sm:w-48">
                            <div
                              className="from-brand-500 to-violet-500 h-full rounded-full bg-linear-to-r"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="py-3 pr-4 text-slate-600">
                        {row.distinct_users ?? "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card animate-fade-up p-5 sm:p-6">
        <h2 className="section-title">
          <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
            <Search className="h-4 w-4" />
          </span>
          Denial reasons
        </h2>
        <form onSubmit={searchPatterns} className="mt-5 flex flex-col gap-2 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              className="input pl-10"
              placeholder="Company name (optional)"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              aria-label="Company name"
            />
          </div>
          <button className="btn btn-primary" type="submit" disabled={searching}>
            {searching ? "Searching..." : "Search"}
          </button>
        </form>

        <div className="mt-5 space-y-2.5">
          {patterns.length > 0 ? (
            patterns.map((row, i) => {
              const incidents = Number(row.incident_count ?? 0);
              const pct = Math.max(6, Math.round((incidents / maxPattern) * 100));
              const label = row.denial_reason || row.reason || JSON.stringify(row);
              return (
                <div
                  key={i}
                  className="animate-fade-in rounded-xl border border-slate-100 bg-slate-50/60 p-4"
                >
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-medium text-slate-800">{label}</p>
                    {row.incident_count !== undefined && (
                      <span className="shrink-0 text-xs font-semibold whitespace-nowrap text-slate-500">
                        {row.incident_count} incidents
                      </span>
                    )}
                  </div>
                  {row.incident_count !== undefined && (
                    <div className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-white">
                      <div
                        className="from-brand-500 to-violet-500 h-full rounded-full bg-linear-to-r"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  )}
                </div>
              );
            })
          ) : (
            <EmptyState
              icon={<Search className="h-5 w-5" />}
              title={searched ? "No denial reasons found" : "Search denial reasons"}
              description={
                searched
                  ? "Try another company name, or leave the field empty to see all patterns."
                  : "Enter a company name, or search with an empty field to see all patterns."
              }
            />
          )}
        </div>
      </section>
    </main>
  );
}
