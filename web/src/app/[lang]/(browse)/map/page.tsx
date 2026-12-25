import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { FilmMap } from "@/components/FilmMap";
import { MapFrame } from "@/components/MapFrame";
import { pageMeta } from "@/lib/meta";
import { getFilmMap } from "@/lib/supabase";

export async function generateMetadata({ params }: PageProps<"/[lang]/map">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/map", dict.map.metaTitle, dict.map.metaDescription);
}

export default async function MapPage({ params }: PageProps<"/[lang]/map">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  const data = await getFilmMap();
  return (
    <MapFrame lang={lang} dict={dict} path="/map">
      {data
        ? <FilmMap data={data} lang={lang} dict={dict} />
        : <p className="p-6 text-muted">{dict.map.unavailable}</p>}
    </MapFrame>
  );
}
