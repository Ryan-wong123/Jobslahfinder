"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch, type User } from "@/lib/api";

const links = [
  { href: "/board", label: "Board" },
  { href: "/applications/new", label: "Add a job" },
  { href: "/applications/ranking", label: "Ranking" },
  { href: "/routine", label: "Routine" },
  { href: "/guide", label: "Guide" },
  { href: "/resumes", label: "Resume" },
  { href: "/account", label: "Account" }
];

/** Administrators manage the platform and do not run a job search, so they only get these. The backend still enforces ADMIN on every admin route. */
const adminLinks = [
  { href: "/admin", label: "Admin" },
  { href: "/admin/guidance", label: "Guide content" },
  { href: "/account", label: "Account" }
];

/** Slim signed-in navigation. Renders nothing for visitors, so public and sign-in pages are unchanged. */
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

  if (!signedIn) return null;
  return (
    <nav aria-label="Main" className="border-b border-zinc-200 bg-white">
      <ul className="mx-auto flex max-w-6xl gap-1 px-6 py-2 text-sm">
        {(isAdmin ? adminLinks : links).map((link) => (
          <li key={link.href}>
            <Link className="rounded px-3 py-1.5 text-zinc-700 hover:bg-zinc-100" href={link.href}>
              {link.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
