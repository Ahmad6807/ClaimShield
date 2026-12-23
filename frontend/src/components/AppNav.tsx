"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { getToken, logout } from "@/lib/api";

export default function AppNav() {
  const pathname = usePathname();
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    setLoggedIn(Boolean(getToken()));
  }, [pathname]);

  return (
    <nav className="mb-6 flex flex-wrap items-center gap-4 border-b pb-3 text-sm">
      <Link className="font-bold text-blue-700" href="/">
        ClaimShield AI
      </Link>
      {loggedIn ? (
        <>
          <Link href="/dashboard">Dashboard</Link>
          <Link href="/cases/new">New case</Link>
          <Link href="/payments">Payments</Link>
          <Link href="/analytics">Analytics</Link>
          <Link href="/admin">Admin</Link>
          <button className="ml-auto text-red-600" onClick={() => logout()}>
            Log out
          </button>
        </>
      ) : (
        <>
          <Link href="/login">Log in</Link>
          <Link href="/register">Register</Link>
        </>
      )}
    </nav>
  );
}
