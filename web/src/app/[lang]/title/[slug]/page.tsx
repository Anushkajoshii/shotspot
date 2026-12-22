import type { Metadata } from "next";
import { ListLink } from "@/components/ListLink";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame, Panel, fill } from "@/components/ExploreParts";
import { TrailMapLazy } from "@/components/TrailMapLazy";
import { FollowButton } from "@/components/MineButtons";
import { PlayTheScene } from "@/components/PlayTheScene";
import { idFromSlug, placePath, posterUrl, safeUrl, starPath, titlePath, trailPoints, cityPath, HOME_CITY } from "@/lib/explore";
import { pageMeta } from "@/lib/meta";
import { getProduction, getProductionTrail } from "@/lib/supabase";
import { JsonLd } from "@/components/JsonLd";
import { titleJsonLd } from "@/lib/structuredData";
import { SITE_URL } from "@/lib/site";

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
  const poster = posterUrl(prod.poster_url);

  return (
    <ExploreFrame lang={lang} dict={dict} path={path} back={{ href: cityPath(lang, HOME_CITY), label: e.allCities }}>
      <JsonLd
        data={titleJsonLd(prod, `${SITE_URL}/${lang}${path}`, stops, (st) => `${SITE_URL}${placePath(lang, st.place_id, st.place_name)}`)}
      />
      <section className="flex gap-5 pt-4 pb-6">
        {poster && (
          // eslint-disable-next-line @next/next/no-img-element -- TMDB poster, linked not copied (ADR-011)
          <img
            src={poster}
            alt={prod.title}
            width={120}
            height={180}
            referrerPolicy="no-referrer"
            className="h-44 w-[7.5rem] shrink-0 rounded-2xl border border-line bg-surface-2 object-cover shadow-card sm:h-56 sm:w-36"
          />
        )}
        <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent">
          {dict.types[prod.type] ?? prod.type}{prod.year ? ` · ${prod.year}` : ""}
        </p>
        <h1 className="mt-2 font-display text-4xl font-semibold tracking-tight sm:text-5xl">{prod.title}</h1>
        <div className="mt-3 flex flex-wrap items-center gap-4 text-sm">
          <FollowButton target={{ production_id: prod.id }} text={dict.mine} lang={lang} />
          {prod.imdb_id && IMDB_ID.test(prod.imdb_id) && (
            <a href={`https://www.imdb.com/title/${prod.imdb_id}/`} rel="noopener noreferrer" className="text-muted hover:text-text">{e.watchOn} ↗</a>
          )}
          {safeUrl(prod.source_url) && (
            <a href={safeUrl(prod.source_url)!} rel="noopener noreferrer" className="text-muted hover:text-text">{e.moreInfo} ↗</a>
          )}
        </div>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <div className="flex flex-col gap-6 lg:col-span-3">
          {prod.youtube_id && <PlayTheScene youtubeId={prod.youtube_id} title={prod.title} text={dict.scene} />}
          {points.length > 0 && (
            <TrailMapLazy
              load="tap"
              showLabel={e.showMap}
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
                    <ListLink href={placePath(lang, s.place_id, s.place_name)} className="block py-2.5 hover:text-accent">
                      <span className="block truncate font-medium">{s.place_name}</span>
                      <span className="text-xs text-muted">
                        {s.city}, {s.country}
                        {s.episode ? ` · ${s.episode}` : ""}
                        {s.scene_note ? ` · ${s.scene_note}` : ""}
                      </span>
                    </ListLink>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
        <div className="lg:col-span-2">
          {/* Some titles have no cast on any source yet: show nothing rather than an empty box. */}
          {prod.people.length > 0 && (
            <Panel title={e.people}>
              <ul className="flex flex-wrap gap-2">
                {prod.people.map((p) => (
                  <li key={`${p.id}-${p.role}`}>
                    <ListLink href={starPath(lang, p.id, p.name)} className="inline-block rounded-full border border-line px-3 py-1.5 text-sm hover:border-accent">
                      {p.name}
                      <span className="ml-1 text-xs text-muted">{e.roles[p.role] ?? p.role}</span>
                    </ListLink>
                  </li>
                ))}
              </ul>
            </Panel>
          )}
        </div>
      </div>
    </ExploreFrame>
  );
}
