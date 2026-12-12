import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame } from "@/components/ExploreParts";
import { TripPlanner } from "@/components/TripPlanner";
import { HOME_CITY } from "@/lib/explore";
import { pageMeta } from "@/lib/meta";
import { getCityPlaces } from "@/lib/supabase";
import type { TripPlace } from "@/lib/trips";

export async function generateMetadata({ params }: PageProps<"/[lang]/trips">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/trips", dict.trips.metaTitle, dict.trips.metaDescription);
}

export default async function Trips({ params }: PageProps<"/[lang]/trips">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const [dict, rows] = await Promise.all([getDictionary(lang), getCityPlaces(HOME_CITY)]);
  // Spots only: a whole neighbourhood or the city isn't somewhere to walk to.
  const places: TripPlace[] = (rows ?? [])
    .filter((p) => p.precision === "spot")
    .map((p) => ({ id: p.place_id, name: p.name, lat: p.lat, lon: p.lon, films: p.productions.length, popularity: p.popularity }));
  const t = dict.trips;
  const gateway = places.find((p) => p.name === "Gateway of India");
  const defaultStart = (gateway ?? [...places].sort((a, b) => b.films - a.films)[0])?.id;

  return (
    <ExploreFrame lang={lang} dict={dict} path="/trips">
      <section className="pt-6 pb-8">
        <p className="kicker">{t.kicker}</p>
        <h1 className="mt-2 font-display text-5xl font-semibold leading-[1.05] tracking-tight">{t.title}</h1>
        <p className="mt-4 max-w-2xl text-lg text-muted">{t.subtitle}</p>
      </section>
      {defaultStart === undefined ? (
        <p className="border border-line p-5 text-sm text-muted">{dict.work.unavailable}</p>
      ) : (
        <TripPlanner places={places} defaultStart={defaultStart} lang={lang} dict={dict} />
      )}
    </ExploreFrame>
  );
}
