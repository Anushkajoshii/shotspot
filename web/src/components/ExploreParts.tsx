import Link from "next/link";
import type { ReactNode } from "react";
import { Header } from "./Header";
import { ListLink } from "./ListLink";
import { Footer } from "./Footer";
import { titlePath, type ProductionRef } from "@/lib/explore";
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
          <Link href={back.href} className="text-sm text-muted hover:text-text">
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
    <section className="rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6">
      <h2 className="font-semibold">{title}</h2>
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
            <span className="block truncate font-medium group-hover:text-accent">{p.title}</span>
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
    <p className="mt-2 inline-block rounded-full border border-line px-3 py-1 text-xs text-muted">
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
