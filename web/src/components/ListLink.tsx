"use client";

import Link, { useLinkStatus } from "next/link";
import type { ComponentProps } from "react";

/**
 * A link inside a list (cast, places, cards). Next.js normally loads every
 * visible link's page in the background, in case it's clicked. A page with
 * 40 such links would then build 40 pages and query the database 40+ times
 * per visit, so list links load only when they are actually clicked.
 * Header, footer and back links keep the default and stay instant.
 */
export function ListLink({ children, ...props }: Omit<ComponentProps<typeof Link>, "prefetch">) {
  return (
    <Link {...props} prefetch={false}>
      {children}
      <Pending />
    </Link>
  );
}

/**
 * The thin bar at the top from the click until the page arrives. Place, title
 * and star pages have no loading screen: sending one first would fix the
 * answer at "200 OK" before we know whether the page exists.
 */
function Pending() {
  const { pending } = useLinkStatus();
  if (!pending) return null;
  return (
    <span aria-hidden="true" className="fixed inset-x-0 top-0 z-50 block h-0.5 overflow-hidden bg-surface-2">
      <span className="loading-bar block h-full w-1/3 bg-accent" />
    </span>
  );
}
