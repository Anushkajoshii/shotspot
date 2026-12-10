import type { Metadata } from "next";
import { ListLink } from "@/components/ListLink";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { CoverageKey, ExploreFrame, fill } from "@/components/ExploreParts";
import { TrailMapLazy } from "@/components/TrailMapLazy";
import { FollowButton } from "@/components/MineButtons";
import { AskBox } from "@/components/AskBox";
import { coverage, placePath, slugify, type CitySummary, type Coverage } from "@/lib/explore";
import { pageMeta } from "@/lib/meta";
import { getCities, getCityPlaces } from "@/lib/supabase";

/** "los-angeles" -> the city's summary, from the list of known cities only. */
async function findCity(slug: string): Promise<CitySummary | null> {
  const cities = await getCities();
  return cities?.find((c) => slugify(c.city) === slug) ?? null;
}

export async function generateMetadata({ params }: PageProps<"/[lang]/explore/[city]">): Promise<Metadata> {
  const { lang, city } = await params;
  if (!isLocale(lang)) return {};
  const [dict, found] = await Promise.all([getDictionary(lang), findCity(city)]);
  if (!found) return {};
  const title = fill(dict.explore.cityTitle, { city: found.city });
  return pageMeta(lang, `/explore/${city}`, title, fill(dict.explore.citySubtitle, { places: found.places, shots: found.shots }));
}

export default async function City({ params }: PageProps<"/[lang]/explore/[city]">) {
  const { lang, city } = await params;
  if (!isLocale(lang)) notFound();
  const [dict, found] = await Promise.all([getDictionary(lang), findCity(city)]);
  if (!found) notFound();
  const places = (await getCityPlaces(found.city)) ?? [];
  const e = dict.explore;
  // Places with something filmed there first; the rest after.
  const byFilmed = [...places].sort((a, b) => b.productions.length - a.productions.length || b.popularity - a.popularity);
  // How well photo search knows each spot (from the live index); shown only
  // once the city has been counted. City- and area-level places have no
  // single view to photograph, so they get no verdict.
  const sorted = byFilmed.map((p) => ({ ...p, tone: p.precision === "spot" ? coverage(p.index_photos) : null }));
  const counts: Record<Coverage, number> = { known: 0, some: 0, few: 0 };
  for (const p of sorted) if (p.tone) counts[p.tone] += 1;
  const counted = counts.known + counts.some + counts.few > 0;

  return (
    <ExploreFrame lang={lang} dict={dict} path={`/explore/${city}`}>
      <section className="pt-4 pb-6">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent">{found.country}</p>
        <h1 className="mt-2 font-display text-4xl font-semibold tracking-tight sm:text-5xl">
          {fill(e.cityTitle, { city: found.city })}
        </h1>
        <p className="mt-2 text-muted">{fill(e.citySubtitle, { places: found.places, shots: found.shots })}</p>
        <div className="mt-4">
          <FollowButton target={{ city: found.city }} text={dict.mine} lang={lang} />
        </div>
      </section>
      <AskBox text={dict.ask} lang={lang} />
      {sorted.length === 0 ? (
        <p className="rounded-xl border border-line p-5 text-sm text-muted">{e.noPlaces}</p>
      ) : (
        <>
          <TrailMapLazy
            label={fill(e.mapOf, { name: found.city })}
            points={sorted.slice(0, 300).map((p) => ({
              id: p.place_id,
              name: p.name,
              lat: p.lat,
              lon: p.lon,
              href: placePath(lang, p.place_id, p.name),
              label:
                [p.productions.length ? fill(e.scenes, { n: p.productions.length }) : null, p.tone && e.coverage[p.tone]]
                  .filter(Boolean)
                  .join(" · ") || undefined,
              tone: p.tone ?? undefined,
            }))}
          />
          {counted && <CoverageKey counts={counts} text={e.coverage} />}
          <ul className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {sorted.map((p) => (
              <li key={p.place_id}>
                <ListLink
                  href={placePath(lang, p.place_id, p.name)}
                  className="block h-full rounded-2xl border border-line bg-surface p-4 shadow-card hover:border-accent"
                >
                  <h2 className="truncate font-semibold">{p.name}</h2>
                  {p.tone && <p className="mt-0.5 text-xs font-medium text-muted">{e.coverage[p.tone]}</p>}
                  <p className="mt-1 line-clamp-2 text-sm text-muted">
                    {p.productions.length
                      ? p.productions.slice(0, 3).map((x) => x.title).join(" · ")
                      : e.nothingFilmed}
                  </p>
                </ListLink>
              </li>
            ))}
          </ul>
        </>
      )}
    </ExploreFrame>
  );
}
