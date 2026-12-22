import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale, locales } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { ContactLine } from "@/components/ContactLine";

export async function generateMetadata({ params }: PageProps<"/[lang]/terms">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return {
    title: dict.terms.title,
    alternates: {
      canonical: `/${lang}/terms`,
      languages: Object.fromEntries(locales.map((l) => [l, `/${l}/terms`])),
    },
  };
}

export default async function Terms({ params }: PageProps<"/[lang]/terms">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  const t = dict.terms;

  return (
    <>
      <Header lang={lang} dict={dict} path="/terms" />
      <main className="mx-auto w-full max-w-3xl px-4 pb-8 sm:px-6">
        <h1 className="mt-6 font-display text-4xl font-semibold">{t.title}</h1>
        <p className="mt-2 text-sm text-muted">{t.updated}</p>
        <p className="mt-6 text-lg">{t.intro}</p>
        {t.sections.map((s) => (
          <section key={s.heading} className="mt-8">
            <h2 className="font-display text-2xl font-semibold">{s.heading}</h2>
            {s.body.map((para) => (
              <p key={para} className="mt-3">{para}</p>
            ))}
          </section>
        ))}
        <section id="contact" className="mt-8 scroll-mt-24">
          <h2 className="font-display text-2xl font-semibold">{t.contactHeading}</h2>
          <p className="mt-3">{t.contactBody}</p>
          <p className="mt-3">
            <ContactLine text={dict.contact} />
          </p>
        </section>
      </main>
      <Footer lang={lang} dict={dict} />
    </>
  );
}
