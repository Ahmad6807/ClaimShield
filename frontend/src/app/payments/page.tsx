"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, requireAuth } from "@/lib/api";
import type { SavedCard } from "@/lib/types";
import { Alert, EmptyState, Field, Spinner, cn } from "@/components/ui";
import { CreditCard, Lock, Plus, Wallet } from "@/components/icons";

declare global {
  interface Window {
    Stripe?: any;
  }
}

const PUBLISHABLE_KEY = process.env.NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY || "";

function loadStripeJs(): Promise<void> {
  return new Promise((resolve, reject) => {
    if (typeof window === "undefined") return resolve();
    if (window.Stripe) return resolve();
    const script = document.createElement("script");
    script.src = "https://js.stripe.com/v3";
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Could not load Stripe.js"));
    document.head.appendChild(script);
  });
}

export default function PaymentsPage() {
  const [cards, setCards] = useState<SavedCard[]>([]);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [manualPm, setManualPm] = useState("");
  const cardMount = useRef<HTMLDivElement | null>(null);
  const cardElement = useRef<any>(null);
  const stripeRef = useRef<any>(null);

  const load = useCallback(async () => {
    if (!requireAuth()) return;
    try {
      const rows = await api<SavedCard[]>("/api/v3/payments/payment-methods");
      setCards(rows);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    let cancelled = false;
    async function init() {
      if (!PUBLISHABLE_KEY) return;
      try {
        await loadStripeJs();
        if (cancelled || !window.Stripe || !cardMount.current) return;
        const stripe = window.Stripe(PUBLISHABLE_KEY);
        stripeRef.current = stripe;
        const elements = stripe.elements();
        const element = elements.create("card");
        element.mount(cardMount.current);
        cardElement.current = element;
      } catch (e: any) {
        setError(e.message);
      }
    }
    init();
    return () => {
      cancelled = true;
      if (cardElement.current) {
        try {
          cardElement.current.destroy();
        } catch {
          // Element already gone.
        }
      }
    };
  }, []);

  async function attach(paymentMethodId: string) {
    setBusy(true);
    setError("");
    setInfo("");
    try {
      await api("/api/v3/payments/payment-methods", {
        method: "POST",
        body: JSON.stringify({ payment_method_id: paymentMethodId, set_default: true }),
      });
      setInfo("Card saved.");
      setManualPm("");
      await load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function addWithStripe() {
    setBusy(true);
    setError("");
    setInfo("");
    try {
      const intent = await api<{ client_secret: string }>("/api/v3/payments/setup-intent", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
      });
      const stripe = stripeRef.current;
      if (!stripe || !cardElement.current) throw new Error("Card form is not ready.");
      const result = await stripe.confirmCardSetup(intent.client_secret, {
        payment_method: { card: cardElement.current },
      });
      if (result.error) throw new Error(result.error.message);
      await attach(String(result.setupIntent.payment_method));
    } catch (e: any) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <main className="space-y-8">
      <div className="animate-fade-up">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          Payment methods
        </h1>
        <p className="mt-1.5 text-sm text-slate-500">
          Cards are stored by Stripe. The backend stores only the card brand and
          last four digits.
        </p>
      </div>

      {error && <Alert onClose={() => setError("")}>{error}</Alert>}
      {info && (
        <Alert tone="success" onClose={() => setInfo("")}>
          {info}
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        <section className="card animate-fade-up p-5 sm:p-6 lg:col-span-3">
          <h2 className="section-title">
            <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
              <Wallet className="h-4 w-4" />
            </span>
            Saved cards
          </h2>

          {loading ? (
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <div className="h-40 animate-pulse rounded-2xl bg-slate-200/70" />
            </div>
          ) : cards.length === 0 ? (
            <div className="mt-5">
              <EmptyState
                icon={<CreditCard className="h-5 w-5" />}
                title="No saved cards"
                description="Add a card to send certified mail for a case."
              />
            </div>
          ) : (
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              {cards.map((c) => (
                <div
                  key={c.id}
                  className={cn(
                    "relative overflow-hidden rounded-2xl p-5 text-white shadow-sm",
                    c.is_default
                      ? "from-brand-700 to-violet-700 bg-linear-to-br"
                      : "from-slate-700 to-slate-900 bg-linear-to-br"
                  )}
                >
                  <div
                    className="pointer-events-none absolute -top-10 -right-10 h-32 w-32 rounded-full bg-white/10 blur-xl"
                    aria-hidden="true"
                  />
                  <div className="flex items-start justify-between">
                    <CreditCard className="h-6 w-6 opacity-80" />
                    {c.is_default && (
                      <span className="rounded-full bg-white/20 px-2 py-0.5 text-[10px] font-semibold tracking-wide uppercase">
                        Default
                      </span>
                    )}
                  </div>
                  <p className="mt-6 font-mono text-lg tracking-widest">
                    •••• •••• •••• {c.last4 || "????"}
                  </p>
                  <div className="mt-3 flex items-center justify-between text-xs text-white/75">
                    <span className="font-semibold uppercase">{c.brand || "card"}</span>
                    <span className="uppercase">{c.provider}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="card animate-fade-up p-5 sm:p-6 lg:col-span-2" style={{ animationDelay: "80ms" }}>
          <h2 className="section-title">
            <span className="bg-brand-50 text-brand-600 flex h-8 w-8 items-center justify-center rounded-lg">
              <Plus className="h-4 w-4" />
            </span>
            Add a card
          </h2>

          {PUBLISHABLE_KEY ? (
            <div className="mt-5 space-y-4">
              <div
                ref={cardMount}
                className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
              />
              <button
                className="btn btn-primary w-full"
                disabled={busy}
                onClick={addWithStripe}
              >
                {busy && <Spinner />}
                {busy ? "Saving card..." : "Save card"}
              </button>
            </div>
          ) : (
            <div className="mt-5 space-y-4">
              <Alert tone="info">
                Set <code className="font-mono text-xs">NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY</code>{" "}
                to collect cards with Stripe Elements. In local stub mode, enter a
                Stripe payment-method id (pm_...) to test the flow.
              </Alert>
              <Field label="Payment method ID" htmlFor="pm">
                <input
                  id="pm"
                  className="input font-mono"
                  placeholder="pm_..."
                  value={manualPm}
                  onChange={(e) => setManualPm(e.target.value)}
                />
              </Field>
              <button
                className="btn btn-primary w-full"
                disabled={busy || !manualPm.startsWith("pm_")}
                onClick={() => attach(manualPm)}
              >
                {busy && <Spinner />}
                {busy ? "Saving..." : "Save payment method"}
              </button>
            </div>
          )}

          <p className="mt-5 flex items-start gap-2 text-xs leading-5 text-slate-500">
            <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            Card data never reaches this backend. Stripe handles card entry and
            any 3-D Secure step.
          </p>
        </section>
      </div>
    </main>
  );
}
