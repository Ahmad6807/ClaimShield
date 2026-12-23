"use client";
import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api, downloadFile, requireAuth } from "@/lib/api";
import type {
  Address,
  CaseDetail,
  CompanyResponse,
  EFilingSubmission,
  EligibleCourt,
  GeneratedCourtForm,
  GeneratedLetter,
  MailBatch,
  MailQuote,
  ResponseAnalysis,
  SavedCard,
} from "@/lib/types";

const NEXT_TRANSITIONS: Record<string, string[]> = {
  READY_FOR_REVIEW: ["SIGNED", "CLOSED"],
  SIGNED: ["SENT", "CLOSED"],
  SENT: ["AWAITING_RESPONSE", "ESCALATED", "RESPONSE_RECEIVED", "CLOSED"],
  AWAITING_RESPONSE: ["ESCALATED", "RESPONSE_RECEIVED", "CLOSED"],
  ESCALATED: ["AWAITING_RESPONSE", "RESPONSE_RECEIVED", "CLOSED"],
  RESPONSE_RECEIVED: ["SETTLED", "ESCALATED", "AWAITING_RESPONSE", "CLOSED"],
  SETTLED: ["CLOSED"],
  DRAFT: ["CLOSED"],
  PROCESSING_DOCS: ["CLOSED"],
};

function money(cents: number) {
  return `$${(cents / 100).toFixed(2)}`;
}

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const caseId = params?.id;

  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);

  // Documents
  const [docType, setDocType] = useState("RECEIPT");
  const [docFile, setDocFile] = useState<File | null>(null);

  // Demand letter
  const [letter, setLetter] = useState<GeneratedLetter | null>(null);
  const [tone, setTone] = useState("firm");

  // Court forms
  const [courts, setCourts] = useState<EligibleCourt[]>([]);
  const [courtForms, setCourtForms] = useState<GeneratedCourtForm[]>([]);
  const [selectedForms, setSelectedForms] = useState<string[]>([]);

  // Mail
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [cards, setCards] = useState<SavedCard[]>([]);
  const [batches, setBatches] = useState<MailBatch[]>([]);
  const [quote, setQuote] = useState<MailQuote | null>(null);
  const [artifactType, setArtifactType] = useState("DEMAND_LETTER");
  const [recipientId, setRecipientId] = useState("");
  const [returnId, setReturnId] = useState("");
  const [cardId, setCardId] = useState("");
  const [consent, setConsent] = useState(false);
  const [addr, setAddr] = useState({
    kind: "RECIPIENT",
    name: "",
    line1: "",
    city: "",
    state: "",
    zip_code: "",
  });

  // Company responses
  const [responses, setResponses] = useState<CompanyResponse[]>([]);
  const [responseFile, setResponseFile] = useState<File | null>(null);
  const [analysis, setAnalysis] = useState<ResponseAnalysis | null>(null);

  // E-filing
  const [submissions, setSubmissions] = useState<EFilingSubmission[]>([]);

  const load = useCallback(async () => {
    if (!caseId || !requireAuth()) return;
    try {
      const d = await api<CaseDetail>(`/api/v1/cases/${caseId}`);
      setDetail(d);
      const [
        l,
        c,
        cf,
        a,
        pm,
        mb,
        rs,
      ] = await Promise.all([
        api<GeneratedLetter>(`/api/v1/cases/${caseId}/generated-letter`).catch(() => null),
        api<EligibleCourt[]>(`/api/v2/cases/${caseId}/eligible-courts`).catch(() => []),
        api<GeneratedCourtForm[]>(`/api/v2/cases/${caseId}/court-forms`).catch(() => []),
        api<Address[]>("/api/v2/addresses").catch(() => []),
        api<SavedCard[]>("/api/v3/payments/payment-methods").catch(() => []),
        api<MailBatch[]>(`/api/v2/cases/${caseId}/mail`).catch(() => []),
        api<CompanyResponse[]>(`/api/v2/cases/${caseId}/responses`).catch(() => []),
      ]);
      setLetter(l);
      setCourts(c || []);
      setCourtForms(cf || []);
      setAddresses(a || []);
      setCards(pm || []);
      setBatches(mb || []);
      setResponses(rs || []);
    } catch (e: any) {
      setError(e.message);
    }
  }, [caseId]);

  useEffect(() => {
    load();
  }, [load]);

  async function run(fn: () => Promise<void>, doneMessage: string) {
    setBusy(true);
    setError("");
    setInfo("");
    try {
      await fn();
      setInfo(doneMessage);
      await load();
    } catch (e: any) {
      setError(e.message || "Request failed");
    } finally {
      setBusy(false);
    }
  }

  async function uploadDocument() {
    if (!caseId || !docFile) return;
    await run(async () => {
      const form = new FormData();
      form.append("document_type", docType);
      form.append("file", docFile);
      await api(`/api/v1/cases/${caseId}/documents`, { method: "POST", body: form });
    }, "Document uploaded. Processing may take a few seconds; refresh to check status.");
  }

  async function generateLetter() {
    if (!caseId) return;
    await run(async () => {
      await api(`/api/v1/cases/${caseId}/generate-letter`, {
        method: "POST",
        body: JSON.stringify({ tone }),
      });
    }, "Letter generation queued. Refresh in a few seconds.");
  }

  async function generateCourtForms() {
    if (!caseId || selectedForms.length === 0) return;
    await run(async () => {
      await api(`/api/v2/cases/${caseId}/generate-court-forms`, {
        method: "POST",
        body: JSON.stringify({ court_form_ids: selectedForms }),
      });
    }, "Court form generation queued.");
  }

  async function addAddress() {
    await run(async () => {
      await api("/api/v2/addresses", {
        method: "POST",
        body: JSON.stringify({ ...addr, is_default: true }),
      });
    }, "Address verified and saved.");
  }

  async function createQuote() {
    if (!caseId) return;
    const artifactId = artifactType === "DEMAND_LETTER" ? letter?.id : courtForms.find((f) => f.download_url)?.id;
    if (!artifactId) {
      setError("Choose a generated letter or court form first.");
      return;
    }
    await run(async () => {
      const q = await api<MailQuote>(`/api/v2/cases/${caseId}/mail/quote`, {
        method: "POST",
        body: JSON.stringify({ artifact_type: artifactType, artifact_id: artifactId }),
      });
      setQuote(q);
    }, "Quote created.");
  }

  async function requestMail() {
    if (!caseId || !quote) return;
    await run(async () => {
      await api(`/api/v2/cases/${caseId}/mail`, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          quote_id: quote.id,
          payment_method_id: cardId || cards[0]?.id,
          recipient_address_id: recipientId || addresses[0]?.id,
          return_address_id: returnId || addresses[0]?.id,
          certified: true,
          consent,
        }),
      });
    }, "Certified mail requested.");
  }

  async function uploadResponse() {
    if (!caseId || !responseFile) return;
    await run(async () => {
      const form = new FormData();
      form.append("file", responseFile);
      await api(`/api/v2/cases/${caseId}/responses`, { method: "POST", body: form });
    }, "Company response uploaded. Analysis runs in the background.");
  }

  async function loadStrategy(responseId: string) {
    setError("");
    try {
      const a = await api<ResponseAnalysis>(
        `/api/v2/cases/${caseId}/responses/${responseId}/strategy`
      );
      setAnalysis(a);
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function efileValidate() {
    if (!caseId) return;
    await run(async () => {
      const sub = await api<EFilingSubmission>(`/api/v4/cases/${caseId}/efile/validate`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setSubmissions((prev) => [sub, ...prev]);
    }, "Case validated for e-filing.");
  }

  async function efileSubmit(submissionId: string) {
    if (!caseId) return;
    await run(async () => {
      const sub = await api<EFilingSubmission>(`/api/v4/cases/${caseId}/efile/submit`, {
        method: "POST",
        body: JSON.stringify({ submission_id: submissionId }),
      });
      setSubmissions((prev) => prev.map((s) => (s.id === sub.id ? sub : s)));
    }, "Submission sent.");
  }

  async function efileStatus(submission: EFilingSubmission) {
    if (!caseId) return;
    try {
      const updated = await api<EFilingSubmission>(
        `/api/v4/cases/${caseId}/efile/${submission.id}/status`
      );
      setSubmissions((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
    } catch (e: any) {
      setError(e.message);
    }
  }

  async function transition(status: string) {
    if (!caseId) return;
    await run(async () => {
      await api(`/api/v1/cases/${caseId}/transition`, {
        method: "POST",
        body: JSON.stringify({ status }),
      });
    }, `Case moved to ${status}.`);
  }

  async function startNegotiation() {
    if (!caseId) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/v4/cases/${caseId}/negotiation/start`, { method: "POST" });
      router.push(`/cases/${caseId}/negotiation`);
    } catch (e: any) {
      setError(e.message);
      setBusy(false);
    }
  }

  if (error && !detail) return <p className="text-red-600">{error}</p>;
  if (!detail) return <p>Loading...</p>;

  return (
    <main className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">{detail.item_description}</h1>
        <button className="rounded border px-3 py-1 text-sm" onClick={() => load()} disabled={busy}>
          Refresh
        </button>
      </div>
      {error && <p className="rounded border border-red-300 bg-red-50 p-2 text-sm text-red-700">{error}</p>}
      {info && <p className="rounded border border-green-300 bg-green-50 p-2 text-sm text-green-700">{info}</p>}

      <section className="rounded border bg-white p-4 text-sm">
        <div className="grid grid-cols-2 gap-2">
          <div><span className="font-semibold">Company:</span> {detail.company_name}</div>
          <div><span className="font-semibold">Status:</span> {detail.status}</div>
          <div><span className="font-semibold">Claim amount:</span> {detail.claim_amount}</div>
          <div><span className="font-semibold">Denial reason:</span> {detail.denial_reason}</div>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {(NEXT_TRANSITIONS[detail.status] || []).map((s) => (
            <button
              key={s}
              className="rounded border px-3 py-1"
              disabled={busy}
              onClick={() => transition(s)}
            >
              Move to {s}
            </button>
          ))}
          <button
            className="rounded bg-indigo-600 px-3 py-1 text-white"
            disabled={busy}
            onClick={startNegotiation}
          >
            Start negotiation
          </button>
          <Link
            className="rounded border px-3 py-1"
            href={`/cases/${detail.id}/negotiation`}
          >
            Open negotiation
          </Link>
        </div>
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Documents</h2>
        <ul className="mb-3 space-y-1 text-sm">
          {detail.documents.map((doc) => (
            <li key={doc.id} className="flex items-center justify-between gap-2 rounded border p-2">
              <span>
                {doc.document_type} — {doc.file_name || "file"} —{" "}
                {doc.is_processed ? "processed" : doc.processing_error ? `error: ${doc.processing_error}` : "processing"}
              </span>
              <button
                className="text-blue-600"
                onClick={() =>
                  downloadFile(
                    `/api/v1/cases/${detail.id}/documents/${doc.id}/download`,
                    doc.file_name || "document"
                  ).catch((e) => setError(e.message))
                }
              >
                Download
              </button>
            </li>
          ))}
          {detail.documents.length === 0 && <li className="text-gray-500">No documents yet.</li>}
        </ul>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <select className="rounded border p-1" value={docType} onChange={(e) => setDocType(e.target.value)}>
            <option value="RECEIPT">Receipt</option>
            <option value="DENIAL_LETTER">Denial letter</option>
          </select>
          <input type="file" onChange={(e) => setDocFile(e.target.files?.[0] || null)} />
          <button
            className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
            disabled={!docFile || busy}
            onClick={uploadDocument}
          >
            Upload
          </button>
        </div>
        <p className="mt-2 text-xs text-gray-500">
          Upload one receipt and one denial letter. Letter generation needs both processed.
        </p>
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Demand letter</h2>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <select className="rounded border p-1" value={tone} onChange={(e) => setTone(e.target.value)}>
            <option value="firm">Firm</option>
            <option value="professional">Professional</option>
            <option value="conciliatory">Conciliatory</option>
          </select>
          <button
            className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
            disabled={busy}
            onClick={generateLetter}
          >
            Generate letter
          </button>
          {letter && (
            <button
              className="rounded border px-3 py-1"
              onClick={() =>
                downloadFile(
                  `/api/v1/cases/${detail.id}/generated-letter/pdf`,
                  `demand-letter-v${letter.version}.pdf`
                ).catch((e) => setError(e.message))
              }
            >
              Download PDF (v{letter.version})
            </button>
          )}
        </div>
        {letter ? (
          <div className="mt-3">
            <p className="text-xs text-gray-500">
              Model: {letter.model_used} — citations verified: {String(letter.citation_verified)}
            </p>
            <pre className="mt-2 max-h-64 overflow-auto rounded border bg-gray-50 p-3 text-xs whitespace-pre-wrap">
              {letter.letter_text}
            </pre>
          </div>
        ) : (
          <p className="mt-2 text-sm text-gray-500">No letter generated yet.</p>
        )}
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Court forms</h2>
        {courts.length === 0 && <p className="text-sm text-gray-500">No eligible courts for this case yet.</p>}
        {courts.map((court) => (
          <div key={`${court.state}-${court.court_name}-${court.county}`} className="mb-2 rounded border p-2 text-sm">
            <div className="font-semibold">
              {court.court_name} ({court.state}) {court.county ? `— ${court.county}` : ""}
            </div>
            {court.notes && <div className="text-xs text-gray-500">{court.notes}</div>}
            <div className="mt-1 space-y-1">
              {court.forms.map((form) => (
                <label key={form.id} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={selectedForms.includes(form.id)}
                    onChange={(e) =>
                      setSelectedForms((prev) =>
                        e.target.checked ? [...prev, form.id] : prev.filter((id) => id !== form.id)
                      )
                    }
                  />
                  {form.title} ({form.form_type})
                </label>
              ))}
            </div>
          </div>
        ))}
        <button
          className="mt-2 rounded bg-blue-600 px-3 py-1 text-sm text-white disabled:opacity-50"
          disabled={selectedForms.length === 0 || busy}
          onClick={generateCourtForms}
        >
          Generate selected forms
        </button>
        <ul className="mt-3 space-y-1 text-sm">
          {courtForms.map((form) => (
            <li key={form.id} className="flex items-center justify-between gap-2 rounded border p-2">
              <span>
                Form {form.id.slice(0, 8)} — {form.status}
                {form.error ? ` — ${form.error}` : ""}
                {form.warnings.length > 0 ? ` — warnings: ${form.warnings.join("; ")}` : ""}
              </span>
              {form.download_url && (
                <button
                  className="text-blue-600"
                  onClick={() =>
                    downloadFile(form.download_url as string, `court-form-${form.id}.pdf`).catch((e) =>
                      setError(e.message)
                    )
                  }
                >
                  Download
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Certified mail</h2>
        <div className="grid gap-3 text-sm md:grid-cols-2">
          <div>
            <h3 className="font-semibold">Your addresses</h3>
            <ul className="mt-1 space-y-1">
              {addresses.map((a) => (
                <li key={a.id} className="rounded border p-2">
                  {a.kind}: {a.name}, {a.line1}, {a.city}, {a.state} {a.zip_code} ({a.verification_status})
                </li>
              ))}
              {addresses.length === 0 && <li className="text-gray-500">No addresses saved.</li>}
            </ul>
            <div className="mt-2 space-y-1">
              <select
                className="w-full rounded border p-1"
                value={addr.kind}
                onChange={(e) => setAddr({ ...addr, kind: e.target.value })}
              >
                <option value="RECIPIENT">Recipient (company)</option>
                <option value="RETURN">Return (you)</option>
              </select>
              {(["name", "line1", "city", "state", "zip_code"] as const).map((key) => (
                <input
                  key={key}
                  className="w-full rounded border p-1"
                  placeholder={key}
                  value={addr[key]}
                  onChange={(e) => setAddr({ ...addr, [key]: e.target.value })}
                />
              ))}
              <button
                className="rounded border px-3 py-1 disabled:opacity-50"
                disabled={busy || !addr.name || !addr.line1 || !addr.city || !addr.state || !addr.zip_code}
                onClick={addAddress}
              >
                Verify and save address
              </button>
            </div>
          </div>
          <div>
            <h3 className="font-semibold">Quote and send</h3>
            <div className="mt-1 space-y-1">
              <select
                className="w-full rounded border p-1"
                value={artifactType}
                onChange={(e) => setArtifactType(e.target.value)}
              >
                <option value="DEMAND_LETTER">Demand letter</option>
                <option value="COURT_FORM">Court form</option>
              </select>
              <button
                className="rounded border px-3 py-1 disabled:opacity-50"
                disabled={busy}
                onClick={createQuote}
              >
                Get quote
              </button>
              {quote && (
                <p className="text-xs">
                  Quote: {money(quote.total_cents)} for {quote.page_count} page(s), expires {quote.expires_at}
                </p>
              )}
            </div>
            <div className="mt-2 space-y-1">
              <label className="block">Recipient address</label>
              <select
                className="w-full rounded border p-1"
                value={recipientId}
                onChange={(e) => setRecipientId(e.target.value)}
              >
                <option value="">Select...</option>
                {addresses.map((a) => (
                  <option key={a.id} value={a.id}>{a.name} — {a.line1}</option>
                ))}
              </select>
              <label className="block">Return address</label>
              <select
                className="w-full rounded border p-1"
                value={returnId}
                onChange={(e) => setReturnId(e.target.value)}
              >
                <option value="">Select...</option>
                {addresses.map((a) => (
                  <option key={a.id} value={a.id}>{a.name} — {a.line1}</option>
                ))}
              </select>
              <label className="block">Card</label>
              <select
                className="w-full rounded border p-1"
                value={cardId}
                onChange={(e) => setCardId(e.target.value)}
              >
                <option value="">Default card</option>
                {cards.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.brand || "card"} ending {c.last4 || "????"}
                  </option>
                ))}
              </select>
              <label className="flex items-start gap-2 text-xs">
                <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                <span>I confirm the addresses, price and consent to send physical certified mail.</span>
              </label>
              <button
                className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
                disabled={busy || !quote || !consent || addresses.length === 0}
                onClick={requestMail}
              >
                Send certified mail
              </button>
            </div>
          </div>
        </div>
        <ul className="mt-3 space-y-1 text-sm">
          {batches.map((b) => (
            <li key={b.id} className="rounded border p-2">
              {b.artifact_type} — {b.status} — payment {b.payment_status} — {money(b.cost_cents)}
              {b.tracking_number ? ` — tracking ${b.tracking_number}` : ""}
              {b.error ? ` — ${b.error}` : ""}
            </li>
          ))}
        </ul>
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Company responses</h2>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <input type="file" onChange={(e) => setResponseFile(e.target.files?.[0] || null)} />
          <button
            className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
            disabled={!responseFile || busy}
            onClick={uploadResponse}
          >
            Upload response
          </button>
        </div>
        <ul className="mt-3 space-y-1 text-sm">
          {responses.map((r) => (
            <li key={r.id} className="flex items-center justify-between rounded border p-2">
              <span>
                Response {r.id.slice(0, 8)} — {r.status}
                {r.error ? ` — ${r.error}` : ""}
              </span>
              <button className="text-blue-600" onClick={() => loadStrategy(r.id)}>
                View strategy
              </button>
            </li>
          ))}
        </ul>
        {analysis && (
          <div className="mt-3 rounded border bg-gray-50 p-3 text-sm">
            <div><span className="font-semibold">Classification:</span> {analysis.classification} ({Math.round(analysis.confidence * 100)}%)</div>
            <div><span className="font-semibold">Summary:</span> {analysis.summary}</div>
            <div><span className="font-semibold">Strategy:</span> {analysis.recommended_strategy}</div>
            <div><span className="font-semibold">Review:</span> {analysis.review_status}</div>
            {analysis.counter_letter_draft && (
              <pre className="mt-2 whitespace-pre-wrap text-xs">{analysis.counter_letter_draft}</pre>
            )}
          </div>
        )}
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">E-filing</h2>
        <button
          className="rounded bg-blue-600 px-3 py-1 text-sm text-white disabled:opacity-50"
          disabled={busy}
          onClick={efileValidate}
        >
          Validate case for e-filing
        </button>
        <ul className="mt-3 space-y-1 text-sm">
          {submissions.map((s) => (
            <li key={s.id} className="rounded border p-2">
              {s.status} — PDF/A: {String(s.pdfa_compliant)}
              {s.tracking_number ? ` — tracking ${s.tracking_number}` : ""}
              {s.error ? ` — ${s.error}` : ""}
              <div className="mt-1 flex gap-2">
                {s.status === "VALIDATED" && (
                  <button
                    className="rounded border px-2 py-0.5 text-xs"
                    disabled={busy}
                    onClick={() => efileSubmit(s.id)}
                  >
                    Submit
                  </button>
                )}
                {s.tracking_number && (
                  <button
                    className="rounded border px-2 py-0.5 text-xs"
                    onClick={() => efileStatus(s)}
                  >
                    Refresh status
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
        {submissions.length === 0 && (
          <p className="mt-2 text-xs text-gray-500">
            Validate first, then submit. The stub provider is used unless a live e-filing provider is configured.
          </p>
        )}
      </section>
    </main>
  );
}
