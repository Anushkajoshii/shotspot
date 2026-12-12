import Link from "next/link";
import { Logo } from "./Logo";
import { AccountLink } from "./AccountLink";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

const link = "px-1.5 py-2 text-muted transition-colors hover:text-text sm:px-3";

/** The masthead: wordmark, edition line and the main sections. */
export function Header({ lang, dict }: { lang: Locale; dict: Dictionary; path?: string }) {
  return (
    <header className="w-full border-b border-line">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between gap-2 px-4 py-4 sm:gap-4 sm:px-6">
        <Link href={`/${lang}`} aria-label="ShotSpot" className="flex items-center gap-2.5">
          <Logo className="h-7 w-7" />
          <span className="hidden font-display text-2xl font-semibold italic tracking-tight min-[400px]:inline">ShotSpot</span>
          <span className="kicker hidden border-l border-line pl-3 !text-muted lg:inline">{dict.hero.edition}</span>
        </Link>
        <nav className="flex items-center text-[11px] font-semibold uppercase tracking-[0.06em] whitespace-nowrap sm:gap-1 sm:text-[12px] sm:tracking-[0.12em]" aria-label="Main">
          <Link href={`/${lang}/near`} className={link}>{dict.nav.near}</Link>
          <Link href={`/${lang}/explore`} className={link}>{dict.nav.explore}</Link>
          <Link href={`/${lang}/explore#ask`} className={link}>{dict.nav.ask}</Link>
          <Link href={`/${lang}/privacy`} className={`hidden sm:inline-block ${link}`}>{dict.nav.privacy}</Link>
          <AccountLink lang={lang} signIn={dict.signin.account} mine={dict.signin.mine} />
        </nav>
      </div>
    </header>
  );
}
