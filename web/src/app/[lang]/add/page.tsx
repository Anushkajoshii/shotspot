import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame } from "@/components/ExploreParts";
import { AddSpotForm } from "@/components/AddSpotForm";
import { pageMeta } from "@/lib/meta";

export async function generateMetadata({ params }: PageProps<"/[lang]/add">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/add", dict.add.title, dict.add.subtitle);
}

/** "I know a spot!": suggestions wait for a person to review them. */
export default async function AddSpot({ params, searchParams }: PageProps<"/[lang]/add">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  const q = await searchParams;
  const pick = (k: string) => (typeof q[k] === "string" ? (q[k] as string).slice(0, 200) : undefined);

  return (
    <ExploreFrame lang={lang} dict={dict} path="/add">
      <section className="mx-auto max-w-2xl pt-6 pb-8">
        <h1 className="font-display text-4xl font-semibold tracking-tight sm:text-5xl">{dict.add.title}</h1>
        <p className="mt-3 text-lg text-muted">{dict.add.subtitle}</p>
        <div className="mt-8">
          <AddSpotForm text={dict.add} defaults={{ production: pick("title"), place: pick("place"), city: pick("city") }} />
        </div>
      </section>
    </ExploreFrame>
  );
}
