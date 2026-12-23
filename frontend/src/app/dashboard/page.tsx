"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, requireAuth } from "@/lib/api";
import type { CaseSummary, Page, User } from "@/lib/types";
import { Alert, EmptyState, Skeleton, StatusBadge, cn } from "@/components/ui";
import {
  ArrowRight,
  Check,
  Clock,
  FolderOpen,
  Plus,
  Search,
  ShieldCheck,
} from "@/components/icons";
import { CASE_STEPS, formatAmount, formatDate, statusMeta } from "@/lib/ui";

const FILTERS: { id: string; label: string; match: (s: string) => boolean }[] = [
  { id: "all", label: "All", match: () => true },
  { id: "draft", label: "Draft", match: (s) => s === "DRAFT" },
  { id: "processing", label: "Processing", match: (s) => s === "PROCESSING_DOCS" },
  { id: "review", label: "Ready for review", match: (s) => s === "READY_FOR_REVIEW" },
  {
    id: "active",
    label: "In progress",
    match: (s) =>
      ["SIGNED", "SENT", "AWAITING_RESPONSE", "ESCALATED", "RESPONSE_RECEIVED"].includes(s),
  },
  { id: "closed", label: "Closed", match: (s) => ["SETTLED", "CLOSED"].includes(s) },
];

export default function DashboardPage() {
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");

  useEffect(() => {
    if (!requireAuth()) return;
    api<User>("/api/v1/auth/me")
      .then(setUser)
      .catch(() => null);
    api<Page<CaseSummary>>("/api/v1/cases")
      .then((page) => setCases(page.items))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const counts = useMemo(() => {
    const map: Record<string, number> = {};
    for (const f of FILTERS) map[f.id] = cases.filter((c) => f.match(c.status)).length;
    return map;
  }, [cases]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matchFilter = FILTERS.find((f) => f.id === filter)?.match ?? (() => true);
    return cases.filter((c) => {
      if (!matchFilter(c.status)) return false;
      if (!q) return true;
      return (
        (c.item_description || "").toLowerCase().includes(q) ||
        (c.company_name || "").toLowerCase().includes(q) ||
        (c.item_category || "").toLowerCase().includes(q)
      );
    });
  }, [cases, query, filter]);

  const stats = [
    {
      label: "Total cases",
      value: cases.length,
      icon: FolderOpen,
      tone: "bg-brand-50 text-brand-600",
    },
    {
      label: "In progress",
      value: counts["active"] ?? 0,
      icon: Clock,
      tone: "bg-sky-50 text-sky-600",
    },
    {
      label: "Ready for review",
      value: counts["review"] ?? 0,
      icon: ShieldCheck,
      tone: "bg-violet-50 text-violet-600",
    },
    {
      label: "Closed",
      value: counts["closed"] ?? 0,
      icon: Check,
      tone: "bg-emerald-50 text-emerald-600",
    },
  ];

  const firstName = user?.full_name?.trim().split(/\s+/)[0] || null;

  return (
    <main className="space-y-8">
      <div className="animate-fade-up flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            {firstName ? `Welcome back, ${firstName}` : "Your cases"}
          </h1>
          <p className="mt-1.5 text-sm text-slate-500">
            Track documents, demand letters and responses in one place.
          </p>
        </div>
        <Link href="/cases/new" className="btn btn-primary">
          <Plus className="h-4 w-4" />
          New case
        </Link>
      </div>

      {error && <Alert onClose={() => setError("")}>{error}</Alert>}

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map((stat, i) => {
          const Icon = stat.icon;
          return (
            <div
              key={stat.label}
              className="card animate-fade-up flex items-center gap-4 p-5"
              style={{ animationDelay: `${i * 50}ms` }}
            >
              <span className={cn("flex h-11 w-11 shrink-0 items-center justify-center rounded-xl", stat.tone)}>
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

      <section className="card p-4 sm:p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="relative w-full lg:max-w-xs">
            <Search className="absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              className="input pl-10"
              placeholder="Search by item or company"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search cases"
            />
          </div>
          <div className="flex flex-wrap gap-1.5">
            {FILTERS.map((f) => {
              const active = filter === f.id;
              return (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setFilter(f.id)}
                  className={cn(
                    "inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition",
                    active
                      ? "bg-brand-600 text-white shadow-sm"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  )}
                >
                  {f.label}
                  <span
                    className={cn(
                      "rounded-full px-1.5 text-[10px]",
                      active ? "bg-white/20" : "bg-white text-slate-500"
                    )}
                  >
                    {counts[f.id] ?? 0}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {loading ? (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="card space-y-3 p-5">
              <Skeleton className="h-4 w-24" />
              <Skeleton className="h-6 w-40" />
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-2 w-full" />
            </div>
          ))}
        </div>
      ) : visible.length === 0 ? (
        cases.length === 0 ? (
          <EmptyState
            icon={<FolderOpen className="h-5 w-5" />}
            title="No cases yet"
            description="Create your first case. Add the item, the company and the denial reason. Then upload your receipt and denial letter."
            action={
              <Link href="/cases/new" className="btn btn-primary">
                <Plus className="h-4 w-4" />
                Create a case
              </Link>
            }
          />
        ) : (
          <EmptyState
            icon={<Search className="h-5 w-5" />}
            title="No matching cases"
            description="Try a different search word or choose another filter."
            action={
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setQuery("");
                  setFilter("all");
                }}
              >
                Clear filters
              </button>
            }
          />
        )
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {visible.map((c, i) => {
            const meta = statusMeta(c.status);
            const pct = Math.round((meta.step / (CASE_STEPS.length - 1)) * 100);
            return (
              <Link
                key={c.id}
                href={`/cases/${c.id}`}
                className="card group animate-fade-up flex flex-col p-5 transition-all duration-300 hover:-translate-y-1 hover:shadow-lift"
                style={{ animationDelay: `${i * 50}ms` }}
              >
                <div className="flex items-start justify-between gap-3">
                  <StatusBadge status={c.status} />
                  {c.item_category && (
                    <span className="truncate rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600">
                      {c.item_category}
                    </span>
                  )}
                </div>
                <h2 className="mt-3 text-lg leading-snug font-bold text-slate-900 group-hover:text-brand-700">
                  {c.item_description || "Untitled case"}
                </h2>
                <p className="mt-0.5 text-sm text-slate-500">
                  {c.company_name || "No company"}
                </p>

                <div className="mt-4 flex items-center justify-between text-sm">
                  <span className="font-semibold text-slate-900">
                    {formatAmount(c.claim_amount)}
                  </span>
                  <span className="text-xs text-slate-400">
                    {formatDate(c.created_at)}
                  </span>
                </div>

                <div className="mt-4">
                  <div className="flex items-center justify-between text-[11px] font-medium text-slate-500">
                    <span>{meta.label}</span>
                    <span>
                      Step {meta.step + 1} of {CASE_STEPS.length}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="from-brand-500 to-violet-500 h-full rounded-full bg-linear-to-r transition-all duration-500"
                      style={{ width: `${Math.max(pct, 4)}%` }}
                    />
                  </div>
                </div>

                <span className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-brand-600">
                  Open case
                  <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                </span>
              </Link>
            );
          })}
        </div>
      )}
    </main>
  );
}
