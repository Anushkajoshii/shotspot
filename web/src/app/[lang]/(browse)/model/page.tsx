import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/dictionaries";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { fill } from "@/components/ExploreParts";
import { pageMeta } from "@/lib/meta";
import { getModelCard, pct } from "@/lib/modelCard";

const DOCS = "https://github.com/Anushkajoshii/shotspot/blob/main/docs/results.md";

export const revalidate = 300;

export async function generateMetadata({ params }: PageProps<"/[lang]/model">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const dict = await getDictionary(lang);
  return pageMeta(lang, "/model", dict.model.title, dict.model.subtitle);
}

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="border-l border-line py-1 pl-4">
      <p className="font-display text-4xl font-semibold tracking-tight">{value}</p>
      <p className="mt-1 text-sm text-muted">{label}</p>
      {note ? <p className="mt-1 text-xs text-muted">{note}</p> : null}
    </div>
  );
}

export default async function ModelCardPage({ params }: PageProps<"/[lang]/model">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const [dict, card] = await Promise.all([getDictionary(lang), getModelCard()]);
  const m = dict.model;
  const ev = card?.evaluation;
  const live = card?.live;

  return (
    <>
      <Header lang={lang} dict={dict} path="/model" />
      <main className="mx-auto w-full max-w-3xl px-4 pb-8 sm:px-6">
        <p className="kicker mt-8">{m.kicker}</p>
        <h1 className="mt-2 font-display text-5xl font-semibold leading-[1.05] tracking-tight">{m.title}</h1>
        <p className="mt-3 text-lg text-muted">{m.subtitle}</p>
        {!card ? (
          <p className="mt-8 rounded-xl border border-line p-5 text-sm text-muted">{m.unavailable}</p>
        ) : (
          <>
            <section className="mt-8">
              <p className="kicker">{m.version}</p>
              <p className="mt-1 break-all font-mono text-sm">{card.version}</p>
              <p className="mt-1 text-sm text-muted">{fill(m.index, { photos: card.photos.toLocaleString("en-IN"), places: card.places })}</p>
            </section>
            {ev ? (
              <section className="rule-double mt-10">
                <h2 className="font-display text-2xl font-semibold">{m.testTitle}</h2>
                <p className="mt-2 text-sm text-muted">{fill(m.testNote, { n: ev.test_photos ?? "–" })}</p>
                <div className="mt-6 grid grid-cols-1 gap-x-6 gap-y-6 sm:grid-cols-2">
                  <Stat label={m.top1} value={pct(ev["recall@1"])} />
                  <Stat label={m.top5} value={pct(ev["recall@5"])} />
                  <Stat
                    label={m.rightAnswers}
                    value={pct(ev.right_answers)}
                    note={ev.target_precision ? fill(m.rightNote, { target: `${Math.round(ev.target_precision * 100)}%` }) : undefined}
                  />
                  <Stat label={m.answered} value={pct(ev.known_answered)} />
                  <Stat label={m.unknown} value={pct(ev.unknown_caught)} />
                </div>
              </section>
            ) : null}
            <section className="rule-double mt-10">
              <h2 className="font-display text-2xl font-semibold">{m.liveTitle}</h2>
              {live ? (
                <div className="mt-6 grid grid-cols-1 gap-x-6 gap-y-6 sm:grid-cols-2">
                  <Stat label={m.searches} value={String(live.searches)} />
                  <Stat label={m.liveAnswered} value={pct(live.answered / live.searches)} />
                  <Stat
                    label={m.thumbs}
                    value={live.rated ? pct(live.thumbs_up / live.rated) : "–"}
                    note={live.rated ? `${live.thumbs_up} / ${live.rated}` : undefined}
                  />
                  <Stat label={m.latency} value={live.p50_latency_ms ? `${(live.p50_latency_ms / 1000).toFixed(1)} s` : "–"} />
                </div>
              ) : (
                <p className="mt-3 rounded-xl border border-line p-5 text-sm text-muted">{m.liveNone}</p>
              )}
            </section>
          </>
        )}
        <section className="rule-double mt-10">
          <h2 className="font-display text-2xl font-semibold">{m.limitsTitle}</h2>
          <ul className="mt-4 space-y-3">
            {m.limits.map((l) => (
              <li key={l} className="flex gap-3 border-b border-line pb-3">
                <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-accent" aria-hidden="true" />
                <span className="text-sm">{l}</span>
              </li>
            ))}
          </ul>
          <p className="mt-6 text-sm text-muted">
            {m.more}{" "}
            <a href={DOCS} rel="noopener noreferrer" className="text-accent underline">
              {m.docs}
            </a>
          </p>
        </section>
      </main>
      <Footer lang={lang} dict={dict} />
    </>
  );
}
