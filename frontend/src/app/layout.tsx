import type { Metadata } from "next";
import "./globals.css";
import AppNav from "@/components/AppNav";

export const metadata: Metadata = {
  title: "ClaimShield AI — Consumer warranty claim assistant",
  description: "Prepare demand letters, court forms and certified mail for denied warranty claims.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen text-slate-900 antialiased">
        <AppNav />
        <div className="mx-auto w-full max-w-6xl px-4 pt-6 pb-20 sm:px-6 sm:pt-8 lg:px-8">
          {children}
        </div>
      </body>
    </html>
  );
}
