"use client";

import { useCallback, useEffect, useState } from "react";
import { api, requireAuth } from "@/lib/api";
import { Alert, Badge, EmptyState, Field, Spinner, cn } from "@/components/ui";
import {
  Building2,
  Check,
  Copy,
  FileText,
  Inbox,
  Landmark,
  Layers,
  RefreshCw,
  Send,
  Settings,
  Users,
} from "@/components/icons";

interface CourtFormTemplate {
  id: string;
  state: string;
  county: string | null;
  court_name: string;
  form_type: string;
  title: string;
  is_active: boolean;
}

interface Lead {
  id: string;
  status: string;
  total_estimated_users: number;
  estimated_damages_cents: number;
  referral_fee_pending_cents: number;
  created_at: string;
}

const TABS = [
  { id: "operations", label: "Operations", icon: Settings },
  { id: "templates", label: "Court forms", icon: Landmark },
  { id: "leads", label: "Class-action leads", icon: Users },
  { id: "b2b", label: "B2B organizations", icon: Building2 },
  { id: "review", label: "Response review", icon: FileText },
];

function leadTone(status: string): "neutral" | "info" | "success" | "warn" | "danger" | "brand" {
  switch (status.toUpperCase()) {
    case "NEW":
    case "FLAGGED":
      return "warn";
    case "OPT_IN_SENT":
      return "info";
    case "TRANSFERRED":
      return "success";
    default:
      return "neutral";
  }
}

function cents(value: number) {
  return `$${(Number(value || 0) / 100).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export default function AdminPage() {
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("operations");
  const [templates, setTemplates] = useState<CourtFormTemplate[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);

  // Flag lead form
  const [leadForm, setLeadForm] = useState({
    total_estimated_users: "50",
    estimated_damages_cents: "0",
    law_firm_webhook_url: "",
  });

  // B2B
  const [orgName, setOrgName] = useState("");
  const [orgTier, setOrgTier] = useState("free");
  const [orgKey, setOrgKey] = useState("");
  const [orgId, setOrgId] = useState("");
  const [b2bCases, setB2bCases] = useState<any[]>([]);
  const [copied, setCopied] = useState(false);

  // Response review
  const [review, setReview] = useState({
    response_id: "",
    analysis_id: "",
    status: "APPROVED",
    note: "",
  });

  const load = useCallback(async () => {
    if (!requireAuth()) return;
    setError("");
    try {
      const [forms, leadRows] = await Promise.all([
        api<CourtFormTemplate[]>("/api/v2/admin/court-forms").catch(() => []),
        api<Lead[]>("/api/v4/class-actions/leads").catch(() => []),
      ]);
      setTemplates(forms || []);
      setLeads(leadRows || []);
    } catch (e: any) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function act(fn: () => Promise<void>, message: string) {
    setBusy(true);
    setError("");
    setInfo("");
    try {
      await fn();
      setInfo(message);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function flagLead() {
    await act(async () => {
      await api("/api/v4/class-actions/leads", {
        method: "POST",
        body: JSON.stringify({
          total_estimated_users: Number(leadForm.total_estimated_users),
          estimated_damages_cents: Number(leadForm.estimated_damages_cents),
          law_firm_webhook_url: leadForm.law_firm_webhook_url || null,
        }),
      });
      await load();
    }, "Lead flagged.");
  }

  async function leadAction(leadId: string, action: "opt-in" | "transfer") {
    await act(async () => {
      await api(`/api/v4/class-actions/leads/${leadId}/${action}`, { method: "POST" });
      await load();
    }, `Lead ${action} completed.`);
  }

  async function createOrg() {
    await act(async () => {
      const res = await api<{ organization: { id: string }; api_key: string }>(
        "/api/v4/b2b/organizations",
        {
          method: "POST",
          body: JSON.stringify({ name: orgName, billing_tier: orgTier }),
        }
      );
      setOrgKey(res.api_key);
      setOrgId(res.organization.id);
    }, "Organization created. Copy the API key now; it is shown once.");
  }

  async function loadB2bCases() {
    await act(async () => {
      const rows = await api<any[]>("/api/v4/b2b/cases", {
        headers: { "X-Organization-ID": orgId, "X-API-Key": orgKey },
      });
      setB2bCases(rows || []);
    }, "B2B cases loaded.");
  }

  async function copyKey() {
    try {
      await navigator.clipboard.writeText(orgKey);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setError("Could not copy. Select the key and copy it by hand.");
    }
  }

  async function reviewAnalysis() {
    await act(async () => {
      await api(
        `/api/v2/admin/responses/${review.response_id}/analyses/${review.analysis_id}/review`,
        {
          method: "POST",
          body: JSON.stringify({ status: review.status, note: review.note || null }),
        }
      );
    }, "Review saved.");
  }

  return (
    <main className="space-y-8">
      <div className="animate-fade-up flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Admin portal
          </h1>
          <p className="mt-1.5 text-sm text-slate-500">
            Internal tools. Requires an admin account.
          </p>
        </div>
        <button className="btn btn-secondary" onClick={() => load()} disabled={busy}>
          <RefreshCw className={cn("h-4 w-4", busy && "animate-spin")} />
          Reload lists
        </button>
      </div>

      {error && <Alert onClose={() => setError("")}>{error}</Alert>}
      {info && (
        <Alert tone="success" onClose={() => setInfo("")}>
          {info}
        </Alert>
      )}

      <nav
        className="card animate-fade-up flex gap-1 overflow-x-auto p-1.5"
        aria-label="Admin sections"
      >
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              aria-current={active ? "page" : undefined}
              className={cn(
                "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-xl px-3.5 py-2 text-sm font-semibold transition",
                active
                  ? "bg-brand-600 text-white shadow-sm"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              )}
            >
              <Icon className="h-4 w-4" />
              {t.label}
            </button>
          );
        })}
      </nav>

      {tab === "operations" && (
        <section className="card animate-fade-in p-5 sm:p-6">
          <h2 className="section-title">
            <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
              <Layers className="h-4 w-4" />
            </span>
            Operations
          </h2>
          <p className="mt-1.5 text-sm text-slate-500">
            Queue a refresh for the analytics tables and views.
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <button
              className="btn btn-primary"
              disabled={busy}
              onClick={() =>
                act(
                  () => api("/api/v2/admin/analytics/refresh", { method: "POST" }),
                  "Analytics refresh queued."
                )
              }
            >
              <RefreshCw className="h-4 w-4" />
              Refresh analytics
            </button>
            <button
              className="btn btn-secondary"
              disabled={busy}
              onClick={() =>
                act(
                  () => api("/api/v3/admin/analytics/materialized-views/refresh", { method: "POST" }),
                  "Materialized-view refresh queued."
                )
              }
            >
              <Layers className="h-4 w-4" />
              Refresh materialized views
            </button>
          </div>
        </section>
      )}

      {tab === "templates" && (
        <section className="card animate-fade-in p-5 sm:p-6">
          <h2 className="section-title">
            <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
              <Landmark className="h-4 w-4" />
            </span>
            Court-form templates
          </h2>
          {templates.length === 0 ? (
            <div className="mt-5">
              <EmptyState
                icon={<Landmark className="h-5 w-5" />}
                title="No templates found"
                description="Templates appear here after an admin uploads them. Check that your account has the admin role."
              />
            </div>
          ) : (
            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[600px] text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs tracking-wide text-slate-500 uppercase">
                    <th className="py-2.5 pr-4 font-semibold">Court</th>
                    <th className="py-2.5 pr-4 font-semibold">Type</th>
                    <th className="py-2.5 pr-4 font-semibold">Title</th>
                    <th className="py-2.5 pr-4 font-semibold">Active</th>
                  </tr>
                </thead>
                <tbody>
                  {templates.map((t) => (
                    <tr
                      key={t.id}
                      className="border-b border-slate-100 transition last:border-0 hover:bg-slate-50/80"
                    >
                      <td className="py-3 pr-4 font-medium text-slate-900">
                        {t.court_name} ({t.state})
                      </td>
                      <td className="py-3 pr-4 text-slate-600">{t.form_type}</td>
                      <td className="py-3 pr-4 text-slate-600">{t.title}</td>
                      <td className="py-3 pr-4">
                        <Badge tone={t.is_active ? "success" : "neutral"} dot>
                          {t.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {tab === "leads" && (
        <section className="animate-fade-in space-y-6">
          <div className="card p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <Users className="h-4 w-4" />
              </span>
              Class-action leads
            </h2>
            <div className="mt-5 space-y-2.5">
              {leads.map((lead) => (
                <div
                  key={lead.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/60 p-4"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-500">
                        {lead.id.slice(0, 8)}
                      </span>
                      <Badge tone={leadTone(lead.status)} dot>
                        {lead.status}
                      </Badge>
                    </div>
                    <p className="mt-1.5 text-sm text-slate-600">
                      {lead.total_estimated_users} users · damages{" "}
                      {cents(lead.estimated_damages_cents)} · pending fee{" "}
                      {cents(lead.referral_fee_pending_cents)}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      className="btn btn-secondary btn-sm"
                      disabled={busy}
                      onClick={() => leadAction(lead.id, "opt-in")}
                    >
                      <Send className="h-3.5 w-3.5" />
                      Send opt-in
                    </button>
                    <button
                      className="btn btn-primary btn-sm"
                      disabled={busy}
                      onClick={() => leadAction(lead.id, "transfer")}
                    >
                      Transfer
                    </button>
                  </div>
                </div>
              ))}
              {leads.length === 0 && (
                <EmptyState
                  icon={<Inbox className="h-5 w-5" />}
                  title="No leads yet"
                  description="Flag a lead below to start a review."
                />
              )}
            </div>
          </div>

          <div className="card p-5 sm:p-6">
            <h3 className="text-base font-semibold text-slate-900">Flag a new lead</h3>
            <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4 lg:items-end">
              <Field label="Estimated users" htmlFor="lead_users">
                <input
                  id="lead_users"
                  className="input"
                  value={leadForm.total_estimated_users}
                  onChange={(e) =>
                    setLeadForm({ ...leadForm, total_estimated_users: e.target.value })
                  }
                />
              </Field>
              <Field label="Estimated damages (cents)" htmlFor="lead_damages">
                <input
                  id="lead_damages"
                  className="input"
                  value={leadForm.estimated_damages_cents}
                  onChange={(e) =>
                    setLeadForm({ ...leadForm, estimated_damages_cents: e.target.value })
                  }
                />
              </Field>
              <Field
                label="Law-firm webhook URL"
                htmlFor="lead_url"
                hint="Optional. Must be a public http(s) URL."
                className="sm:col-span-2"
              >
                <input
                  id="lead_url"
                  className="input"
                  placeholder="https://..."
                  value={leadForm.law_firm_webhook_url}
                  onChange={(e) =>
                    setLeadForm({ ...leadForm, law_firm_webhook_url: e.target.value })
                  }
                />
              </Field>
              <button className="btn btn-primary lg:col-span-4 lg:w-fit" disabled={busy} onClick={flagLead}>
                {busy && <Spinner />}
                Flag lead
              </button>
            </div>
          </div>
        </section>
      )}

      {tab === "b2b" && (
        <section className="animate-fade-in space-y-6">
          <div className="card p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <Building2 className="h-4 w-4" />
              </span>
              B2B organizations
            </h2>
            <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_180px_auto] lg:items-end">
              <Field label="Organization name" htmlFor="org_name">
                <input
                  id="org_name"
                  className="input"
                  placeholder="e.g. Consumer Rights LLP"
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                />
              </Field>
              <Field label="Tier" htmlFor="org_tier">
                <select
                  id="org_tier"
                  className="input"
                  value={orgTier}
                  onChange={(e) => setOrgTier(e.target.value)}
                >
                  <option value="free">Free</option>
                  <option value="pro">Pro</option>
                  <option value="enterprise">Enterprise</option>
                </select>
              </Field>
              <button
                className="btn btn-primary"
                disabled={!orgName || busy}
                onClick={createOrg}
              >
                Create organization
              </button>
            </div>

            <div className="mt-6 grid gap-4 sm:grid-cols-2">
              <Field label="Organization ID" htmlFor="org_id">
                <input
                  id="org_id"
                  className="input font-mono text-xs"
                  value={orgId}
                  onChange={(e) => setOrgId(e.target.value)}
                />
              </Field>
              <Field label="API key" htmlFor="org_key" hint="Shown once after you create an organization.">
                <div className="relative">
                  <input
                    id="org_key"
                    className="input pr-11 font-mono text-xs"
                    value={orgKey}
                    onChange={(e) => setOrgKey(e.target.value)}
                  />
                  {orgKey && (
                    <button
                      type="button"
                      onClick={copyKey}
                      aria-label="Copy API key"
                      className="absolute top-1/2 right-2.5 -translate-y-1/2 cursor-pointer rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                    >
                      {copied ? (
                        <Check className="text-emerald-500 h-4 w-4" />
                      ) : (
                        <Copy className="h-4 w-4" />
                      )}
                    </button>
                  )}
                </div>
              </Field>
            </div>
            <button
              className="btn btn-secondary mt-4"
              disabled={!orgId || !orgKey || busy}
              onClick={loadB2bCases}
            >
              Load organization cases
            </button>
          </div>

          {b2bCases.length > 0 && (
            <div className="card p-5 sm:p-6">
              <h3 className="text-base font-semibold text-slate-900">Organization cases</h3>
              <div className="mt-4 space-y-2">
                {b2bCases.map((c) => (
                  <div
                    key={c.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50/60 px-4 py-3 text-sm"
                  >
                    <span className="font-medium text-slate-900">
                      {c.item_description || "Untitled"}
                    </span>
                    <span className="text-slate-500">{c.company_name || "—"}</span>
                    <Badge tone="neutral">{c.status}</Badge>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {tab === "review" && (
        <section className="card animate-fade-in p-5 sm:p-6">
          <h2 className="section-title">
            <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
              <FileText className="h-4 w-4" />
            </span>
            Review a response analysis
          </h2>
          <p className="mt-1.5 text-sm text-slate-500">
            Counter-drafts stay pending until an admin records a decision here.
          </p>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <Field label="Response ID" htmlFor="response_id">
              <input
                id="response_id"
                className="input font-mono text-xs"
                placeholder="Response ID"
                value={review.response_id}
                onChange={(e) => setReview({ ...review, response_id: e.target.value })}
              />
            </Field>
            <Field label="Analysis ID" htmlFor="analysis_id">
              <input
                id="analysis_id"
                className="input font-mono text-xs"
                placeholder="Analysis ID"
                value={review.analysis_id}
                onChange={(e) => setReview({ ...review, analysis_id: e.target.value })}
              />
            </Field>
            <Field label="Decision" htmlFor="review_status">
              <select
                id="review_status"
                className="input"
                value={review.status}
                onChange={(e) => setReview({ ...review, status: e.target.value })}
              >
                <option value="APPROVED">Approve</option>
                <option value="REJECTED">Reject</option>
              </select>
            </Field>
            <Field label="Note (optional)" htmlFor="review_note">
              <input
                id="review_note"
                className="input"
                placeholder="Note (optional)"
                value={review.note}
                onChange={(e) => setReview({ ...review, note: e.target.value })}
              />
            </Field>
          </div>
          <button
            className="btn btn-primary mt-5"
            disabled={!review.response_id || !review.analysis_id || busy}
            onClick={reviewAnalysis}
          >
            {busy && <Spinner />}
            Save review
          </button>
        </section>
      )}
    </main>
  );
}
