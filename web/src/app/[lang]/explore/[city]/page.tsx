import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame, fill } from "@/components/ExploreParts";
import { CityExplorer } from "@/components/CityExplorer";
import { FollowButton } from "@/components/MineButtons";
import { AskBox } from "@/components/AskBox";
import { coverage, slugify, type CitySummary } from "@/lib/explore";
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
        <CityExplorer places={sorted} city={found.city} lang={lang} dict={dict} />
      )}
    </ExploreFrame>
  );
}
