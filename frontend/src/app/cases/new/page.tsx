"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, requireAuth } from "@/lib/api";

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

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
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
    }
  }

  function field(key: string) {
    return (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setForm((f) => ({ ...f, [key]: e.target.value }));
  }

  return (
    <main className="max-w-lg space-y-3">
      <h1 className="text-2xl font-bold">New Case</h1>
      <form
        onSubmit={(e) => {
          if (!requireAuth()) return;
          submit(e);
        }}
        className="space-y-3"
      >
        <input className="w-full rounded border p-2" placeholder="Item description" value={form.item_description} onChange={field("item_description")} />
        <input className="w-full rounded border p-2" placeholder="Company name" value={form.company_name} onChange={field("company_name")} />
        <input className="w-full rounded border p-2" placeholder="Category" value={form.item_category} onChange={field("item_category")} />
        <input className="w-full rounded border p-2" placeholder="Claim amount" value={form.claim_amount} onChange={field("claim_amount")} />
        <input className="w-full rounded border p-2" placeholder="Zip code" value={form.zip_code} onChange={field("zip_code")} />
        <textarea className="w-full rounded border p-2" placeholder="Denial reason" value={form.denial_reason} onChange={field("denial_reason")} />
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={uplAck} onChange={(e) => setUplAck(e.target.checked)} />
          <span>
            I understand ClaimShield AI is an automated document assistant, not a
            law firm, and does not provide legal advice.
          </span>
        </label>
        {error && <p className="text-red-600 text-sm">{error}</p>}
        <button
          className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
          type="submit"
          disabled={!uplAck}
        >
          Create
        </button>
      </form>
    </main>
  );
}
