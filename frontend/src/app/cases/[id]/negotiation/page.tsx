"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, requireAuth } from "@/lib/api";

interface Msg {
  id: string;
  direction: string;
  sender: string | null;
  body_text: string | null;
  requires_user_approval: boolean;
}

export default function NegotiationPage() {
  const params = useParams<{ id: string }>();
  const [messages, setMessages] = useState<Msg[]>([]);
  const [error, setError] = useState("");

  async function load() {
    if (!params?.id || !requireAuth()) return;
    try {
      const t = await api<any>(`/api/v4/cases/${params.id}/negotiation/thread`).catch(() => null);
      if (!t) {
        await api<any>(`/api/v4/cases/${params.id}/negotiation/start`, { method: "POST" });
      }
      const msgs = await api<Msg[]>(`/api/v4/cases/${params.id}/negotiation/messages`);
      setMessages(msgs);
    } catch (e: any) {
      setError(e.message);
    }
  }

  useEffect(() => {
    load();
  }, [params?.id]);

  async function approve(messageId: string) {
    try {
      await api(`/api/v4/cases/${params?.id}/negotiation/approve`, {
        method: "POST",
        body: JSON.stringify({ message_id: messageId }),
      });
      await load();
    } catch (e: any) {
      setError(e.message);
    }
  }

  return (
    <main className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Negotiation</h1>
        <Link className="text-sm text-blue-600" href={`/cases/${params?.id}`}>
          Back to case
        </Link>
      </div>
      {error && <p className="text-red-600">{error}</p>}
      <div className="space-y-3">
        {messages.map((m) => (
          <div
            key={m.id}
            className={`rounded border p-3 ${m.direction === "OUTBOUND" ? "bg-blue-50" : "bg-white"}`}
          >
            <div className="text-xs text-gray-500">
              {m.direction} — {m.sender}
            </div>
            <p className="whitespace-pre-wrap text-sm">{m.body_text}</p>
            {m.requires_user_approval && (
              <button
                className="mt-2 rounded bg-green-600 px-3 py-1 text-white"
                onClick={() => approve(m.id)}
              >
                Approve &amp; Send
              </button>
            )}
          </div>
        ))}
        {messages.length === 0 && (
          <p className="text-sm text-gray-500">
            No messages yet. Inbound company email arrives through the SES webhook.
          </p>
        )}
      </div>
    </main>
  );
}
