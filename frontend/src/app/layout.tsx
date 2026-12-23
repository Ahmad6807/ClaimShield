import type { Metadata } from "next";
import "./globals.css";
import AppNav from "@/components/AppNav";

export const metadata: Metadata = {
  title: "ClaimShield AI",
  description: "Consumer warranty claim assistant",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-gray-50 text-gray-900 antialiased">
        <div className="mx-auto max-w-5xl px-4 py-6">
          <AppNav />
          {children}
        </div>
      </body>
    </html>
  );
}
