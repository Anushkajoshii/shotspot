import Link from "next/link";
import type { ComponentProps } from "react";

/**
 * A link inside a list (cast, places, cards). Next.js normally loads every
 * visible link's page in the background, in case it's clicked. A page with
 * 40 such links would then build 40 pages and query the database 40+ times
 * per visit, so list links load only when they are actually clicked.
 * Header, footer and back links keep the default and stay instant.
 */
export function ListLink(props: Omit<ComponentProps<typeof Link>, "prefetch">) {
  return <Link {...props} prefetch={false} />;
}
