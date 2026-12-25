import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { GuessGame } from "@/components/GuessGame";
import { MapFrame } from "@/components/MapFrame";
import { gameData } from "@/lib/filmMap";
import { indiaDate, roundsFor } from "@/lib/guessr";
import { pageMeta } from "@/lib/meta";
import { SITE_URL } from "@/lib/site";
import { getFilmMap } from "@/lib/supabase";

// A new daily game at midnight in India: rebuild at least every 5 minutes.
export const revalidate = 300;

export async function generateMetadata({ params }: PageProps<"/[lang]/guess">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/guess", dict.guess.metaTitle, dict.guess.metaDescription);
}

export default async function Guess({ params }: PageProps<"/[lang]/guess">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  const date = indiaDate();
  // Without the database the photo games still work; only the film names are missing.
  const { spots, films } = gameData((await getFilmMap()) ?? { places: [], films: [], citywide: [] });
  return (
    <MapFrame lang={lang} dict={dict} path="/guess">
      <GuessGame date={date} rounds={roundsFor(date)} spots={spots} films={films} lang={lang} dict={dict} shareUrl={`${SITE_URL}/${lang}/guess`} />
    </MapFrame>
  );
}
