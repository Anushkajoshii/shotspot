import Link from "next/link";
import type { ReactNode } from "react";
import { Header } from "./Header";
import { ListLink } from "./ListLink";
import { Footer } from "./Footer";
import { PIN, titlePath, type Coverage, type ProductionRef } from "@/lib/explore";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

/** The frame every Explore page shares: header, a back link, content, footer. */
export function ExploreFrame({ lang, dict, path, back, children }: {
  lang: Locale;
  dict: Dictionary;
  path: string;
  back?: { href: string; label: string };
  children: ReactNode;
}) {
  return (
    <>
      <Header lang={lang} dict={dict} path={path} />
      <main className="mx-auto w-full max-w-6xl px-4 pb-8 sm:px-6">
        {back && (
          <Link href={back.href} className="text-[12px] font-semibold uppercase tracking-[0.12em] text-muted hover:text-text">
            ← {back.label}
          </Link>
        )}
        {children}
      </main>
      <Footer lang={lang} dict={dict} />
    </>
  );
}

export function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-text pt-4">
      <h2 className="font-display text-2xl font-semibold italic">{title}</h2>
      <div className="mt-3">{children}</div>
    </section>
  );
}

/** A list of films / series, each linking to its title page. */
export function ProductionList({ items, lang, dict, empty }: {
  items: ProductionRef[];
  lang: Locale;
  dict: Dictionary;
  empty: string;
}) {
  if (items.length === 0) return <p className="text-sm text-muted">{empty}</p>;
  return (
    <ul className="divide-y divide-line">
      {items.map((p) => (
        <li key={p.id} className="py-2.5">
          <ListLink href={titlePath(lang, p.id, p.title)} className="group block">
            <span className="block truncate font-display text-lg font-semibold group-hover:text-accent">{p.title}</span>
            <span className="text-xs text-muted">
              {dict.types[p.type] ?? p.type}
              {p.year ? ` · ${p.year}` : ""}
              {p.role ? ` · ${roleLabel(p.role, dict)}` : ""}
              {p.scene_note ? ` · ${p.scene_note}` : ""}
            </span>
          </ListLink>
        </li>
      ))}
    </ul>
  );
}

/** "Mumbai, India" style line with a precision note when the spot is approximate. */
export function PrecisionNote({ precision, dict }: { precision: string; dict: Dictionary }) {
  if (precision === "spot") return null;
  return (
    <p className="mt-2 inline-block border border-line px-3 py-1 text-xs text-muted">
      {precision === "city" ? dict.explore.cityLevel : dict.explore.areaLevel}
    </p>
  );
}

/** "actor, director" -> "Actor, Director" (or the Hindi words). Unknown roles stay as they are. */
export function roleLabel(roles: string, dict: Dictionary): string {
  const names = dict.explore.roles as Record<string, string>;
  return roles
    .split(",")
    .map((r) => r.trim())
    .filter(Boolean)
    .map((r) => names[r] ?? r)
    .join(", ");
}

export const fill = (text: string, vars: Record<string, string | number>) =>
  text.replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? ""));

/**
 * The key to a city map's pins: how well photo search knows each spot, and
 * how many it knows well. Shown only when the city's places have been counted.
 */
export function CoverageKey({ counts, text }: {
  counts: Record<Coverage, number>;
  text: Dictionary["explore"]["coverage"];
}) {
  const total = counts.known + counts.some + counts.few;
  return (
    <section aria-label={text.title} className="mt-3 border-y border-line py-4 text-sm">
      <p className="font-semibold">
        {text.title} · <span className="font-normal text-muted">{fill(text.count, { n: counts.known, total })}</span>
      </p>
      <ul className="mt-2 grid gap-2 sm:grid-cols-3">
        {(["known", "some", "few"] as const).map((c) => (
          <li key={c} className="flex items-start gap-2">
            <span aria-hidden className={`mt-0.5 h-4 w-4 shrink-0 rounded-full shadow-md ${PIN[c]}`} />
            <span>
              <span className="font-medium">{text[c]}</span> ({counts[c]})
              <span className="block text-muted">{text[`${c}Help`]}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
