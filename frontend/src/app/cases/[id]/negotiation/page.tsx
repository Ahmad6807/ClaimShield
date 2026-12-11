"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";

interface Msg {
  id: string;
  direction: string;
  sender: string | null;
  body_text: string | null;
  requires_user_approval: boolean;
}

export default function NegotiationPage() {
  const params = useParams<{ id: string }>();
  const [threadId, setThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [error, setError] = useState("");

  async function load() {
    if (!params?.id) return;
    try {
      const t = await api<any>(`/api/v4/cases/${params.id}/negotiation/thread`).catch(() => null);
      if (!t) {
        const created = await api<any>(`/api/v4/cases/${params.id}/negotiation/start`, { method: "POST" });
        setThreadId(created.id);
      } else {
        setThreadId(t.id);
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
      <h1 className="text-2xl font-bold">Negotiation</h1>
      {error && <p className="text-red-600">{error}</p>}
      <div className="space-y-3">
        {messages.map((m) => (
          <div key={m.id} className={`rounded border p-3 ${m.direction === "OUTBOUND" ? "bg-blue-50" : "bg-gray-50"}`}>
            <div className="text-xs text-gray-500">{m.direction} — {m.sender}</div>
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
      </div>
    </main>
  );
}