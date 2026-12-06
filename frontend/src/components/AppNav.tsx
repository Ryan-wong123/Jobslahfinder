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
  { href: "/roadmaps", label: "Roadmaps" },
  { href: "/salary-trends", label: "Salary trends" },
  { href: "/resumes", label: "Resume" },
  { href: "/account", label: "Account" }
];

/** Slim signed-in navigation. Renders nothing for visitors, so public and sign-in pages are unchanged. */
export function AppNav() {
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    let active = true;
    apiFetch<User>("/me")
      .then(() => active && setSignedIn(true))
      .catch(() => active && setSignedIn(false));
    return () => {
      active = false;
    };
  }, []);

  if (!signedIn) return null;
  return (
    <nav aria-label="Main" className="border-b border-zinc-200 bg-white">
      <ul className="mx-auto flex max-w-6xl gap-1 px-6 py-2 text-sm">
        {links.map((link) => (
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
