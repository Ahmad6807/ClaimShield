"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api, requireAuth } from "@/lib/api";
import { Alert, EmptyState, Spinner, cn } from "@/components/ui";
import { ArrowLeft, Check, MessageSquare, Send } from "@/components/icons";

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
  const [loading, setLoading] = useState(true);
  const [approving, setApproving] = useState<string | null>(null);

  async function load() {
    if (!params?.id || !requireAuth()) return;
    try {
      const t = await api<any>(`/api/v4/cases/${params.id}/negotiation/thread`).catch(
        () => null
      );
      if (!t) {
        await api<any>(`/api/v4/cases/${params.id}/negotiation/start`, {
          method: "POST",
        });
      }
      const msgs = await api<Msg[]>(`/api/v4/cases/${params.id}/negotiation/messages`);
      setMessages(msgs);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [params?.id]);

  async function approve(messageId: string) {
    setApproving(messageId);
    setError("");
    try {
      await api(`/api/v4/cases/${params?.id}/negotiation/approve`, {
        method: "POST",
        body: JSON.stringify({ message_id: messageId }),
      });
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setApproving(null);
    }
  }

  return (
    <main className="mx-auto max-w-3xl space-y-6">
      <div className="animate-fade-up">
        <Link
          href={`/cases/${params?.id}`}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-slate-800"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to case
        </Link>
        <div className="mt-2 flex items-center gap-3">
          <span className="from-brand-600 to-violet-600 flex h-10 w-10 items-center justify-center rounded-xl bg-linear-to-br text-white">
            <MessageSquare className="h-5 w-5" />
          </span>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              Negotiation
            </h1>
            <p className="text-sm text-slate-500">
              Outbound drafts wait for your approval before they are sent.
            </p>
          </div>
        </div>
      </div>

      {error && <Alert onClose={() => setError("")}>{error}</Alert>}

      <section className="card animate-fade-up space-y-4 p-5 sm:p-6">
        {loading ? (
          <div className="space-y-3">
            <div className="h-20 w-2/3 animate-pulse rounded-2xl bg-slate-200/70" />
            <div className="ml-auto h-20 w-2/3 animate-pulse rounded-2xl bg-slate-200/70" />
          </div>
        ) : messages.length === 0 ? (
          <EmptyState
            icon={<MessageSquare className="h-5 w-5" />}
            title="No messages yet"
            description="Inbound company email arrives through the email webhook. Outbound drafts appear here for your approval."
          />
        ) : (
          messages.map((m) => {
            const outbound = m.direction === "OUTBOUND";
            return (
              <div
                key={m.id}
                className={cn("flex", outbound ? "justify-end" : "justify-start")}
              >
                <div
                  className={cn(
                    "animate-fade-up max-w-[85%] rounded-2xl border px-4 py-3 sm:max-w-[75%]",
                    outbound
                      ? "border-brand-100 bg-brand-50/80 rounded-br-md"
                      : "rounded-bl-md border-slate-200 bg-white"
                  )}
                >
                  <div className="flex items-center gap-2 text-[11px] font-semibold tracking-wide uppercase">
                    <span className={outbound ? "text-brand-700" : "text-slate-500"}>
                      {outbound ? "Draft to company" : "From company"}
                    </span>
                    {!outbound && m.sender && (
                      <span className="font-normal tracking-normal text-slate-400 normal-case">
                        · {m.sender}
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 text-sm leading-6 whitespace-pre-wrap text-slate-800">
                    {m.body_text}
                  </p>
                  {m.requires_user_approval && (
                    <div className="mt-3 flex items-center gap-2">
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        disabled={approving === m.id}
                        onClick={() => approve(m.id)}
                      >
                        {approving === m.id ? (
                          <Spinner className="h-3.5 w-3.5" />
                        ) : (
                          <Send className="h-3.5 w-3.5" />
                        )}
                        Approve and send
                      </button>
                      <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
                        <Check className="h-3 w-3" />
                        Guardrail checked
                      </span>
                    </div>
                  )}
                </div>
              </div>
            );
          })
        )}
      </section>
    </main>
  );
}
