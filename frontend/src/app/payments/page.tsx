"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, requireAuth } from "@/lib/api";
import type { SavedCard } from "@/lib/types";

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
    <main className="space-y-4">
      <h1 className="text-2xl font-bold">Payment methods</h1>
      <p className="text-sm text-gray-600">
        Cards are stored by Stripe. The backend stores only the card brand and last four digits.
      </p>
      {error && <p className="rounded border border-red-300 bg-red-50 p-2 text-sm text-red-700">{error}</p>}
      {info && <p className="rounded border border-green-300 bg-green-50 p-2 text-sm text-green-700">{info}</p>}

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Saved cards</h2>
        <ul className="space-y-1 text-sm">
          {cards.map((c) => (
            <li key={c.id} className="rounded border p-2">
              {c.brand || "card"} ending {c.last4 || "????"} {c.is_default ? "(default)" : ""} — {c.provider}
            </li>
          ))}
          {cards.length === 0 && <li className="text-gray-500">No saved cards.</li>}
        </ul>
      </section>

      <section className="rounded border bg-white p-4">
        <h2 className="mb-2 text-lg font-semibold">Add a card</h2>
        {PUBLISHABLE_KEY ? (
          <div className="max-w-sm space-y-3">
            <div ref={cardMount} className="rounded border p-3" />
            <button
              className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
              disabled={busy}
              onClick={addWithStripe}
            >
              Save card
            </button>
          </div>
        ) : (
          <div className="max-w-md space-y-2 text-sm">
            <p className="text-gray-600">
              Set NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY to collect cards with Stripe Elements.
              In local stub mode, enter a Stripe payment-method id (pm_...) to test the flow.
            </p>
            <input
              className="w-full rounded border p-2"
              placeholder="pm_..."
              value={manualPm}
              onChange={(e) => setManualPm(e.target.value)}
            />
            <button
              className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50"
              disabled={busy || !manualPm.startsWith("pm_")}
              onClick={() => attach(manualPm)}
            >
              Save payment method
            </button>
          </div>
        )}
      </section>
    </main>
  );
}
