"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { getToken, logout } from "@/lib/api";
import {
  ChartBar,
  CreditCard,
  LogOut,
  Menu,
  Plus,
  Settings,
  ShieldCheck,
  UserIcon,
  X,
} from "./icons";
import { cn } from "./ui";

const AUTHED_LINKS = [
  { href: "/dashboard", label: "Dashboard", icon: ShieldCheck },
  { href: "/cases/new", label: "New case", icon: Plus },
  { href: "/payments", label: "Payments", icon: CreditCard },
  { href: "/analytics", label: "Analytics", icon: ChartBar },
  { href: "/admin", label: "Admin", icon: Settings },
];

export default function AppNav() {
  const pathname = usePathname();
  const [loggedIn, setLoggedIn] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    setLoggedIn(Boolean(getToken()));
    setOpen(false);
  }, [pathname]);

  const isActive = (href: string) =>
    href === "/dashboard"
      ? pathname === "/dashboard" || pathname.startsWith("/cases")
      : pathname === href || pathname.startsWith(`${href}/`);

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/70 bg-white/80 backdrop-blur-xl">
      <div className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link href={loggedIn ? "/dashboard" : "/"} className="flex items-center gap-2.5">
          <span className="from-brand-600 to-violet-600 shadow-lift flex h-9 w-9 items-center justify-center rounded-xl bg-linear-to-br text-white">
            <ShieldCheck className="h-5 w-5" />
          </span>
          <span className="text-[15px] font-bold tracking-tight text-slate-900">
            ClaimShield{" "}
            <span className="from-brand-600 to-violet-600 bg-linear-to-r bg-clip-text text-transparent">
              AI
            </span>
          </span>
        </Link>

        {loggedIn ? (
          <>
            <nav className="hidden items-center gap-1 md:flex">
              {AUTHED_LINKS.map((link) => {
                const Icon = link.icon;
                const active = isActive(link.href);
                return (
                  <Link
                    key={link.href}
                    href={link.href}
                    className={cn(
                      "flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition",
                      active
                        ? "bg-brand-50 text-brand-700"
                        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    {link.label}
                  </Link>
                );
              })}
            </nav>
            <div className="hidden items-center gap-2 md:flex">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-100 text-slate-500">
                <UserIcon className="h-4 w-4" />
              </span>
              <button
                type="button"
                onClick={() => logout()}
                className="btn btn-ghost btn-sm"
              >
                <LogOut className="h-4 w-4" />
                Log out
              </button>
            </div>
            <button
              type="button"
              className="btn btn-ghost -mr-1 px-2.5 py-2 md:hidden"
              aria-label={open ? "Close menu" : "Open menu"}
              aria-expanded={open}
              onClick={() => setOpen((v) => !v)}
            >
              {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </>
        ) : (
          <div className="flex items-center gap-2">
            <Link href="/login" className="btn btn-ghost btn-sm">
              Log in
            </Link>
            <Link href="/register" className="btn btn-primary btn-sm">
              Get started
            </Link>
          </div>
        )}
      </div>

      {loggedIn && open && (
        <div className="animate-fade-in border-t border-slate-200/70 bg-white px-4 py-3 md:hidden">
          <nav className="flex flex-col gap-1">
            {AUTHED_LINKS.map((link) => {
              const Icon = link.icon;
              const active = isActive(link.href);
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  className={cn(
                    "flex items-center gap-2 rounded-lg px-3 py-2.5 text-sm font-medium",
                    active
                      ? "bg-brand-50 text-brand-700"
                      : "text-slate-700 hover:bg-slate-100"
                  )}
                >
                  <Icon className="h-4 w-4" />
                  {link.label}
                </Link>
              );
            })}
            <button
              type="button"
              onClick={() => logout()}
              className="mt-1 flex items-center gap-2 rounded-lg px-3 py-2.5 text-left text-sm font-medium text-rose-600 hover:bg-rose-50"
            >
              <LogOut className="h-4 w-4" />
              Log out
            </button>
          </nav>
        </div>
      )}
    </header>
  );
}
