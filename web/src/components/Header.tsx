import Link from "next/link";
import { Logo } from "./Logo";
import { AccountLink } from "./AccountLink";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

export function Header({ lang, dict }: { lang: Locale; dict: Dictionary; path?: string }) {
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
        <Link href={`/${lang}/explore#ask`} className="rounded-lg px-2 py-2 text-muted hover:text-text sm:px-3">
          {dict.nav.ask}
        </Link>
        <Link href={`/${lang}/privacy`} className="hidden rounded-lg px-3 py-2 text-muted hover:text-text sm:inline-block">
          {dict.nav.privacy}
        </Link>
        <AccountLink lang={lang} signIn={dict.signin.account} mine={dict.signin.mine} />
      </nav>
    </header>
  );
}
