import type { Metadata } from "next";
import "../styles/globals.css";
import { AppNav } from "@/components/AppNav";

export const metadata: Metadata = {
  title: "Secure Job Platform",
  description: "Job search companion: track applications, prepare and stay well"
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
