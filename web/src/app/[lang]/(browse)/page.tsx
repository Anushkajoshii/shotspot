import { Suspense } from "react";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { Recognise } from "@/components/Recognise";
import { Feed } from "@/components/Feed";
import { CoverPhoto, InThisIssue, NumbersBand } from "@/components/Magazine";
import { getFeed } from "@/lib/supabase";
import { getModelCard } from "@/lib/modelCard";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

export default async function Home({ params }: PageProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);

  return (
    <>
      <Header lang={lang} dict={dict} />
      <main className="mx-auto w-full max-w-6xl px-4 pb-8 sm:px-6">
        <section className="grid grid-cols-1 gap-8 pt-8 pb-14 lg:grid-cols-12 lg:gap-12 lg:pt-14">
          <div className="flex flex-col justify-center lg:col-span-6">
            <p className="kicker">{dict.hero.eyebrow}</p>
            <h1 className="mt-4 font-display text-5xl font-semibold leading-[1.02] tracking-tight text-balance sm:text-6xl lg:text-7xl">
              {dict.hero.title}
            </h1>
            <p className="mt-6 max-w-xl text-lg leading-relaxed text-muted">{dict.hero.subtitle}</p>
            <ol className="mt-8 max-w-xl divide-y divide-line border-y border-line">
              {dict.hero.steps.map((s, i) => (
                <li key={s} className="flex items-baseline gap-4 py-3 text-sm">
                  <span className="font-display text-lg italic text-accent">{i + 1}</span>
                  {s}
                </li>
              ))}
            </ol>
            <a href="#find" className="mt-8 inline-flex w-fit items-center gap-2 bg-text px-6 py-3.5 text-sm font-semibold uppercase tracking-[0.12em] text-bg transition hover:bg-accent hover:text-accent-ink">
              {dict.hero.cta} <span aria-hidden="true">↓</span>
            </a>
          </div>
          <div className="lg:col-span-6">
            <CoverPhoto lang={lang} dict={dict} />
          </div>
        </section>

        <section id="find" aria-labelledby="find-title" className="rule-double scroll-mt-6">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <p className="kicker">{dict.find.kicker}</p>
              <h2 id="find-title" className="mt-2 font-display text-3xl font-semibold tracking-tight sm:text-4xl">{dict.find.title}</h2>
            </div>
            <p className="max-w-sm text-sm text-muted">{dict.find.note}</p>
          </div>
          <div className="mx-auto mt-8 max-w-4xl">
            <Recognise dict={dict} />
          </div>
        </section>

        <InThisIssue lang={lang} dict={dict} />

        {/* The numbers and the feed wait on the API and the database; stream them
            so the upload box shows at once, even when a server is cold. */}
        <Suspense fallback={null}>
          <HomeNumbers lang={lang} dict={dict} />
        </Suspense>
        <Suspense fallback={<FeedSkeleton />}>
          <HomeFeed lang={lang} dict={dict} />
        </Suspense>
      </main>
      <Footer lang={lang} dict={dict} />
    </>
  );
}

async function HomeNumbers({ lang, dict }: { lang: Locale; dict: Dictionary }) {
  const card = await getModelCard();
  return <NumbersBand lang={lang} dict={dict} release={card?.evaluation ?? null} places={card?.places ?? 0} />;
}

async function HomeFeed({ lang, dict }: { lang: Locale; dict: Dictionary }) {
  const feed = await getFeed();
  return <Feed items={feed} text={{ ...dict.feed, types: dict.types }} lang={lang} />;
}

function FeedSkeleton() {
  return (
    <div className="mt-16 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3" aria-hidden="true">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="h-28 animate-pulse bg-surface-2" />
      ))}
    </div>
  );
}
