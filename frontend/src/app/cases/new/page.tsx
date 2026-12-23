"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, requireAuth } from "@/lib/api";
import { Alert, Field, Spinner } from "@/components/ui";
import { ArrowLeft, FileText, Info, ShieldCheck, UploadCloud } from "@/components/icons";
import { cn } from "@/components/ui";

const CATEGORIES = [
  "Appliances",
  "Electronics",
  "Furniture",
  "Vehicles",
  "Tools",
  "Clothing",
  "Other",
];

export default function NewCasePage() {
  const router = useRouter();
  const [form, setForm] = useState({
    item_description: "",
    company_name: "",
    item_category: "",
    claim_amount: "",
    denial_reason: "",
    zip_code: "",
  });
  const [uplAck, setUplAck] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const created = await api<{ id: string }>("/api/v1/cases", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          claim_amount: form.claim_amount ? Number(form.claim_amount) : null,
        }),
      });
      router.push(`/cases/${created.id}`);
    } catch (err: any) {
      setError(err.message || "Failed to create case");
      setBusy(false);
    }
  }

  function field(key: string) {
    return (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setForm((f) => ({ ...f, [key]: e.target.value }));
  }

  return (
    <main className="mx-auto max-w-5xl space-y-6">
      <div className="animate-fade-up">
        <Link
          href="/dashboard"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-slate-800"
        >
          <ArrowLeft className="h-4 w-4" />
          All cases
        </Link>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
          New claim case
        </h1>
        <p className="mt-1.5 text-sm text-slate-500">
          Tell us about the item and the denial. You can upload documents on the
          next screen.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          if (!requireAuth()) return;
          submit(e);
        }}
        className="grid gap-6 lg:grid-cols-3"
      >
        <div className="space-y-6 lg:col-span-2">
          {error && <Alert onClose={() => setError("")}>{error}</Alert>}

          <section className="card animate-fade-up p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <FileText className="h-4 w-4" />
              </span>
              The item
            </h2>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <Field
                label="What item was denied?"
                htmlFor="item_description"
                className="sm:col-span-2"
              >
                <input
                  id="item_description"
                  className="input"
                  placeholder="e.g. Refrigerator"
                  value={form.item_description}
                  onChange={field("item_description")}
                  required
                />
              </Field>
              <Field label="Category" htmlFor="item_category">
                <select
                  id="item_category"
                  className="input"
                  value={form.item_category}
                  onChange={field("item_category")}
                >
                  <option value="">Choose a category</option>
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="ZIP code" htmlFor="zip_code" hint="Used to find eligible small-claims courts.">
                <input
                  id="zip_code"
                  className="input"
                  placeholder="e.g. 90012"
                  inputMode="numeric"
                  value={form.zip_code}
                  onChange={field("zip_code")}
                />
              </Field>
            </div>
          </section>

          <section className="card animate-fade-up p-5 sm:p-6" style={{ animationDelay: "60ms" }}>
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <ShieldCheck className="h-4 w-4" />
              </span>
              The company and the claim
            </h2>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <Field label="Company name" htmlFor="company_name">
                <input
                  id="company_name"
                  className="input"
                  placeholder="e.g. Acme Appliances"
                  value={form.company_name}
                  onChange={field("company_name")}
                  required
                />
              </Field>
              <Field label="Claim amount (USD)" htmlFor="claim_amount">
                <div className="relative">
                  <span className="absolute top-1/2 left-3.5 -translate-y-1/2 text-sm text-slate-400">
                    $
                  </span>
                  <input
                    id="claim_amount"
                    className="input pl-7"
                    placeholder="e.g. 1899.00"
                    inputMode="decimal"
                    value={form.claim_amount}
                    onChange={field("claim_amount")}
                  />
                </div>
              </Field>
              <Field
                label="Denial reason"
                htmlFor="denial_reason"
                className="sm:col-span-2"
                hint="Copy the reason from the company's letter, if it is written there."
              >
                <textarea
                  id="denial_reason"
                  className="input min-h-28 resize-y"
                  placeholder="e.g. Warranty expired"
                  value={form.denial_reason}
                  onChange={field("denial_reason")}
                />
              </Field>
            </div>
          </section>
        </div>

        <aside className="space-y-6">
          <section className="card animate-fade-up p-5" style={{ animationDelay: "120ms" }}>
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <UploadCloud className="h-4 w-4" />
              </span>
              Next step
            </h2>
            <ul className="mt-4 space-y-3 text-sm text-slate-600">
              {[
                "Create the case.",
                "Upload the receipt and the denial letter.",
                "Wait for text extraction and redaction.",
                "Generate and review your demand letter.",
              ].map((step, i) => (
                <li key={step} className="flex items-start gap-3">
                  <span className="bg-brand-50 text-brand-700 mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[10px] font-bold">
                    {i + 1}
                  </span>
                  {step}
                </li>
              ))}
            </ul>
          </section>

          <section className="card animate-fade-up p-5" style={{ animationDelay: "180ms" }}>
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <Info className="h-4 w-4" />
              </span>
              Before you continue
            </h2>
            <label
              htmlFor="upl"
              className={cn(
                "mt-4 flex cursor-pointer items-start gap-3 rounded-xl border p-3.5 text-sm transition",
                uplAck
                  ? "border-brand-200 bg-brand-50/60 text-slate-700"
                  : "border-slate-200 bg-slate-50/70 text-slate-600 hover:border-slate-300"
              )}
            >
              <input
                id="upl"
                type="checkbox"
                className="accent-brand-600 mt-0.5 h-4 w-4 shrink-0 cursor-pointer"
                checked={uplAck}
                onChange={(e) => setUplAck(e.target.checked)}
              />
              <span>
                I understand ClaimShield AI is an automated document assistant,
                not a law firm, and does not provide legal advice.
              </span>
            </label>
            <div className="mt-4 flex flex-col gap-2">
              <button
                className="btn btn-primary w-full"
                type="submit"
                disabled={!uplAck || busy}
              >
                {busy && <Spinner />}
                {busy ? "Creating case..." : "Create case"}
              </button>
              <Link href="/dashboard" className="btn btn-ghost w-full">
                Cancel
              </Link>
            </div>
          </section>
        </aside>
      </form>
    </main>
  );
}
