"use client";
import { useCallback, useEffect, useState } from "react";
import { api, requireAuth } from "@/lib/api";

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

export default function AdminPage() {
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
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
    setError("");
    setInfo("");
    try {
      await fn();
      setInfo(message);
    } catch (e: any) {
      setError(e.message);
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
    <main className="space-y-6">
      <h1 className="text-2xl font-bold">Admin Portal</h1>
      <p className="text-sm text-gray-600">Internal tools. Requires an admin account.</p>
      {error && <p className="rounded border border-red-300 bg-red-50 p-2 text-sm text-red-700">{error}</p>}
      {info && <p className="rounded border border-green-300 bg-green-50 p-2 text-sm text-green-700">{info}</p>}

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Operations</h2>
        <div className="flex flex-wrap gap-2 text-sm">
          <button
            className="rounded border px-3 py-1"
            onClick={() =>
              act(
                () => api("/api/v2/admin/analytics/refresh", { method: "POST" }),
                "Analytics refresh queued."
              )
            }
          >
            Refresh analytics
          </button>
          <button
            className="rounded border px-3 py-1"
            onClick={() =>
              act(
                () => api("/api/v3/admin/analytics/materialized-views/refresh", { method: "POST" }),
                "Materialized-view refresh queued."
              )
            }
          >
            Refresh materialized views
          </button>
          <button className="rounded border px-3 py-1" onClick={() => load()}>
            Reload lists
          </button>
        </div>
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Court-form templates</h2>
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b">
              <th className="py-1 pr-3">Court</th>
              <th className="py-1 pr-3">Type</th>
              <th className="py-1 pr-3">Title</th>
              <th className="py-1 pr-3">Active</th>
            </tr>
          </thead>
          <tbody>
            {templates.map((t) => (
              <tr key={t.id} className="border-b">
                <td className="py-1 pr-3">{t.court_name} ({t.state})</td>
                <td className="py-1 pr-3">{t.form_type}</td>
                <td className="py-1 pr-3">{t.title}</td>
                <td className="py-1 pr-3">{String(t.is_active)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {templates.length === 0 && <p className="mt-2 text-sm text-gray-500">No templates found.</p>}
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Class-action leads</h2>
        <ul className="mb-3 space-y-1 text-sm">
          {leads.map((lead) => (
            <li key={lead.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-2">
              <span>
                {lead.id.slice(0, 8)} — {lead.status} — {lead.total_estimated_users} users —{" "}
                {lead.estimated_damages_cents} cents — fee {lead.referral_fee_pending_cents}
              </span>
              <span className="flex gap-2">
                <button className="rounded border px-2 py-0.5 text-xs" onClick={() => leadAction(lead.id, "opt-in")}>
                  Send opt-in
                </button>
                <button className="rounded border px-2 py-0.5 text-xs" onClick={() => leadAction(lead.id, "transfer")}>
                  Transfer
                </button>
              </span>
            </li>
          ))}
          {leads.length === 0 && <li className="text-gray-500">No leads yet.</li>}
        </ul>
        <div className="flex flex-wrap items-end gap-2 text-sm">
          <label className="block">
            <span className="block text-xs">Estimated users</span>
            <input
              className="rounded border p-1"
              value={leadForm.total_estimated_users}
              onChange={(e) => setLeadForm({ ...leadForm, total_estimated_users: e.target.value })}
            />
          </label>
          <label className="block">
            <span className="block text-xs">Estimated damages (cents)</span>
            <input
              className="rounded border p-1"
              value={leadForm.estimated_damages_cents}
              onChange={(e) => setLeadForm({ ...leadForm, estimated_damages_cents: e.target.value })}
            />
          </label>
          <label className="block flex-1">
            <span className="block text-xs">Law-firm webhook URL (optional)</span>
            <input
              className="w-full rounded border p-1"
              placeholder="https://..."
              value={leadForm.law_firm_webhook_url}
              onChange={(e) => setLeadForm({ ...leadForm, law_firm_webhook_url: e.target.value })}
            />
          </label>
          <button className="rounded bg-blue-600 px-3 py-1 text-white" onClick={flagLead}>
            Flag lead
          </button>
        </div>
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">B2B organizations</h2>
        <div className="flex flex-wrap items-end gap-2 text-sm">
          <label className="block">
            <span className="block text-xs">Organization name</span>
            <input
              className="rounded border p-1"
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
            />
          </label>
          <label className="block">
            <span className="block text-xs">Tier</span>
            <input
              className="rounded border p-1"
              value={orgTier}
              onChange={(e) => setOrgTier(e.target.value)}
            />
          </label>
          <button
            className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
            disabled={!orgName}
            onClick={createOrg}
          >
            Create organization
          </button>
        </div>
        <div className="mt-3 grid gap-2 text-sm md:grid-cols-2">
          <label className="block">
            <span className="block text-xs">Organization ID</span>
            <input
              className="w-full rounded border p-1"
              value={orgId}
              onChange={(e) => setOrgId(e.target.value)}
            />
          </label>
          <label className="block">
            <span className="block text-xs">API key</span>
            <input
              className="w-full rounded border p-1"
              value={orgKey}
              onChange={(e) => setOrgKey(e.target.value)}
            />
          </label>
        </div>
        <button
          className="mt-2 rounded border px-3 py-1 text-sm disabled:opacity-50"
          disabled={!orgId || !orgKey}
          onClick={loadB2bCases}
        >
          Load organization cases
        </button>
        <ul className="mt-2 space-y-1 text-sm">
          {b2bCases.map((c) => (
            <li key={c.id} className="rounded border p-2">
              {c.item_description || "Untitled"} — {c.company_name} — {c.status}
            </li>
          ))}
        </ul>
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Review a response analysis</h2>
        <div className="grid gap-2 text-sm md:grid-cols-2">
          <input
            className="rounded border p-1"
            placeholder="Response ID"
            value={review.response_id}
            onChange={(e) => setReview({ ...review, response_id: e.target.value })}
          />
          <input
            className="rounded border p-1"
            placeholder="Analysis ID"
            value={review.analysis_id}
            onChange={(e) => setReview({ ...review, analysis_id: e.target.value })}
          />
          <select
            className="rounded border p-1"
            value={review.status}
            onChange={(e) => setReview({ ...review, status: e.target.value })}
          >
            <option value="APPROVED">Approve</option>
            <option value="REJECTED">Reject</option>
          </select>
          <input
            className="rounded border p-1"
            placeholder="Note (optional)"
            value={review.note}
            onChange={(e) => setReview({ ...review, note: e.target.value })}
          />
        </div>
        <button
          className="mt-2 rounded bg-blue-600 px-3 py-1 text-sm text-white disabled:opacity-50"
          disabled={!review.response_id || !review.analysis_id}
          onClick={reviewAnalysis}
        >
          Save review
        </button>
      </section>
    </main>
  );
}
