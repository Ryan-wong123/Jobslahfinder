import type { Metadata } from "next";
import "../styles/globals.css";
import { AppNav } from "@/components/AppNav";

export const metadata: Metadata = {
  title: { default: "Singapore Re-entry Companion", template: "%s | Singapore Re-entry Companion" },
  description: "For people in Singapore losing or changing jobs: check your retrenchment rights, find support you qualify for, track applications and see official job market data."
};

export default function RootLayout({
  children
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <AppNav />
        <main className="min-h-screen bg-zinc-50 text-zinc-950">{children}</main>
      </body>
    </html>
  );
}
