"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import type { CaseDetail } from "@/lib/types";

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!params?.id) return;
    api<CaseDetail>(`/api/v1/cases/${params.id}`)
      .then(setDetail)
      .catch((e) => setError(e.message));
  }, [params?.id]);

  if (error) return <p className="text-red-600">{error}</p>;
  if (!detail) return <p>Loading...</p>;

  return (
    <main className="space-y-4">
      <h1 className="text-2xl font-bold">{detail.item_description}</h1>
      <div className="rounded border p-3 space-y-1 text-sm">
        <div>
          <span className="font-semibold">Company:</span> {detail.company_name}
        </div>
        <div>
          <span className="font-semibold">Status:</span> {detail.status}
        </div>
        <div>
          <span className="font-semibold">Claim amount:</span> {detail.claim_amount}
        </div>
        <div>
          <span className="font-semibold">Denial reason:</span> {detail.denial_reason}
        </div>
      </div>
      <div className="flex gap-2">
        <a
          className="rounded bg-blue-600 px-3 py-1 text-white"
          href={`/api/v4/cases/${detail.id}/negotiation/start`}
        >
          Start negotiation
        </a>
      </div>
    </main>
  );
}