import Link from "next/link";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

export function Footer({ lang, dict }: { lang: Locale; dict: Dictionary }) {
  return (
    <footer className="mx-auto mt-auto w-full max-w-6xl px-4 py-10 text-sm text-muted sm:px-6">
      <div className="flex flex-col gap-3 border-t border-line pt-6 sm:flex-row sm:items-center sm:justify-between">
        <p>
          <span className="font-medium text-text">ShotSpot</span> · {dict.footer.tagline}
        </p>
        <div className="flex gap-4">
          <Link href={`/${lang}/model`} className="hover:text-text">{dict.nav.model}</Link>
          <Link href={`/${lang}/add`} className="hover:text-text">{dict.nav.add}</Link>
          <Link href={`/${lang}/privacy`} className="hover:text-text">{dict.nav.privacy}</Link>
        </div>
      </div>
      <p className="mt-3 text-xs">{dict.footer.data}</p>
      <p className="mt-1 text-xs">
        <a href="https://www.themoviedb.org" rel="noopener noreferrer" className="hover:text-text">
          {dict.footer.tmdb}
        </a>
      </p>
      <p className="mt-3 text-xs">© {new Date().getFullYear()} Anushka Joshi. {dict.footer.rights}</p>
    </footer>
  );
}
