import Link from "next/link";

/**
 * "My ShotSpot": the bucket list works without an account, so the header
 * never asks anyone to sign in; the page offers it as an option.
 */
export function AccountLink({ lang, mine }: { lang: string; signIn?: string; mine: string }) {
  return (
    <Link href={`/${lang}/me`} prefetch={false} aria-label={mine} className="px-1.5 py-2 text-muted transition-colors hover:text-text sm:px-3">
      <span aria-hidden="true">☆</span>
      <span className="ml-1 hidden md:inline">{mine}</span>
    </Link>
  );
}
