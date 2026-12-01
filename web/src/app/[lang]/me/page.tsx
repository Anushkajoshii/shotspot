import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame } from "@/components/ExploreParts";
import { MyShotSpot } from "@/components/MyShotSpot";

export async function generateMetadata({ params }: PageProps<"/[lang]/me">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return { title: dict.me.title, robots: { index: false } };
}

/** A signed-in person's bucket list, follows and what's new for them. */
export default async function Me({ params }: PageProps<"/[lang]/me">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  return (
    <ExploreFrame lang={lang} dict={dict} path="/me">
      <section className="mx-auto max-w-3xl pt-6 pb-8">
        <h1 className="mb-6 font-display text-4xl font-semibold tracking-tight">{dict.me.title}</h1>
        <MyShotSpot text={dict.me} lang={lang} />
      </section>
    </ExploreFrame>
  );
}
