"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { apiFetch, type User } from "@/lib/api";

const links = [
  { href: "/dashboard", label: "Home" },
  { href: "/board", label: "Board" },
  { href: "/applications/new", label: "Add a job" },
  { href: "/applications/ranking", label: "Ranking" },
  { href: "/rights", label: "Rights check" },
  { href: "/support", label: "Support" },
  { href: "/benchmarks", label: "Offer check" },
  { href: "/redflags", label: "Posting check" },
  { href: "/insights", label: "Market insights" },
  { href: "/insights/me", label: "My search" },
  { href: "/routine", label: "Routine" },
  { href: "/guide", label: "Guide" },
  { href: "/resumes", label: "Resume" },
  { href: "/account", label: "Account" }
];

/**
 * Slim signed-in navigation for job seekers. Visitors get a small public header on pages other than the landing page (which has its own), the
 * sign-in pages and the admin pages; administrators get nothing here, because their links (Guide topics, Account, Risk Engine) sit on the admin dashboard.
 */
export function AppNav() {
  const pathname = usePathname();
  const [signedIn, setSignedIn] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    let active = true;
    apiFetch<User>("/me")
      .then((user) => {
        if (active) {
          setSignedIn(true);
          setIsAdmin(user.role === "ADMIN");
        }
      })
      .catch(() => {
        if (active) {
          setSignedIn(false);
          setIsAdmin(false);
        }
      })
      .finally(() => {
        if (active) setChecked(true);
      });
    return () => {
      active = false;
    };
  }, []);

  if (isAdmin) return null;
  if (!signedIn) {
    // A small public header for visitors, except where the page brings its own header or is part of signing in.
    const own = pathname === "/" || ["/login", "/register", "/forgot-password", "/reset-password", "/two-factor"].some((prefix) => pathname.startsWith(prefix));
    if (!checked || own) return null;
    return (
      <nav aria-label="Site" className="border-b border-zinc-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-6 py-2 text-sm">
          <Link className="font-semibold text-zinc-950" href="/">
            Singapore Re-entry Companion
          </Link>
          <div className="flex items-center gap-1">
            <Link className="rounded px-3 py-1.5 text-zinc-700 hover:bg-zinc-100" href="/insights">
              Job market data
            </Link>
            <Link className="rounded px-3 py-1.5 text-zinc-700 hover:bg-zinc-100" href="/login">
              Sign in
            </Link>
            <Link className="rounded bg-zinc-950 px-3 py-1.5 font-medium text-white" href="/register">
              Create account
            </Link>
          </div>
        </div>
      </nav>
    );
  }
  return (
    <nav aria-label="Main" className="border-b border-zinc-200 bg-white">
      <ul className="mx-auto flex max-w-6xl flex-wrap gap-x-1 gap-y-1 px-6 py-2 text-sm">
        {links.map((link) => (
          <li key={link.href}>
            <Link className="whitespace-nowrap rounded px-3 py-1.5 text-zinc-700 hover:bg-zinc-100" href={link.href}>
              {link.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
