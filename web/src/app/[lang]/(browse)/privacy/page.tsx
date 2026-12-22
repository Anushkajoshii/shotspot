import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale, locales } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { ContactLine } from "@/components/ContactLine";
import { turnstileSiteKey } from "@/lib/turnstile";

export async function generateMetadata({ params }: PageProps<"/[lang]/privacy">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return {
    title: dict.privacy.title,
    alternates: {
      canonical: `/${lang}/privacy`,
      languages: Object.fromEntries(locales.map((l) => [l, `/${l}/privacy`])),
    },
  };
}

export default async function Privacy({ params }: PageProps<"/[lang]/privacy">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  const p = dict.privacy;

  return (
    <>
      <Header lang={lang} dict={dict} path="/privacy" />
      <main className="mx-auto w-full max-w-3xl px-4 pb-8 sm:px-6">
        <h1 className="mt-6 font-display text-4xl font-semibold">{p.title}</h1>
        <p className="mt-2 text-sm text-muted">{p.updated}</p>
        <p className="mt-6 text-lg">{p.intro}</p>
        <ul className="mt-6 space-y-4">
          {[...p.points, ...(turnstileSiteKey() ? [p.turnstile] : [])].map((point) => (
            <li key={point} className="flex gap-3 rounded-2xl border border-line bg-surface p-4">
              <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-accent" aria-hidden="true" />
              <span>{point}</span>
            </li>
          ))}
        </ul>
        <p className="mt-8 text-sm text-muted">{p.credits}</p>
        <p className="mt-2 text-sm text-muted">
          {p.contact} <ContactLine text={dict.contact} />
        </p>
      </main>
      <Footer lang={lang} dict={dict} />
    </>
  );
}
