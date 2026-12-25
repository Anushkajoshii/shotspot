import Link from "next/link";
import { Logo } from "./Logo";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

/** The colophon. */
export function Footer({ lang, dict }: { lang: Locale; dict: Dictionary }) {
  return (
    <footer className="mt-auto w-full border-t-[3px] border-text">
      <div className="mx-auto w-full max-w-6xl px-4 py-10 text-sm text-muted sm:px-6">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-start sm:justify-between">
          <div className="max-w-sm">
            <p className="flex items-center gap-2 text-text">
              <Logo className="h-6 w-6" />
              <span className="font-display text-xl font-semibold italic">ShotSpot</span>
            </p>
            <p className="mt-2 font-display text-base italic">{dict.footer.tagline}</p>
          </div>
          <nav aria-label="Footer" className="flex flex-wrap gap-x-6 gap-y-2 text-[12px] font-semibold uppercase tracking-[0.12em]">
            <Link href={`/${lang}/model`} className="hover:text-text">{dict.nav.model}</Link>
            <Link href={`/${lang}/explore`} className="hover:text-text">{dict.nav.explore}</Link>
            <Link href={`/${lang}/add`} className="hover:text-text">{dict.nav.add}</Link>
            <Link href={`/${lang}/trips`} className="hover:text-text">{dict.nav.trips}</Link>
            <Link href={`/${lang}/work`} className="hover:text-text">{dict.nav.work}</Link>
            <Link href={`/${lang}/privacy`} className="hover:text-text">{dict.nav.privacy}</Link>
            <Link href={`/${lang}/terms`} className="hover:text-text">{dict.nav.terms}</Link>
          </nav>
        </div>
        <div className="mt-8 border-t border-line pt-4 text-xs leading-relaxed">
          <p>{dict.footer.data}</p>
          <p className="mt-1">
            <a href="https://www.themoviedb.org" rel="noopener noreferrer" className="hover:text-text">{dict.footer.tmdb}</a>
          </p>
          <p className="mt-1">© {new Date().getFullYear()} Anushka Joshi. {dict.footer.rights}</p>
        </div>
      </div>
    </footer>
  );
}
