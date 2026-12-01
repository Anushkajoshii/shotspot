"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useUser } from "@/lib/auth/useUser";
import { authConfigured } from "@/lib/auth/browser";

/** "Sign in", or "My ShotSpot" once signed in. Hidden when sign-in isn't set up. */
export function AccountLink({ lang, signIn, mine }: { lang: string; signIn: string; mine: string }) {
  const user = useUser();
  const here = usePathname() ?? `/${lang}`;
  if (!authConfigured() || user === undefined) return null;
  const href = user ? `/${lang}/me` : `/${lang}/signin?next=${encodeURIComponent(here)}`;
  return (
    <Link href={href} prefetch={false} aria-label={user ? mine : signIn} className="rounded-lg px-2 py-2 text-muted hover:text-text sm:px-3">
      <span aria-hidden="true">👤</span>
      <span className="ml-1 hidden md:inline">{user ? mine : signIn}</span>
    </Link>
  );
}
