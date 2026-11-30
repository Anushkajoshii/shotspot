import Link from "next/link";
import { Logo } from "./Logo";
import { localeNames, locales, type Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

export function Header({ lang, dict, path = "" }: { lang: Locale; dict: Dictionary; path?: string }) {
  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-4 py-5 sm:px-6">
      <Link href={`/${lang}`} className="flex items-center gap-2.5 font-semibold tracking-tight">
        <Logo />
        <span className="text-lg">ShotSpot</span>
      </Link>
      <nav className="flex items-center gap-1 text-sm sm:gap-2" aria-label="Main">
        <Link href={`/${lang}/explore`} className="rounded-lg px-3 py-2 text-muted hover:text-text">
          {dict.nav.explore}
        </Link>
        <Link href={`/${lang}/privacy`} className="rounded-lg px-3 py-2 text-muted hover:text-text">
          {dict.nav.privacy}
        </Link>
        <div className="flex rounded-lg border border-line p-0.5" role="group" aria-label={dict.nav.language}>
          {locales.map((l) => (
            <Link
              key={l}
              href={`/${l}${path}`}
              hrefLang={l}
              aria-current={l === lang ? "true" : undefined}
              className={`rounded-md px-2.5 py-1.5 ${l === lang ? "bg-surface-2 text-text" : "text-muted hover:text-text"}`}
            >
              {localeNames[l]}
            </Link>
          ))}
        </div>
      </nav>
    </header>
  );
}
