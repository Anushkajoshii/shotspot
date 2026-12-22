import type { Metadata } from "next";
import { ListLink } from "@/components/ListLink";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame, Panel, ProductionList, fill } from "@/components/ExploreParts";
import { TrailMapLazy } from "@/components/TrailMapLazy";
import { FollowButton } from "@/components/MineButtons";
import { idFromSlug, placePath, safeUrl, starPath, titlePath, trailPoints, cityPath, HOME_CITY } from "@/lib/explore";
import { pageMeta } from "@/lib/meta";
import { getPerson, getPersonTrail } from "@/lib/supabase";

export async function generateMetadata({ params }: PageProps<"/[lang]/star/[slug]">): Promise<Metadata> {
  const { lang, slug } = await params;
  const id = idFromSlug(slug);
  if (!isLocale(lang) || id === null) return {};
  const [dict, person] = await Promise.all([getDictionary(lang), getPerson(id)]);
  if (!person) return {};
  return pageMeta(
    lang,
    starPath(lang, person.id, person.name).slice(lang.length + 1),
    fill(dict.explore.starTrail, { name: person.name }),
    fill(dict.explore.starMeta, { name: person.name }),
  );
}

export default async function Star({ params }: PageProps<"/[lang]/star/[slug]">) {
  const { lang, slug } = await params;
  const id = idFromSlug(slug);
  if (!isLocale(lang) || id === null) notFound();
  const [dict, person, trail] = await Promise.all([getDictionary(lang), getPerson(id), getPersonTrail(id)]);
  if (!person) notFound();
  const e = dict.explore;
  const stops = trail ?? [];
  const points = trailPoints(stops);
  const hasEvents = stops.some((s) => s.kind && s.kind !== "shot");
  const path = starPath(lang, person.id, person.name).slice(lang.length + 1);

  return (
    <ExploreFrame lang={lang} dict={dict} path={path} back={{ href: cityPath(lang, HOME_CITY), label: e.allCities }}>
      <section className="pt-4 pb-6">
        <h1 className="font-display text-4xl font-semibold tracking-tight sm:text-5xl">
          {fill(e.starTrail, { name: person.name })}
        </h1>
        <div className="mt-3">
          <FollowButton target={{ person_id: person.id }} text={dict.mine} lang={lang} />
        </div>
        {safeUrl(person.source_url) && (
          <a href={safeUrl(person.source_url)!} rel="noopener noreferrer" className="mt-3 inline-block text-sm text-muted hover:text-text">
            {e.moreInfo} ↗
          </a>
        )}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <div className="flex flex-col gap-6 lg:col-span-3">
          {points.length > 0 && (
            <TrailMapLazy
              load="tap"
              showLabel={e.showMap}
              label={fill(e.mapOf, { name: person.name })}
              points={points.map((p) => ({ ...p, href: placePath(lang, p.id, p.name) }))}
            />
          )}
          <Panel title={e.trailTitle}>
            {stops.length === 0 ? (
              <p className="text-sm text-muted">{e.starEmpty}</p>
            ) : (
              <ul className="divide-y divide-line">
                {stops.map((s, i) => (
                  <li key={`${s.kind}-${s.place_id}-${s.production_id ?? s.event_date}-${i}`} className="py-2.5">
                    <ListLink href={placePath(lang, s.place_id, s.place_name)} className="block truncate font-medium hover:text-accent">
                      {s.place_name}
                    </ListLink>
                    <span className="text-xs text-muted">
                      {s.city}
                      {s.kind === "shot" && s.production_id && s.title ? (
                        <>
                          {" · "}
                          <ListLink href={titlePath(lang, s.production_id, s.title)} className="hover:text-text">{s.title}</ListLink>
                        </>
                      ) : null}
                      {s.kind && s.kind !== "shot" ? ` · ${e.events[s.kind as keyof typeof e.events] ?? s.kind}${s.event_date ? ` · ${s.event_date}` : ""}` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            {hasEvents && <p className="mt-3 text-xs text-muted">{e.eventNote}</p>}
          </Panel>
        </div>
        <div className="lg:col-span-2">
          <Panel title={e.starProductions}>
            <ProductionList items={person.productions} lang={lang} dict={dict} empty={e.starEmpty} />
          </Panel>
        </div>
      </div>
    </ExploreFrame>
  );
}
