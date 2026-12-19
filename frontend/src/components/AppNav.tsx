"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch, type User } from "@/lib/api";

const links = [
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
 * Slim signed-in navigation for job seekers. Renders nothing for visitors, so public and sign-in pages are unchanged,
 * and nothing for administrators, whose links (Guide topics, Account, Risk Engine) sit on the admin dashboard.
 */
export function AppNav() {
  const [signedIn, setSignedIn] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);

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
      });
    return () => {
      active = false;
    };
  }, []);

  if (!signedIn || isAdmin) return null;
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
