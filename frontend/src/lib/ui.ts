export type Tone = "neutral" | "info" | "brand" | "success" | "warn" | "danger";

export interface StatusInfo {
  label: string;
  tone: Tone;
  step: number;
}

export const STATUS_META: Record<string, StatusInfo> = {
  DRAFT: { label: "Draft", tone: "neutral", step: 0 },
  PROCESSING_DOCS: { label: "Processing docs", tone: "info", step: 1 },
  READY_FOR_REVIEW: { label: "Ready for review", tone: "brand", step: 2 },
  SIGNED: { label: "Signed", tone: "success", step: 3 },
  SENT: { label: "Sent", tone: "info", step: 4 },
  AWAITING_RESPONSE: { label: "Awaiting response", tone: "warn", step: 5 },
  ESCALATED: { label: "Escalated", tone: "danger", step: 5 },
  RESPONSE_RECEIVED: { label: "Response received", tone: "brand", step: 5 },
  SETTLED: { label: "Settled", tone: "success", step: 6 },
  CLOSED: { label: "Closed", tone: "neutral", step: 6 },
};

export const CASE_STEPS = [
  "Draft",
  "Documents",
  "Review",
  "Signed",
  "Sent",
  "Response",
  "Closed",
];

export function statusMeta(status: string): StatusInfo {
  return STATUS_META[status] ?? { label: status, tone: "neutral", step: 0 };
}

export function formatCents(cents: number | null | undefined): string {
  if (cents === null || cents === undefined || Number.isNaN(Number(cents))) return "—";
  return `$${(Number(cents) / 100).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatAmount(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = Number(value);
  if (Number.isNaN(num)) return String(value);
  return `$${num.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}
