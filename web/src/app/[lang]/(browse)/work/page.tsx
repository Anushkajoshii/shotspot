import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { ExploreFrame, fill } from "@/components/ExploreParts";
import { ListLink } from "@/components/ListLink";
import { placePath, titlePath } from "@/lib/explore";
import { pageMeta } from "@/lib/meta";
import { getWorkList } from "@/lib/supabase";

export async function generateMetadata({ params }: PageProps<"/[lang]/work">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/work", dict.work.metaTitle, dict.work.metaDescription);
}

/** "Complete the map": the gaps, so visitors can fill them (build plan M15). */
export default async function Work({ params }: PageProps<"/[lang]/work">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const [dict, list] = await Promise.all([getDictionary(lang), getWorkList()]);
  const w = dict.work;
  const count = (n: number) => (n === 0 ? w.none : n === 1 ? w.photo : fill(w.photos, { n }));

  return (
    <ExploreFrame lang={lang} dict={dict} path="/work">
      <section className="pt-6 pb-10">
        <p className="kicker">{w.kicker}</p>
        <h1 className="mt-2 font-display text-5xl font-semibold leading-[1.05] tracking-tight">{w.title}</h1>
        <p className="mt-4 max-w-2xl text-lg text-muted">{w.subtitle}</p>
      </section>
      {!list ? (
        <p className="border border-line p-5 text-sm text-muted">{w.unavailable}</p>
      ) : (
        <div className="grid grid-cols-1 gap-12 lg:grid-cols-2">
          <section aria-labelledby="thin-title" className="rule-double">
            <h2 id="thin-title" className="font-display text-3xl font-semibold tracking-tight">
              {w.thinTitle} <span className="text-muted">({list.thin.length})</span>
            </h2>
            <p className="mt-2 text-sm text-muted">{w.thinNote}</p>
            <ol className="mt-4 divide-y divide-line">
              {list.thin.map((t) => (
                <li key={t.id} className="flex items-baseline justify-between gap-4 py-2.5">
                  <ListLink href={placePath(lang, t.id, t.name)} className="min-w-0 truncate font-display text-lg font-semibold hover:text-accent">
                    {t.name}
                  </ListLink>
                  <span className={`shrink-0 text-xs ${t.index_photos === 0 ? "font-semibold text-accent" : "text-muted"}`}>
                    {count(t.index_photos)}
                  </span>
                </li>
              ))}
            </ol>
          </section>
          <section aria-labelledby="films-title" className="rule-double">
            <h2 id="films-title" className="font-display text-3xl font-semibold tracking-tight">
              {w.filmsTitle} <span className="text-muted">({list.films.length})</span>
            </h2>
            <p className="mt-2 text-sm text-muted">{w.filmsNote}</p>
            <ol className="mt-4 divide-y divide-line">
              {list.films.map((f) => (
                <li key={f.id} className="flex items-baseline justify-between gap-4 py-2.5">
                  <ListLink href={titlePath(lang, f.id, f.title)} className="min-w-0 truncate hover:text-accent">
                    <span className="font-display text-lg font-semibold">{f.title}</span>
                    {f.year ? <span className="text-sm text-muted"> · {f.year}</span> : null}
                  </ListLink>
                  <ListLink
                    href={`/${lang}/add?title=${encodeURIComponent(f.title)}&city=Mumbai`}
                    className="shrink-0 text-[11px] font-semibold uppercase tracking-[0.12em] text-accent hover:text-accent-strong"
                  >
                    {w.addSpot} →
                  </ListLink>
                </li>
              ))}
            </ol>
          </section>
        </div>
      )}
    </ExploreFrame>
  );
}
