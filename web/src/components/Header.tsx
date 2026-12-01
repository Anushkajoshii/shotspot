import Link from "next/link";
import { Logo } from "./Logo";
import { AccountLink } from "./AccountLink";
import { localeNames, locales, type Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

/** Short language labels for narrow screens. */
const shortNames: Record<Locale, string> = { en: "EN", hi: "हि" };

export function Header({ lang, dict, path = "" }: { lang: Locale; dict: Dictionary; path?: string }) {
  return (
    <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-2 px-4 py-5 sm:gap-4 sm:px-6">
      <Link href={`/${lang}`} aria-label="ShotSpot" className="flex items-center gap-2.5 font-semibold tracking-tight">
        <Logo />
        <span className="hidden text-lg min-[400px]:inline">ShotSpot</span>
      </Link>
      <nav className="flex items-center gap-0.5 text-sm whitespace-nowrap sm:gap-2" aria-label="Main">
        <Link href={`/${lang}/near`} className="rounded-lg px-2 py-2 text-muted hover:text-text sm:px-3">
          {dict.nav.near}
        </Link>
        <Link href={`/${lang}/explore`} className="rounded-lg px-2 py-2 text-muted hover:text-text sm:px-3">
          {dict.nav.explore}
        </Link>
        <Link href={`/${lang}/privacy`} className="hidden rounded-lg px-3 py-2 text-muted hover:text-text sm:inline-block">
          {dict.nav.privacy}
        </Link>
        <AccountLink lang={lang} signIn={dict.signin.account} mine={dict.signin.mine} />
        <div className="flex rounded-lg border border-line p-0.5" role="group" aria-label={dict.nav.language}>
          {locales.map((l) => (
            <Link
              key={l}
              href={`/${l}${path}`}
              hrefLang={l}
              aria-current={l === lang ? "true" : undefined}
              aria-label={localeNames[l]}
              className={`rounded-md px-2 py-1.5 sm:px-2.5 ${l === lang ? "bg-surface-2 text-text" : "text-muted hover:text-text"}`}
            >
              <span className="sm:hidden">{shortNames[l]}</span>
              <span className="hidden sm:inline">{localeNames[l]}</span>
            </Link>
          ))}
        </div>
      </nav>
    </header>
  );
}
