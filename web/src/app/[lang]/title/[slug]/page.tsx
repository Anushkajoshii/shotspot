import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame, Panel, fill } from "@/components/ExploreParts";
import { TrailMapLazy } from "@/components/TrailMapLazy";
import { idFromSlug, placePath, safeUrl, starPath, titlePath, trailPoints } from "@/lib/explore";
import { pageMeta } from "@/lib/meta";
import { getProduction, getProductionTrail } from "@/lib/supabase";

const IMDB_ID = /^tt\d{5,10}$/;

export async function generateMetadata({ params }: PageProps<"/[lang]/title/[slug]">): Promise<Metadata> {
  const { lang, slug } = await params;
  const id = idFromSlug(slug);
  if (!isLocale(lang) || id === null) return {};
  const [dict, prod] = await Promise.all([getDictionary(lang), getProduction(id)]);
  if (!prod) return {};
  const name = prod.year ? `${prod.title} (${prod.year})` : prod.title;
  return pageMeta(lang, titlePath(lang, prod.id, prod.title).slice(lang.length + 1), name, fill(dict.explore.titleMeta, { title: name }));
}

export default async function Title({ params }: PageProps<"/[lang]/title/[slug]">) {
  const { lang, slug } = await params;
  const id = idFromSlug(slug);
  if (!isLocale(lang) || id === null) notFound();
  const [dict, prod, trail] = await Promise.all([getDictionary(lang), getProduction(id), getProductionTrail(id)]);
  if (!prod) notFound();
  const e = dict.explore;
  const stops = trail ?? [];
  const points = trailPoints(stops);
  const path = titlePath(lang, prod.id, prod.title).slice(lang.length + 1);

  return (
    <ExploreFrame lang={lang} dict={dict} path={path} back={{ href: `/${lang}/explore`, label: e.allCities }}>
      <section className="pt-4 pb-6">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent">
          {dict.types[prod.type] ?? prod.type}{prod.year ? ` · ${prod.year}` : ""}
        </p>
        <h1 className="mt-2 font-display text-4xl font-semibold tracking-tight sm:text-5xl">{prod.title}</h1>
        <div className="mt-3 flex flex-wrap gap-4 text-sm">
          {prod.imdb_id && IMDB_ID.test(prod.imdb_id) && (
            <a href={`https://www.imdb.com/title/${prod.imdb_id}/`} rel="noopener noreferrer" className="text-muted hover:text-text">{e.watchOn} ↗</a>
          )}
          {safeUrl(prod.source_url) && (
            <a href={safeUrl(prod.source_url)!} rel="noopener noreferrer" className="text-muted hover:text-text">{e.moreInfo} ↗</a>
          )}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="flex flex-col gap-6 lg:col-span-3">
          {points.length > 0 && (
            <TrailMapLazy
              label={fill(e.mapOf, { name: prod.title })}
              points={points.map((p) => ({ ...p, href: placePath(lang, p.id, p.name) }))}
            />
          )}
          <Panel title={e.trailTitle}>
            {stops.length === 0 ? (
              <p className="text-sm text-muted">{e.trailEmpty}</p>
            ) : (
              <ul className="divide-y divide-line">
                {stops.map((s, i) => (
                  <li key={`${s.place_id}-${i}`}>
                    <Link href={placePath(lang, s.place_id, s.place_name)} className="block py-2.5 hover:text-accent">
                      <span className="block truncate font-medium">{s.place_name}</span>
                      <span className="text-xs text-muted">
                        {s.city}, {s.country}
                        {s.episode ? ` · ${s.episode}` : ""}
                        {s.scene_note ? ` · ${s.scene_note}` : ""}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
        <div className="lg:col-span-2">
          <Panel title={e.people}>
            {prod.people.length === 0 ? (
              <p className="text-sm text-muted">{e.noPeople}</p>
            ) : (
              <ul className="flex flex-wrap gap-2">
                {prod.people.map((p) => (
                  <li key={`${p.id}-${p.role}`}>
                    <Link href={starPath(lang, p.id, p.name)} className="inline-block rounded-full border border-line px-3 py-1.5 text-sm hover:border-accent">
                      {p.name}
                      <span className="ml-1 text-xs text-muted">{e.roles[p.role] ?? p.role}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </ExploreFrame>
  );
}
