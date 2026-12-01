import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame } from "@/components/ExploreParts";
import { Wrapped } from "@/components/Wrapped";
import { pageMeta } from "@/lib/meta";

export async function generateMetadata({ params }: PageProps<"/[lang]/wrapped">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/wrapped", dict.wrapped.title, dict.wrapped.intro);
}

export default async function WrappedPage({ params }: PageProps<"/[lang]/wrapped">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  return (
    <ExploreFrame lang={lang} dict={dict} path="/wrapped">
      <section className="pt-6 pb-6">
        <h1 className="font-display text-4xl font-semibold tracking-tight sm:text-5xl">{dict.wrapped.title}</h1>
      </section>
      <Wrapped text={dict.wrapped} lang={lang} />
    </ExploreFrame>
  );
}
