import type { Metadata } from "next";

import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "RaiseIQ — RFQ to Quotation",
  description:
    "AI-assisted RFQ-to-quotation copilot for bright bar manufacturing. " +
    "AI reads enquiries; deterministic code calculates every commercial number.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
