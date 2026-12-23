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
import { Alert, Badge, EmptyState, Field, Skeleton, StatusBadge, Spinner, cn } from "@/components/ui";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Clock,
  Download,
  FileCheck,
  FileText,
  Landmark,
  Mail,
  MessageSquare,
  RefreshCw,
  Send,
  Sparkles,
  UploadCloud,
} from "@/components/icons";
import { CASE_STEPS, formatAmount, formatCents, formatDate, statusMeta } from "@/lib/ui";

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

const TABS = [
  { id: "documents", label: "Documents", icon: UploadCloud },
  { id: "letter", label: "Demand letter", icon: FileText },
  { id: "courts", label: "Court forms", icon: Landmark },
  { id: "mail", label: "Certified mail", icon: Mail },
  { id: "responses", label: "Responses", icon: MessageSquare },
  { id: "efiling", label: "E-filing", icon: FileCheck },
];

const STEPPER = ["Draft", "Documents", "Review", "Signed", "Sent", "Response", "Closed"];

function docStatus(doc: CaseDetail["documents"][number]) {
  if (doc.is_processed) return { tone: "success" as const, label: "Processed" };
  if (doc.processing_error) return { tone: "danger" as const, label: "Error" };
  return { tone: "warn" as const, label: "Processing" };
}

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const caseId = params?.id;

  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("documents");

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
      const [l, c, cf, a, pm, mb, rs] = await Promise.all([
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
    const artifactId =
      artifactType === "DEMAND_LETTER"
        ? letter?.id
        : courtForms.find((f) => f.download_url)?.id;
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

  if (error && !detail)
    return (
      <div className="mx-auto max-w-lg space-y-4 pt-10">
        <Alert>{error}</Alert>
        <Link href="/dashboard" className="btn btn-secondary">
          <ArrowLeft className="h-4 w-4" />
          Back to cases
        </Link>
      </div>
    );

  if (!detail)
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-56" />
        <div className="card space-y-4 p-6">
          <Skeleton className="h-5 w-40" />
          <Skeleton className="h-4 w-64" />
          <Skeleton className="h-2 w-full" />
        </div>
        <Skeleton className="h-11 w-full" />
        <div className="card space-y-3 p-6">
          <Skeleton className="h-4 w-32" />
          <Skeleton className="h-16 w-full" />
        </div>
      </div>
    );

  const meta = statusMeta(detail.status);
  const step = Math.min(Math.max(meta.step, 0), STEPPER.length - 1);
  const transitions = NEXT_TRANSITIONS[detail.status] || [];

  return (
    <main className="space-y-6">
      <div className="animate-fade-up">
        <Link
          href="/dashboard"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-slate-800"
        >
          <ArrowLeft className="h-4 w-4" />
          All cases
        </Link>
      </div>

      {error && <Alert onClose={() => setError("")}>{error}</Alert>}
      {info && (
        <Alert tone="success" onClose={() => setInfo("")}>
          {info}
        </Alert>
      )}

      {/* Case header */}
      <section className="card animate-fade-up overflow-hidden">
        <div className="p-5 sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
                  {detail.item_description || "Untitled case"}
                </h1>
                <StatusBadge status={detail.status} />
              </div>
              <p className="mt-1.5 text-sm text-slate-500">
                {detail.company_name || "No company"}
                {detail.item_category ? ` · ${detail.item_category}` : ""}
                {detail.zip_code ? ` · ZIP ${detail.zip_code}` : ""}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => load()}
                disabled={busy}
              >
                <RefreshCw className={cn("h-3.5 w-3.5", busy && "animate-spin")} />
                Refresh
              </button>
              <button
                className="btn btn-primary btn-sm"
                disabled={busy}
                onClick={startNegotiation}
              >
                <MessageSquare className="h-3.5 w-3.5" />
                Start negotiation
              </button>
              <Link
                href={`/cases/${detail.id}/negotiation`}
                className="btn btn-secondary btn-sm"
              >
                Open negotiation
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>

          <div className="mt-5 grid gap-3 rounded-xl border border-slate-100 bg-slate-50/70 p-4 text-sm sm:grid-cols-3">
            <div>
              <p className="text-xs font-medium text-slate-400">Claim amount</p>
              <p className="mt-0.5 text-lg font-bold text-slate-900">
                {formatAmount(detail.claim_amount)}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-400">Denial reason</p>
              <p className="mt-0.5 text-slate-700">{detail.denial_reason || "—"}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-slate-400">Created</p>
              <p className="mt-0.5 text-slate-700">{formatDate(detail.created_at)}</p>
            </div>
          </div>

          {/* Stepper */}
          <div className="mt-6">
            <div className="flex items-start">
              {STEPPER.map((label, i) => {
                const done = i < step;
                const current = i === step;
                return (
                  <div key={label} className="flex flex-1 flex-col items-center gap-1.5">
                    <div className="flex w-full items-center">
                      <span
                        className={cn(
                          "h-1 flex-1 rounded-full",
                          i === 0 ? "bg-transparent" : done || current ? "bg-brand-500" : "bg-slate-200"
                        )}
                      />
                      <span
                        className={cn(
                          "flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-bold transition",
                          done
                            ? "bg-brand-600 text-white"
                            : current
                              ? "bg-brand-100 text-brand-700 ring-brand-500 ring-2"
                              : "bg-slate-100 text-slate-400"
                        )}
                      >
                        {done ? <Check className="h-3 w-3" /> : i + 1}
                      </span>
                      <span
                        className={cn(
                          "h-1 flex-1 rounded-full",
                          i === STEPPER.length - 1
                            ? "bg-transparent"
                            : done
                              ? "bg-brand-500"
                              : "bg-slate-200"
                        )}
                      />
                    </div>
                    <span
                      className={cn(
                        "text-center text-[10px] leading-tight font-medium sm:text-[11px]",
                        current
                          ? "text-brand-700"
                          : done
                            ? "text-slate-600"
                            : "text-slate-400"
                      )}
                    >
                      {label}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {transitions.length > 0 && (
            <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
              <span className="mr-1 text-xs font-semibold tracking-wide text-slate-400 uppercase">
                Move status
              </span>
              {transitions.map((s) => (
                <button
                  key={s}
                  className="btn btn-secondary btn-sm"
                  disabled={busy}
                  onClick={() => transition(s)}
                >
                  {statusMeta(s).label}
                </button>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Tabs */}
      <div className="card animate-fade-up flex gap-1 overflow-x-auto p-1.5" role="tablist">
        {TABS.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(t.id)}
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
      </div>

      {/* Documents */}
      {tab === "documents" && (
        <div className="animate-fade-in space-y-6">
          <section className="card p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <FileText className="h-4 w-4" />
              </span>
              Uploaded documents
            </h2>
            {detail.documents.length === 0 ? (
              <div className="mt-5">
                <EmptyState
                  icon={<UploadCloud className="h-5 w-5" />}
                  title="No documents yet"
                  description="Upload one receipt and one denial letter. Letter generation needs both processed."
                />
              </div>
            ) : (
              <ul className="mt-5 space-y-2.5">
                {detail.documents.map((doc) => {
                  const st = docStatus(doc);
                  return (
                    <li
                      key={doc.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-4 py-3"
                    >
                      <div className="flex min-w-0 items-center gap-3">
                        <span className="bg-brand-50 text-brand-600 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg">
                          <FileText className="h-4 w-4" />
                        </span>
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-slate-900">
                            {doc.file_name || "Document"}
                          </p>
                          <p className="text-xs text-slate-500">
                            {doc.document_type === "RECEIPT"
                              ? "Receipt"
                              : doc.document_type === "DENIAL_LETTER"
                                ? "Denial letter"
                                : doc.document_type}
                            {doc.processing_error ? ` · ${doc.processing_error}` : ""}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={st.tone} dot>
                          {st.label}
                        </Badge>
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() =>
                            downloadFile(
                              `/api/v1/cases/${detail.id}/documents/${doc.id}/download`,
                              doc.file_name || "document"
                            ).catch((e) => setError(e.message))
                          }
                        >
                          <Download className="h-3.5 w-3.5" />
                          Download
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <section className="card p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <UploadCloud className="h-4 w-4" />
              </span>
              Add a document
            </h2>
            <div className="mt-5 grid gap-4 sm:grid-cols-[200px_1fr_auto] sm:items-end">
              <Field label="Document type" htmlFor="doc_type">
                <select
                  id="doc_type"
                  className="input"
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                >
                  <option value="RECEIPT">Receipt</option>
                  <option value="DENIAL_LETTER">Denial letter</option>
                </select>
              </Field>
              <Field label="File" htmlFor="doc_file">
                <input
                  id="doc_file"
                  type="file"
                  className="input cursor-pointer p-1.5 text-sm file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100"
                  onChange={(e) => setDocFile(e.target.files?.[0] || null)}
                />
              </Field>
              <button
                className="btn btn-primary"
                disabled={!docFile || busy}
                onClick={uploadDocument}
              >
                {busy ? <Spinner /> : <UploadCloud className="h-4 w-4" />}
                Upload
              </button>
            </div>
            <p className="mt-3 text-xs text-slate-500">
              Upload one receipt and one denial letter. Letter generation needs
              both processed. SSNs and card numbers are redacted after text
              extraction.
            </p>
          </section>
        </div>
      )}

      {/* Demand letter */}
      {tab === "letter" && (
        <div className="animate-fade-in space-y-6">
          <section className="card p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <Sparkles className="h-4 w-4" />
              </span>
              Generate a demand letter
            </h2>
            <div className="mt-5 flex flex-wrap items-end gap-3">
              <Field label="Tone" htmlFor="tone" className="w-full sm:w-52">
                <select
                  id="tone"
                  className="input"
                  value={tone}
                  onChange={(e) => setTone(e.target.value)}
                >
                  <option value="firm">Firm</option>
                  <option value="professional">Professional</option>
                  <option value="conciliatory">Conciliatory</option>
                </select>
              </Field>
              <button
                className="btn btn-primary"
                disabled={busy}
                onClick={generateLetter}
              >
                {busy ? <Spinner /> : <Sparkles className="h-4 w-4" />}
                Generate letter
              </button>
            </div>
            <p className="mt-3 text-xs text-slate-500">
              A letter is a draft for your review. It is not legal advice. The
              case must be ready for review and both documents must be processed.
            </p>
          </section>

          {letter ? (
            <section className="card p-5 sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-base font-semibold text-slate-900">
                    Demand letter v{letter.version}
                  </h3>
                  <Badge tone={letter.citation_verified ? "success" : "warn"} dot>
                    {letter.citation_verified ? "Citations verified" : "Citations unchecked"}
                  </Badge>
                  {letter.has_disclaimer && (
                    <Badge tone="neutral">Disclaimer included</Badge>
                  )}
                </div>
                <button
                  className="btn btn-primary btn-sm"
                  onClick={() =>
                    downloadFile(
                      `/api/v1/cases/${detail.id}/generated-letter/pdf`,
                      `demand-letter-v${letter.version}.pdf`
                    ).catch((e) => setError(e.message))
                  }
                >
                  <Download className="h-3.5 w-3.5" />
                  Download PDF
                </button>
              </div>
              <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
                <span>Model: {letter.model_used || "—"}</span>
                <span className="inline-flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  {formatDate(letter.created_at)}
                </span>
              </div>
              <pre className="mt-4 max-h-96 overflow-auto rounded-xl border border-slate-100 bg-slate-50 p-5 font-serif text-sm leading-7 whitespace-pre-wrap text-slate-800">
                {letter.letter_text}
              </pre>
            </section>
          ) : (
            <EmptyState
              icon={<FileText className="h-5 w-5" />}
              title="No letter generated yet"
              description="Generate your first draft above. It appears here with citation checks and a PDF download."
            />
          )}
        </div>
      )}

      {/* Court forms */}
      {tab === "courts" && (
        <div className="animate-fade-in space-y-6">
          <section className="card p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <Landmark className="h-4 w-4" />
              </span>
              Eligible courts
            </h2>
            {courts.length === 0 ? (
              <div className="mt-5">
                <EmptyState
                  icon={<Landmark className="h-5 w-5" />}
                  title="No eligible courts for this case yet"
                  description="Add your ZIP code and claim amount to the case. Courts are picked by ZIP, county and amount."
                />
              </div>
            ) : (
              <div className="mt-5 space-y-3">
                {courts.map((court) => (
                  <div
                    key={`${court.state}-${court.court_name}-${court.county}`}
                    className="rounded-xl border border-slate-200/80 p-4"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-semibold text-slate-900">
                        {court.court_name}
                      </h3>
                      <Badge tone="info">{court.state}</Badge>
                      {court.county && <Badge tone="neutral">{court.county}</Badge>}
                    </div>
                    {court.notes && (
                      <p className="mt-1 text-xs text-slate-500">{court.notes}</p>
                    )}
                    <div className="mt-3 space-y-2">
                      {court.forms.map((form) => {
                        const checked = selectedForms.includes(form.id);
                        return (
                          <label
                            key={form.id}
                            className={cn(
                              "flex cursor-pointer items-center gap-3 rounded-lg border px-3.5 py-2.5 text-sm transition",
                              checked
                                ? "border-brand-200 bg-brand-50/60"
                                : "border-slate-100 bg-slate-50/60 hover:border-slate-200"
                            )}
                          >
                            <input
                              type="checkbox"
                              className="accent-brand-600 h-4 w-4 cursor-pointer"
                              checked={checked}
                              onChange={(e) =>
                                setSelectedForms((prev) =>
                                  e.target.checked
                                    ? [...prev, form.id]
                                    : prev.filter((id) => id !== form.id)
                                )
                              }
                            />
                            <span className="font-medium text-slate-800">{form.title}</span>
                            <span className="ml-auto text-xs text-slate-400">
                              {form.form_type}
                            </span>
                          </label>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            )}
            <button
              className="btn btn-primary mt-5"
              disabled={selectedForms.length === 0 || busy}
              onClick={generateCourtForms}
            >
              {busy ? <Spinner /> : <FileCheck className="h-4 w-4" />}
              Generate selected forms ({selectedForms.length})
            </button>
          </section>

          <section className="card p-5 sm:p-6">
            <h3 className="text-base font-semibold text-slate-900">Generated forms</h3>
            {courtForms.length === 0 ? (
              <div className="mt-4">
                <EmptyState
                  icon={<FileCheck className="h-5 w-5" />}
                  title="No generated forms yet"
                  description="Pick the forms you need above and generate them. Demo templates are not official court documents."
                />
              </div>
            ) : (
              <ul className="mt-4 space-y-2.5">
                {courtForms.map((form) => (
                  <li
                    key={form.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-4 py-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-slate-500">
                          Form {form.id.slice(0, 8)}
                        </span>
                        <Badge
                          tone={
                            form.status === "READY"
                              ? "success"
                              : form.status === "NEEDS_REVIEW"
                                ? "warn"
                                : form.status === "FAILED"
                                  ? "danger"
                                  : "info"
                          }
                          dot
                        >
                          {form.status}
                        </Badge>
                      </div>
                      {form.error && (
                        <p className="mt-1 text-xs text-rose-600">{form.error}</p>
                      )}
                      {form.warnings.length > 0 && (
                        <p className="mt-1 text-xs text-amber-700">
                          Warnings: {form.warnings.join("; ")}
                        </p>
                      )}
                    </div>
                    {form.download_url && (
                      <button
                        className="btn btn-secondary btn-sm"
                        onClick={() =>
                          downloadFile(
                            form.download_url as string,
                            `court-form-${form.id}.pdf`
                          ).catch((e) => setError(e.message))
                        }
                      >
                        <Download className="h-3.5 w-3.5" />
                        Download
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      {/* Certified mail */}
      {tab === "mail" && (
        <div className="animate-fade-in space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="card p-5 sm:p-6">
              <h2 className="section-title">
                <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                  <Mail className="h-4 w-4" />
                </span>
                Your addresses
              </h2>
              {addresses.length === 0 ? (
                <p className="mt-4 rounded-xl border border-dashed border-slate-200 bg-slate-50/60 px-4 py-5 text-center text-sm text-slate-500">
                  No addresses saved yet.
                </p>
              ) : (
                <ul className="mt-4 space-y-2">
                  {addresses.map((a) => (
                    <li
                      key={a.id}
                      className="rounded-xl border border-slate-100 bg-slate-50/60 px-4 py-3 text-sm"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={a.kind === "RETURN" ? "brand" : "info"}>
                          {a.kind === "RETURN" ? "Return" : "Recipient"}
                        </Badge>
                        <span className="font-semibold text-slate-900">{a.name}</span>
                        <Badge
                          tone={a.verification_status === "VERIFIED" ? "success" : "warn"}
                          dot
                        >
                          {a.verification_status}
                        </Badge>
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        {a.line1}, {a.city}, {a.state} {a.zip_code}
                      </p>
                    </li>
                  ))}
                </ul>
              )}

              <div className="mt-5 rounded-xl border border-slate-200/80 p-4">
                <h3 className="text-sm font-semibold text-slate-900">Add an address</h3>
                <div className="mt-3 space-y-3">
                  <Field label="Address kind" htmlFor="addr_kind">
                    <select
                      id="addr_kind"
                      className="input"
                      value={addr.kind}
                      onChange={(e) => setAddr({ ...addr, kind: e.target.value })}
                    >
                      <option value="RECIPIENT">Recipient (company)</option>
                      <option value="RETURN">Return (you)</option>
                    </select>
                  </Field>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Field label="Full name" htmlFor="addr_name">
                      <input
                        id="addr_name"
                        className="input"
                        placeholder="Full name"
                        value={addr.name}
                        onChange={(e) => setAddr({ ...addr, name: e.target.value })}
                      />
                    </Field>
                    <Field label="Street address" htmlFor="addr_line1">
                      <input
                        id="addr_line1"
                        className="input"
                        placeholder="Street address"
                        value={addr.line1}
                        onChange={(e) => setAddr({ ...addr, line1: e.target.value })}
                      />
                    </Field>
                    <Field label="City" htmlFor="addr_city">
                      <input
                        id="addr_city"
                        className="input"
                        placeholder="City"
                        value={addr.city}
                        onChange={(e) => setAddr({ ...addr, city: e.target.value })}
                      />
                    </Field>
                    <div className="grid grid-cols-2 gap-3">
                      <Field label="State" htmlFor="addr_state">
                        <input
                          id="addr_state"
                          className="input"
                          placeholder="CA"
                          value={addr.state}
                          onChange={(e) => setAddr({ ...addr, state: e.target.value })}
                        />
                      </Field>
                      <Field label="ZIP" htmlFor="addr_zip">
                        <input
                          id="addr_zip"
                          className="input"
                          placeholder="90012"
                          value={addr.zip_code}
                          onChange={(e) => setAddr({ ...addr, zip_code: e.target.value })}
                        />
                      </Field>
                    </div>
                  </div>
                  <button
                    className="btn btn-secondary w-full"
                    disabled={
                      busy ||
                      !addr.name ||
                      !addr.line1 ||
                      !addr.city ||
                      !addr.state ||
                      !addr.zip_code
                    }
                    onClick={addAddress}
                  >
                    <Check className="h-4 w-4" />
                    Verify and save address
                  </button>
                </div>
              </div>
            </section>

            <section className="card p-5 sm:p-6">
              <h2 className="section-title">
                <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                  <Send className="h-4 w-4" />
                </span>
                Quote and send
              </h2>
              <div className="mt-5 space-y-4">
                <div className="flex flex-wrap items-end gap-3">
                  <Field label="Document to mail" htmlFor="artifact_type" className="min-w-40 flex-1">
                    <select
                      id="artifact_type"
                      className="input"
                      value={artifactType}
                      onChange={(e) => setArtifactType(e.target.value)}
                    >
                      <option value="DEMAND_LETTER">Demand letter</option>
                      <option value="COURT_FORM">Court form</option>
                    </select>
                  </Field>
                  <button
                    className="btn btn-secondary"
                    disabled={busy}
                    onClick={createQuote}
                  >
                    Get quote
                  </button>
                </div>

                {quote && (
                  <div className="from-brand-50 to-violet-50 animate-pop rounded-xl border border-brand-100 bg-linear-to-br p-4">
                    <div className="flex items-baseline justify-between">
                      <span className="text-xs font-semibold tracking-wide text-brand-700 uppercase">
                        Total price
                      </span>
                      <span className="text-2xl font-bold text-slate-900">
                        {formatCents(quote.total_cents)}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {quote.page_count} page(s) · provider {formatCents(quote.provider_cost_cents)} ·
                      service fee {formatCents(quote.service_fee_cents)} · expires{" "}
                      {formatDate(quote.expires_at)}
                    </p>
                  </div>
                )}

                <Field label="Recipient address" htmlFor="recipient">
                  <select
                    id="recipient"
                    className="input"
                    value={recipientId}
                    onChange={(e) => setRecipientId(e.target.value)}
                  >
                    <option value="">Select...</option>
                    {addresses.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name} — {a.line1}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Return address" htmlFor="return_addr">
                  <select
                    id="return_addr"
                    className="input"
                    value={returnId}
                    onChange={(e) => setReturnId(e.target.value)}
                  >
                    <option value="">Select...</option>
                    {addresses.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name} — {a.line1}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Card" htmlFor="card">
                  <select
                    id="card"
                    className="input"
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
                </Field>
                <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 text-sm text-slate-600 transition hover:border-slate-300">
                  <input
                    type="checkbox"
                    className="accent-brand-600 mt-0.5 h-4 w-4 shrink-0 cursor-pointer"
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                  />
                  <span>
                    I confirm the addresses, price and consent to send physical
                    certified mail.
                  </span>
                </label>
                <button
                  className="btn btn-primary w-full"
                  disabled={busy || !quote || !consent || addresses.length === 0}
                  onClick={requestMail}
                >
                  {busy ? <Spinner /> : <Send className="h-4 w-4" />}
                  Send certified mail
                </button>
              </div>
            </section>
          </div>

          {batches.length > 0 && (
            <section className="card p-5 sm:p-6">
              <h3 className="text-base font-semibold text-slate-900">Mail batches</h3>
              <div className="mt-4 space-y-2.5">
                {batches.map((b) => (
                  <div
                    key={b.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-4 py-3 text-sm"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="neutral">{b.artifact_type}</Badge>
                      <Badge
                        tone={
                          b.status === "DELIVERED" || b.status === "SENT"
                            ? "success"
                            : b.status === "FAILED" || b.status === "RETURNED"
                              ? "danger"
                              : "info"
                        }
                        dot
                      >
                        {b.status}
                      </Badge>
                      <Badge tone="neutral">Payment: {b.payment_status}</Badge>
                    </div>
                    <div className="text-right text-xs text-slate-500">
                      <p className="font-semibold text-slate-900">
                        {formatCents(b.cost_cents)}
                      </p>
                      {b.tracking_number && <p>Tracking {b.tracking_number}</p>}
                      {b.error && <p className="text-rose-600">{b.error}</p>}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}

      {/* Company responses */}
      {tab === "responses" && (
        <div className="animate-fade-in space-y-6">
          <section className="card p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <MessageSquare className="h-4 w-4" />
              </span>
              Company responses
            </h2>
            <div className="mt-5 grid gap-4 sm:grid-cols-[1fr_auto] sm:items-end">
              <Field label="Reply from the company" htmlFor="response_file">
                <input
                  id="response_file"
                  type="file"
                  className="input cursor-pointer p-1.5 text-sm file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100"
                  onChange={(e) => setResponseFile(e.target.files?.[0] || null)}
                />
              </Field>
              <button
                className="btn btn-primary"
                disabled={!responseFile || busy}
                onClick={uploadResponse}
              >
                {busy ? <Spinner /> : <UploadCloud className="h-4 w-4" />}
                Upload response
              </button>
            </div>
            <p className="mt-3 text-xs text-slate-500">
              Analysis runs in the background. Drafts are never sent
              automatically; an admin must review them.
            </p>

            {responses.length === 0 ? (
              <div className="mt-5">
                <EmptyState
                  icon={<MessageSquare className="h-5 w-5" />}
                  title="No company responses yet"
                  description="When the company replies, upload their letter here. We classify the reply and draft a counter-response."
                />
              </div>
            ) : (
              <ul className="mt-5 space-y-2.5">
                {responses.map((r) => (
                  <li
                    key={r.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-4 py-3"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-slate-500">
                        Response {r.id.slice(0, 8)}
                      </span>
                      <Badge
                        tone={r.status === "ANALYZED" ? "success" : r.status === "FAILED" ? "danger" : "info"}
                        dot
                      >
                        {r.status}
                      </Badge>
                      {r.error && <span className="text-xs text-rose-600">{r.error}</span>}
                    </div>
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() => loadStrategy(r.id)}
                    >
                      View strategy
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {analysis && (
            <section className="card animate-pop p-5 sm:p-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h3 className="text-base font-semibold text-slate-900">
                  Response analysis
                </h3>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="brand">{analysis.classification}</Badge>
                  <Badge tone={analysis.review_status === "APPROVED" ? "success" : "warn"} dot>
                    {analysis.review_status}
                  </Badge>
                </div>
              </div>
              <div className="mt-4">
                <div className="flex items-center justify-between text-xs text-slate-500">
                  <span>Confidence</span>
                  <span className="font-semibold text-slate-700">
                    {Math.round(analysis.confidence * 100)}%
                  </span>
                </div>
                <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="from-brand-500 to-violet-500 h-full rounded-full bg-linear-to-r"
                    style={{ width: `${Math.min(100, Math.round(analysis.confidence * 100))}%` }}
                  />
                </div>
              </div>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <div className="rounded-xl border border-slate-100 bg-slate-50/60 p-4">
                  <p className="text-xs font-semibold tracking-wide text-slate-400 uppercase">
                    Summary
                  </p>
                  <p className="mt-1.5 text-sm leading-6 text-slate-700">
                    {analysis.summary}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-100 bg-slate-50/60 p-4">
                  <p className="text-xs font-semibold tracking-wide text-slate-400 uppercase">
                    Recommended strategy
                  </p>
                  <p className="mt-1.5 text-sm leading-6 text-slate-700">
                    {analysis.recommended_strategy}
                  </p>
                </div>
              </div>
              {analysis.counter_letter_draft && (
                <div className="mt-4">
                  <p className="text-xs font-semibold tracking-wide text-slate-400 uppercase">
                    Counter-response draft
                  </p>
                  <pre className="mt-2 max-h-72 overflow-auto rounded-xl border border-slate-100 bg-slate-50 p-5 font-serif text-sm leading-7 whitespace-pre-wrap text-slate-800">
                    {analysis.counter_letter_draft}
                  </pre>
                </div>
              )}
            </section>
          )}
        </div>
      )}

      {/* E-filing */}
      {tab === "efiling" && (
        <div className="animate-fade-in space-y-6">
          <section className="card p-5 sm:p-6">
            <h2 className="section-title">
              <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
                <FileCheck className="h-4 w-4" />
              </span>
              Court e-filing
            </h2>
            <p className="mt-1.5 text-sm text-slate-500">
              Validate the case first, then submit. The stub provider is used
              unless a live e-filing provider is configured.
            </p>
            <button
              className="btn btn-primary mt-5"
              disabled={busy}
              onClick={efileValidate}
            >
              {busy ? <Spinner /> : <FileCheck className="h-4 w-4" />}
              Validate case for e-filing
            </button>
          </section>

          {submissions.length === 0 ? (
            <EmptyState
              icon={<FileCheck className="h-5 w-5" />}
              title="No submissions yet"
              description="Run validation to see whether your filing package is complete."
            />
          ) : (
            <section className="card p-5 sm:p-6">
              <h3 className="text-base font-semibold text-slate-900">Submissions</h3>
              <div className="mt-4 space-y-2.5">
                {submissions.map((s) => (
                  <div
                    key={s.id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/60 px-4 py-3"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge
                        tone={
                          s.status === "SUBMITTED" || s.status === "ACCEPTED"
                            ? "success"
                            : s.status === "REJECTED" || s.status === "FAILED"
                              ? "danger"
                              : "info"
                        }
                        dot
                      >
                        {s.status}
                      </Badge>
                      <Badge tone={s.pdfa_compliant ? "success" : "warn"}>
                        PDF/A: {s.pdfa_compliant ? "compliant" : "not compliant"}
                      </Badge>
                      {s.tracking_number && (
                        <span className="text-xs text-slate-500">
                          Tracking {s.tracking_number}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      {s.error && <span className="text-xs text-rose-600">{s.error}</span>}
                      {s.status === "VALIDATED" && (
                        <button
                          className="btn btn-primary btn-sm"
                          disabled={busy}
                          onClick={() => efileSubmit(s.id)}
                        >
                          <Send className="h-3.5 w-3.5" />
                          Submit
                        </button>
                      )}
                      {s.tracking_number && (
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => efileStatus(s)}
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                          Refresh status
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </main>
  );
}
