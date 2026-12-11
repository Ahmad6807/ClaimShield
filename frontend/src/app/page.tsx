import Link from "next/link";

export default function Home() {
  return (
    <main className="space-y-6">
      <h1 className="text-3xl font-bold">ClaimShield AI</h1>
      <p className="text-gray-600">Consumer warranty claim assistant.</p>
      <div className="flex gap-3">
        <Link className="rounded bg-blue-600 px-4 py-2 text-white" href="/login">
          Log in
        </Link>
        <Link className="rounded border px-4 py-2" href="/register">
          Register
        </Link>
        <Link className="rounded border px-4 py-2" href="/dashboard">
          Dashboard
        </Link>
      </div>
    </main>
  );
}