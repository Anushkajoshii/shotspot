import type { Metadata } from "next";
import { ListLink } from "@/components/ListLink";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame, fill } from "@/components/ExploreParts";
import { AskBox } from "@/components/AskBox";
import { cityPath, sortCities } from "@/lib/explore";
import { pageMeta } from "@/lib/meta";
import { getCities } from "@/lib/supabase";

export async function generateMetadata({ params }: PageProps<"/[lang]/explore">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/explore", dict.explore.title, dict.explore.subtitle);
}

export default async function Explore({ params }: PageProps<"/[lang]/explore">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const [dict, cities] = await Promise.all([getDictionary(lang), getCities()]);
  const e = dict.explore;

  return (
    <ExploreFrame lang={lang} dict={dict} path="/explore">
      <section className="pt-6 pb-8">
        <h1 className="font-display text-4xl font-semibold tracking-tight sm:text-5xl">{e.title}</h1>
        <p className="mt-3 max-w-2xl text-lg text-muted">{e.subtitle}</p>
      </section>
      <AskBox text={dict.ask} lang={lang} />
      {cities === null ? (
        <p className="rounded-xl border border-line p-5 text-sm text-muted">{e.unavailable}</p>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {sortCities(cities).map((c) => (
            <li key={c.city}>
              <ListLink
                href={cityPath(lang, c.city)}
                className="block rounded-3xl border border-line bg-surface p-6 shadow-card transition-colors hover:border-accent"
              >
                <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent">{c.country}</p>
                <h2 className="mt-2 font-display text-2xl font-semibold">{c.city}</h2>
                <p className="mt-2 text-sm text-muted">
                  {fill(e.places, { n: c.places })} · {fill(e.scenes, { n: c.shots })}
                </p>
              </ListLink>
            </li>
          ))}
        </ul>
      )}
    </ExploreFrame>
  );
}
