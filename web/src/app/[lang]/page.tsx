import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { Recognise } from "@/components/Recognise";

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
      </main>
      <Footer lang={lang} dict={dict} />
    </>
  );
}
