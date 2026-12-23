import type { ReactNode } from "react";
import { Check, ShieldCheck } from "./icons";

const BULLETS = [
  "Upload a receipt and denial letter. We redact personal data.",
  "Get a versioned demand letter with checked citations.",
  "Track court forms, certified mail and the company's reply.",
];

export default function AuthShell({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <div className="grid items-center gap-8 md:grid-cols-2 md:gap-10">
      <aside className="from-brand-700 via-brand-700 to-violet-800 shadow-lift relative hidden overflow-hidden rounded-3xl bg-linear-to-br p-8 text-white md:block lg:p-10">
        <div
          className="pointer-events-none absolute -top-24 -right-24 h-72 w-72 rounded-full bg-white/10 blur-2xl"
          aria-hidden="true"
        />
        <div
          className="pointer-events-none absolute -bottom-28 -left-16 h-72 w-72 rounded-full bg-violet-400/20 blur-2xl"
          aria-hidden="true"
        />
        <div className="relative">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white/15 ring-1 ring-white/25">
            <ShieldCheck className="h-6 w-6" />
          </span>
          <h2 className="mt-8 text-3xl leading-tight font-bold tracking-tight">
            Turn a denied warranty claim into a letter that gets answered.
          </h2>
          <p className="mt-3 max-w-md text-sm leading-6 text-indigo-100">
            ClaimShield prepares the paperwork and keeps you in control of every
            step.
          </p>
          <ul className="mt-8 space-y-3.5">
            {BULLETS.map((item) => (
              <li key={item} className="flex items-start gap-3 text-sm text-indigo-50">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/20">
                  <Check className="h-3 w-3" />
                </span>
                {item}
              </li>
            ))}
          </ul>
          <p className="mt-10 border-t border-white/15 pt-5 text-xs leading-5 text-indigo-200">
            ClaimShield AI is not a law firm. Letters are drafts for your review.
          </p>
        </div>
      </aside>

      <main className="mx-auto w-full max-w-md">
        <div className="card animate-fade-up p-6 sm:p-8">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">{title}</h1>
          <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>
      </main>
    </div>
  );
}
