import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame } from "@/components/ExploreParts";
import { CameraView } from "@/components/CameraView";
import { pageMeta } from "@/lib/meta";

export async function generateMetadata({ params }: PageProps<"/[lang]/camera">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/camera", dict.camera.title, dict.camera.subtitle);
}

export default async function Camera({ params }: PageProps<"/[lang]/camera">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  return (
    <ExploreFrame lang={lang} dict={dict} path="/camera" back={{ href: `/${lang}/near`, label: dict.nav.near }}>
      <section className="pt-4 pb-6">
        <h1 className="font-display text-4xl font-semibold tracking-tight sm:text-5xl">{dict.camera.title}</h1>
        <p className="mt-3 max-w-2xl text-lg text-muted">{dict.camera.subtitle}</p>
      </section>
      <CameraView text={dict.camera} lang={lang} />
    </ExploreFrame>
  );
}
