import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame, fill } from "@/components/ExploreParts";
import { GuessGame } from "@/components/GuessGame";
import { gameNumber, indiaDate, roundsFor } from "@/lib/guessr";
import { pageMeta } from "@/lib/meta";
import { SITE_URL } from "@/lib/site";

// A new game at midnight in India: rebuild at least every 5 minutes.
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
  const t = dict.guess;
  return (
    <ExploreFrame lang={lang} dict={dict} path="/guess">
      <section className="pt-6 pb-8">
        <p className="kicker">{fill(t.kicker, { n: gameNumber(date) })}</p>
        <h1 className="mt-2 font-display text-5xl font-semibold leading-[1.05] tracking-tight">{t.title}</h1>
        <p className="mt-4 max-w-2xl text-lg text-muted">{t.subtitle}</p>
      </section>
      <GuessGame date={date} rounds={roundsFor(date)} dict={dict} shareUrl={`${SITE_URL}/${lang}/guess`} />
    </ExploreFrame>
  );
}
