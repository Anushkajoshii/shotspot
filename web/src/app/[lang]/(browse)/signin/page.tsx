import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame } from "@/components/ExploreParts";
import { SignInForm } from "@/components/SignInForm";

export async function generateMetadata({ params }: PageProps<"/[lang]/signin">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return { title: dict.signin.title, robots: { index: false } };
}

export default async function SignIn({ params, searchParams }: PageProps<"/[lang]/signin">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const dict = await getDictionary(lang);
  const q = await searchParams;
  const next = typeof q.next === "string" ? q.next : `/${lang}/me`;
  return (
    <ExploreFrame lang={lang} dict={dict} path="/signin">
      <section className="mx-auto max-w-md pt-6 pb-8">
        <h1 className="font-display text-4xl font-semibold tracking-tight">{dict.signin.title}</h1>
        <p className="mt-3 text-muted">{dict.signin.subtitle}</p>
        <div className="mt-6">
          <SignInForm
            text={dict.signin}
            next={next}
            linkError={q.error === "link"}
            google={process.env.NEXT_PUBLIC_AUTH_GOOGLE === "on"}
          />
        </div>
      </section>
    </ExploreFrame>
  );
}
