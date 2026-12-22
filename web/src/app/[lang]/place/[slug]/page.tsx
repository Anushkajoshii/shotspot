import type { Metadata } from "next";
import { ListLink } from "@/components/ListLink";
import { notFound } from "next/navigation";
import { Directions } from "@/components/Directions";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame, Panel, PrecisionNote, ProductionList, fill } from "@/components/ExploreParts";
import { TrailMapLazy } from "@/components/TrailMapLazy";
import { SaveButton } from "@/components/MineButtons";
import { cityPath, formatDistance, idFromSlug, placePath, safeUrl, titlePath } from "@/lib/explore";
import { pageMeta } from "@/lib/meta";
import { getPlace, getWorkList } from "@/lib/supabase";
import { PhotoWanted } from "@/components/PhotoWanted";
import { JsonLd } from "@/components/JsonLd";
import { placeJsonLd } from "@/lib/structuredData";
import { SITE_URL } from "@/lib/site";

export async function generateMetadata({ params }: PageProps<"/[lang]/place/[slug]">): Promise<Metadata> {
  const { lang, slug } = await params;
  const id = idFromSlug(slug);
  if (!isLocale(lang) || id === null) return {};
  const [dict, place] = await Promise.all([getDictionary(lang), getPlace(id)]);
  if (!place) return {};
  const path = placePath(lang, place.id, place.name).slice(lang.length + 1);
  return pageMeta(lang, path, `${place.name}, ${place.city}`, fill(dict.explore.placeMeta, { name: place.name, city: place.city }));
}

export default async function Place({ params }: PageProps<"/[lang]/place/[slug]">) {
  const { lang, slug } = await params;
  const id = idFromSlug(slug);
  if (!isLocale(lang) || id === null) notFound();
  const [dict, place, work] = await Promise.all([getDictionary(lang), getPlace(id), getWorkList()]);
  if (!place) notFound();
  const e = dict.explore;
  const thin = work?.thin.find((t) => t.id === place.id);
  const photoUrl = safeUrl(place.photo?.url);
  const path = placePath(lang, place.id, place.name).slice(lang.length + 1);

  return (
    <ExploreFrame lang={lang} dict={dict} path={path} back={{ href: cityPath(lang, place.city), label: place.city }}>
      <JsonLd
        data={placeJsonLd(
          place,
          `${SITE_URL}/${lang}${path}`,
          place.productions.map((p) => ({ title: p.title, url: `${SITE_URL}${titlePath(lang, p.id, p.title)}` })),
        )}
      />
      <section className="pt-4 pb-6">
        <h1 className="font-display text-4xl font-semibold tracking-tight sm:text-5xl">{place.name}</h1>
        <p className="mt-2 text-muted">{place.city}, {place.country}</p>
        <PrecisionNote precision={place.precision} dict={dict} />
        <div className="mt-4">
          <SaveButton place={{ id: place.id, name: place.name, city: place.city }} text={dict.mine} />
        </div>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <div className="flex flex-col gap-6 lg:col-span-3">
          {thin && <PhotoWanted count={thin.index_photos} lang={lang} dict={dict} />}
          {photoUrl && place.photo && (
            <figure className="overflow-hidden rounded-3xl border border-line bg-surface-2">
              {/* eslint-disable-next-line @next/next/no-img-element -- credited Wikimedia Commons photo */}
              <img
                src={photoUrl}
                alt={place.name}
                width={960}
                height={600}
                fetchPriority="high"
                crossOrigin="anonymous"
                referrerPolicy="no-referrer"
                className="aspect-[16/10] w-full object-cover"
              />
              <figcaption className="px-4 py-2 text-xs text-muted">
                {safeUrl(place.photo.source_url) ? (
                  <a href={safeUrl(place.photo.source_url)!} rel="noopener noreferrer" className="underline decoration-line underline-offset-2 hover:text-text">
                    {fill(e.photoBy, { author: place.photo.author })}
                  </a>
                ) : fill(e.photoBy, { author: place.photo.author })}
                {" · "}
                {safeUrl(place.photo.licence_url) ? (
                  <a href={safeUrl(place.photo.licence_url)!} rel="noopener noreferrer license" className="underline decoration-line underline-offset-2 hover:text-text">
                    {place.photo.licence}
                  </a>
                ) : place.photo.licence}
              </figcaption>
            </figure>
          )}
          <TrailMapLazy
            load="tap"
            showLabel={e.showMap}
            label={fill(e.mapOf, { name: place.name })}
            points={[{ id: place.id, name: place.name, lat: place.lat, lon: place.lon }]}
          />
          <Directions lat={place.lat} lon={place.lon} name={place.name} text={dict.directions} />
          <div className="flex flex-wrap gap-4 text-sm">
            {safeUrl(place.source_url) && (
              <a href={safeUrl(place.source_url)!} rel="noopener noreferrer" className="text-muted hover:text-text">{e.moreInfo} ↗</a>
            )}
          </div>
        </div>

        <div className="flex flex-col gap-6 lg:col-span-2">
          <Panel title={e.filmedHere}>
            <ProductionList items={place.productions} lang={lang} dict={dict} empty={e.nothingFilmed} />
            <ListLink
              href={`/${lang}/add?${new URLSearchParams({ place: place.name, city: place.city })}`}
              className="mt-3 inline-block text-sm font-medium text-accent hover:text-accent-strong"
            >
              {dict.add.cta} →
            </ListLink>
          </Panel>
          {place.nearby.length > 0 && (
            <Panel title={e.nearby}>
              <ul className="divide-y divide-line">
                {place.nearby.map((n) => (
                  <li key={n.id}>
                    <ListLink href={placePath(lang, n.id, n.name)} className="flex items-center justify-between gap-3 py-2.5 hover:text-accent">
                      <span className="truncate">{n.name}</span>
                      <span className="shrink-0 text-xs tabular-nums text-muted">{formatDistance(n.distance_m)}</span>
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
