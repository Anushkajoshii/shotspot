import { Suspense } from "react";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { Recognise } from "@/components/Recognise";
import { Feed } from "@/components/Feed";
import { getFeed } from "@/lib/supabase";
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
        <section className="mx-auto max-w-3xl pt-6 pb-10 text-center sm:pt-12">
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-accent">{dict.hero.eyebrow}</p>
          <h1 className="mt-4 font-display text-4xl font-semibold leading-[1.1] tracking-tight sm:text-6xl">
            {dict.hero.title}
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-lg text-muted">{dict.hero.subtitle}</p>
        </section>
        <div className="mx-auto max-w-4xl">
          <Recognise dict={dict} />
        </div>
        {/* The feed waits on the database; stream it so the upload box and the
            samples show at once, even when the server or database is cold. */}
        <Suspense fallback={<FeedSkeleton />}>
          <HomeFeed lang={lang} dict={dict} />
        </Suspense>
      </main>
      <Footer lang={lang} dict={dict} />
    </>
  );
}

async function HomeFeed({ lang, dict }: { lang: Locale; dict: Dictionary }) {
  const feed = await getFeed();
  return <Feed items={feed} text={{ ...dict.feed, types: dict.types }} lang={lang} />;
}

function FeedSkeleton() {
  return (
    <div className="mt-16 grid gap-3 sm:grid-cols-2 lg:grid-cols-3" aria-hidden="true">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="h-28 animate-pulse rounded-2xl bg-surface-2" />
      ))}
    </div>
  );
}
