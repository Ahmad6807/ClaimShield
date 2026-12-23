"use client";

import { useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Check,
  ChevronDown,
  CreditCard,
  FileCheck,
  FileText,
  Gavel,
  Landmark,
  Mail,
  MessageSquare,
  Scale,
  Send,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from "@/components/icons";
import { cn } from "@/components/ui";

const FEATURES = [
  {
    icon: UploadCloud,
    title: "Secure document intake",
    text: "Upload a receipt and denial letter. We check the file, extract the text, and redact SSNs and card numbers.",
  },
  {
    icon: FileText,
    title: "Cited demand letters",
    text: "Get a versioned letter in a firm, professional or conciliatory tone. Every citation is checked against legal sources.",
  },
  {
    icon: Landmark,
    title: "Court form preparation",
    text: "Find eligible small-claims courts for your ZIP code and amount. Fill approved PDF templates with your case data.",
  },
  {
    icon: Mail,
    title: "Certified mail",
    text: "Get a clear price, verify the addresses, and send your letter by certified mail with tracking.",
  },
  {
    icon: MessageSquare,
    title: "Response analysis",
    text: "Upload the company's reply. We classify the offer, suggest a strategy, and draft a counter-response.",
  },
  {
    icon: Send,
    title: "E-filing and negotiation",
    text: "Validate a filing package, track submissions, and manage email negotiation with an approval step for each draft.",
  },
];

const STEPS = [
  {
    icon: FileText,
    title: "Tell us about the claim",
    text: "Add the item, the company, the amount and the denial reason.",
  },
  {
    icon: UploadCloud,
    title: "Upload your documents",
    text: "Add the receipt and the denial letter. Text extraction runs in the background.",
  },
  {
    icon: Sparkles,
    title: "Review the draft",
    text: "Read the demand letter, check the citations, and pick the documents you need.",
  },
  {
    icon: Gavel,
    title: "Send and follow up",
    text: "Mail by certified post, upload the reply, and plan the next step.",
  },
];

const FAQS = [
  {
    q: "Is ClaimShield AI a law firm?",
    a: "No. ClaimShield AI is an automated document assistant. It does not provide legal advice. Every letter and form is a draft that you must review, ideally with a licensed attorney in your state.",
  },
  {
    q: "What documents do I need to start?",
    a: "You need a receipt or proof of purchase and the company's denial letter. Letter generation needs both documents processed. Court forms also use your ZIP code and claim amount.",
  },
  {
    q: "Is my personal data safe?",
    a: "Files are stored privately and only you and admins can access them. Before text goes to the app or an AI provider, we redact Social Security numbers and card numbers. Every critical action goes to an audit log.",
  },
  {
    q: "Do you send letters automatically?",
    a: "No. Nothing is mailed or filed without you. Certified mail needs your consent and a saved payment method. Negotiation drafts wait for your approval before they are sent.",
  },
];

const CASE_STEPS = ["Draft", "Documents", "Review", "Signed", "Sent"];

export default function Home() {
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  return (
    <main className="space-y-20 pb-8">
      {/* Hero */}
      <section className="grid items-center gap-10 lg:grid-cols-2 lg:gap-14">
        <div className="animate-fade-up">
          <span className="ring-brand-100 bg-brand-50 text-brand-700 inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold ring-1">
            <Sparkles className="h-3.5 w-3.5" />
            AI-assisted warranty claims
          </span>
          <h1 className="mt-5 text-4xl leading-[1.08] font-bold tracking-tight text-slate-900 sm:text-5xl">
            A denied claim is not the end of the story.{" "}
            <span className="from-brand-600 to-violet-600 bg-linear-to-r bg-clip-text text-transparent">
              Make it formal.
            </span>
          </h1>
          <p className="mt-5 max-w-xl text-base leading-7 text-slate-600">
            ClaimShield prepares your demand letter, court forms and certified
            mail from the documents you already have. Clear steps. Cited sources.
            You stay in control.
          </p>
          <div className="mt-7 flex flex-wrap items-center gap-3">
            <Link href="/register" className="btn btn-primary">
              Start your claim
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link href="/login" className="btn btn-secondary">
              I already have an account
            </Link>
          </div>
          <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-500">
            {["Free to create a case", "No legal advice", "Private documents"].map(
              (item) => (
                <li key={item} className="flex items-center gap-1.5">
                  <Check className="h-4 w-4 text-emerald-500" />
                  {item}
                </li>
              )
            )}
          </ul>
        </div>

        {/* Product mock */}
        <div className="animate-fade-up relative" style={{ animationDelay: "120ms" }}>
          <div
            className="from-brand-300/40 to-violet-300/30 absolute -inset-4 rounded-[2rem] bg-linear-to-br blur-2xl"
            aria-hidden="true"
          />
          <div className="card relative p-5 sm:p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs font-medium text-slate-400">Case #1042</p>
                <h2 className="text-lg font-bold text-slate-900">Refrigerator</h2>
                <p className="text-sm text-slate-500">Acme Appliances</p>
              </div>
              <span className="bg-brand-50 text-brand-700 ring-brand-200 inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1">
                <span className="bg-brand-500 h-1.5 w-1.5 rounded-full" />
                Ready for review
              </span>
            </div>

            <div className="mt-5 flex items-center gap-1">
              {CASE_STEPS.map((step, i) => (
                <div key={step} className="flex flex-1 flex-col items-center gap-1.5">
                  <div className="flex w-full items-center">
                    <span
                      className={cn(
                        "h-1 flex-1 rounded-full",
                        i === 0 ? "bg-transparent" : "bg-brand-500"
                      )}
                    />
                    <span
                      className={cn(
                        "flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold",
                        i <= 2
                          ? "bg-brand-600 text-white"
                          : "bg-slate-100 text-slate-400"
                      )}
                    >
                      {i <= 2 ? <Check className="h-3 w-3" /> : i + 1}
                    </span>
                    <span
                      className={cn(
                        "h-1 flex-1 rounded-full",
                        i === CASE_STEPS.length - 1
                          ? "bg-transparent"
                          : i < 2
                            ? "bg-brand-500"
                            : "bg-slate-200"
                      )}
                    />
                  </div>
                  <span
                    className={cn(
                      "text-[10px] font-medium",
                      i <= 2 ? "text-brand-700" : "text-slate-400"
                    )}
                  >
                    {step}
                  </span>
                </div>
              ))}
            </div>

            <div className="mt-5 space-y-2.5">
              {[
                { icon: Check, label: "Receipt processed", sub: "14 days ago", ok: true },
                { icon: Check, label: "Denial letter processed", sub: "SSN and card numbers redacted", ok: true },
                { icon: Sparkles, label: "Demand letter v2 ready", sub: "Citations verified · 3 sources", ok: true },
                { icon: Mail, label: "Certified mail", sub: "Not sent yet", ok: false },
              ].map((row) => {
                const Icon = row.icon;
                return (
                  <div
                    key={row.label}
                    className="flex items-center gap-3 rounded-xl border border-slate-100 bg-slate-50/70 px-3.5 py-2.5"
                  >
                    <span
                      className={cn(
                        "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg",
                        row.ok
                          ? "bg-emerald-100 text-emerald-600"
                          : "bg-slate-200 text-slate-500"
                      )}
                    >
                      <Icon className="h-4 w-4" />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-800">
                        {row.label}
                      </p>
                      <p className="truncate text-xs text-slate-500">{row.sub}</p>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="mt-5 flex items-center justify-between rounded-xl bg-slate-900 px-4 py-3 text-white">
              <div>
                <p className="text-[11px] text-slate-400">Claim amount</p>
                <p className="text-lg font-bold">$1,899.00</p>
              </div>
              <span className="from-brand-500 to-violet-500 flex h-9 w-9 items-center justify-center rounded-full bg-linear-to-br">
                <ArrowRight className="h-4 w-4" />
              </span>
            </div>
          </div>

          <div
            className="card animate-fade-up absolute -bottom-5 -left-4 hidden items-center gap-2.5 px-3.5 py-2.5 sm:flex"
            style={{ animationDelay: "320ms" }}
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-100 text-emerald-600">
              <ShieldCheck className="h-4 w-4" />
            </span>
            <div>
              <p className="text-xs font-semibold text-slate-800">Audit trail on</p>
              <p className="text-[11px] text-slate-500">Every action logged</p>
            </div>
          </div>
        </div>
      </section>

      {/* Feature grid */}
      <section>
        <div className="mx-auto max-w-2xl text-center">
          <p className="text-brand-600 text-xs font-bold tracking-widest uppercase">
            What you get
          </p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            One place for the whole claim
          </h2>
          <p className="mt-3 text-sm leading-6 text-slate-600">
            From the first upload to the final reply, every step is tracked and
            audited.
          </p>
        </div>
        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feature, i) => {
            const Icon = feature.icon;
            return (
              <article
                key={feature.title}
                className="card group animate-fade-up p-6 transition-transform duration-300 hover:-translate-y-1"
                style={{ animationDelay: `${i * 60}ms` }}
              >
                <span className="from-brand-50 to-violet-50 text-brand-600 ring-brand-100 flex h-11 w-11 items-center justify-center rounded-xl bg-linear-to-br ring-1 transition-transform duration-300 group-hover:scale-110">
                  <Icon className="h-5 w-5" />
                </span>
                <h3 className="mt-4 text-base font-semibold text-slate-900">
                  {feature.title}
                </h3>
                <p className="mt-2 text-sm leading-6 text-slate-600">{feature.text}</p>
              </article>
            );
          })}
        </div>
      </section>

      {/* How it works */}
      <section className="card overflow-hidden p-6 sm:p-10">
        <div className="grid gap-10 lg:grid-cols-[1fr_1.6fr] lg:items-center">
          <div>
            <p className="text-brand-600 text-xs font-bold tracking-widest uppercase">
              How it works
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
              Four steps to a formal claim
            </h2>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              Most of the work runs in the background. You review and decide at
              each key point.
            </p>
            <Link href="/register" className="btn btn-primary mt-6">
              Create your first case
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <ol className="grid gap-4 sm:grid-cols-2">
            {STEPS.map((step, i) => {
              const Icon = step.icon;
              return (
                <li
                  key={step.title}
                  className="relative rounded-2xl border border-slate-200/80 bg-slate-50/60 p-5"
                >
                  <div className="flex items-center gap-3">
                    <span className="from-brand-600 to-violet-600 flex h-8 w-8 items-center justify-center rounded-lg bg-linear-to-br text-sm font-bold text-white">
                      {i + 1}
                    </span>
                    <Icon className="text-brand-600 h-5 w-5" />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-slate-900">
                    {step.title}
                  </h3>
                  <p className="mt-1.5 text-sm leading-6 text-slate-600">{step.text}</p>
                </li>
              );
            })}
          </ol>
        </div>
      </section>

      {/* Stats strip */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { icon: Scale, value: "12", label: "Legal source summaries in the corpus" },
          { icon: Landmark, value: "5", label: "Pilot small-claims courts with demo forms" },
          { icon: CreditCard, value: "Stripe", label: "Saved cards for certified mail charges" },
          { icon: FileCheck, value: "Audit", label: "Append-only log for critical actions" },
        ].map((stat) => {
          const Icon = stat.icon;
          return (
            <div key={stat.label} className="card flex items-center gap-4 p-5">
              <span className="bg-brand-50 text-brand-600 flex h-11 w-11 shrink-0 items-center justify-center rounded-xl">
                <Icon className="h-5 w-5" />
              </span>
              <div>
                <p className="text-lg font-bold text-slate-900">{stat.value}</p>
                <p className="text-xs leading-4 text-slate-500">{stat.label}</p>
              </div>
            </div>
          );
        })}
      </section>

      {/* FAQ */}
      <section className="grid gap-10 lg:grid-cols-[1fr_1.6fr]">
        <div>
          <p className="text-brand-600 text-xs font-bold tracking-widest uppercase">
            FAQ
          </p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            Questions people ask first
          </h2>
          <p className="mt-3 text-sm leading-6 text-slate-600">
            Still unsure? Create a case and read the draft. You decide what to
            send.
          </p>
        </div>
        <div className="space-y-3">
          {FAQS.map((faq, i) => {
            const open = openFaq === i;
            return (
              <div key={faq.q} className="card overflow-hidden">
                <button
                  type="button"
                  aria-expanded={open}
                  onClick={() => setOpenFaq(open ? null : i)}
                  className="flex w-full cursor-pointer items-center justify-between gap-4 px-5 py-4 text-left"
                >
                  <span className="text-sm font-semibold text-slate-900">{faq.q}</span>
                  <ChevronDown
                    className={cn(
                      "h-4 w-4 shrink-0 text-slate-400 transition-transform duration-200",
                      open && "rotate-180"
                    )}
                  />
                </button>
                {open && (
                  <p className="animate-fade-in px-5 pb-5 text-sm leading-6 text-slate-600">
                    {faq.a}
                  </p>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* Call to action + disclaimer */}
      <section className="from-brand-700 via-brand-700 to-violet-800 relative overflow-hidden rounded-3xl bg-linear-to-br p-8 text-white sm:p-10">
        <div
          className="pointer-events-none absolute -top-20 -right-20 h-64 w-64 rounded-full bg-white/10 blur-2xl"
          aria-hidden="true"
        />
        <div className="relative flex flex-col items-start justify-between gap-6 lg:flex-row lg:items-center">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-bold tracking-tight">
              Ready to answer the denial?
            </h2>
            <p className="mt-2 text-sm leading-6 text-indigo-100">
              Create an account, add your receipt and denial letter, and read
              your first demand letter draft.
            </p>
          </div>
          <Link
            href="/register"
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold whitespace-nowrap text-indigo-700 shadow-sm transition hover:bg-indigo-50 active:scale-[0.98]"
          >
            Get started
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>

      <footer className="border-t border-slate-200/80 pt-6 text-xs leading-5 text-slate-500">
        <p className="max-w-3xl">
          ClaimShield AI is not a law firm and does not provide legal advice.
          Generated letters and forms are drafts and must be reviewed by a
          licensed attorney in the relevant jurisdiction before use. Seeded
          court forms are demo templates, not official court documents.
        </p>
        <p className="mt-3">© {new Date().getFullYear()} ClaimShield AI</p>
      </footer>
    </main>
  );
}
