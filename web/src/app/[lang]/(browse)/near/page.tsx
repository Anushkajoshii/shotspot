import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame } from "@/components/ExploreParts";
import { NearMe } from "@/components/NearMe";
import { ListLink } from "@/components/ListLink";
import { pageMeta } from "@/lib/meta";

export async function generateMetadata({ params }: PageProps<"/[lang]/near">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/near", dict.near.title, dict.near.subtitle);
}

export default async function Near({ params }: PageProps<"/[lang]/near">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  return (
    <ExploreFrame lang={lang} dict={dict} path="/near">
      <section className="pt-6 pb-6">
        <h1 className="font-display text-4xl font-semibold tracking-tight sm:text-5xl">{dict.near.title}</h1>
        <p className="mt-3 max-w-2xl text-lg text-muted">{dict.near.subtitle}</p>
        <ListLink href={`/${lang}/camera`} className="mt-4 inline-block font-medium text-accent hover:text-accent-strong">
          📷 {dict.camera.open} →
        </ListLink>
      </section>
      <NearMe text={dict.near} lang={lang} />
    </ExploreFrame>
  );
}
