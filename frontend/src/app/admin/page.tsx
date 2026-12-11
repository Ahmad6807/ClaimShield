"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function AdminPage() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/api/v4/class-actions/leads", { method: "GET" }).catch(() => null);
  }, []);

  return (
    <main className="space-y-4">
      <h1 className="text-2xl font-bold">Admin Portal</h1>
      <p className="text-gray-600">Internal tools. (Requires admin role.)</p>
      {error && <p className="text-red-600">{error}</p>}
      <pre className="rounded border bg-gray-100 p-3 text-xs">{JSON.stringify(data, null, 2)}</pre>
    </main>
  );
}