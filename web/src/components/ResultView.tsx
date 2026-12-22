"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { ListLink } from "./ListLink";
import { FeedbackButtons } from "./FeedbackButtons";
import { Directions } from "./Directions";
import { usePathname } from "next/navigation";
import { confidenceLabel, type RecogniseResult } from "@/lib/api";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import { placePath, titlePath } from "@/lib/explore";
import type { ProductionType } from "@/lib/feed";
import { FrameFilmNote } from "./FrameFilmNote";

// The map library is large; load it only when there's a result to show.
const SpotMap = dynamic(() => import("./SpotMap").then((m) => m.SpotMap), {
  ssr: false,
  loading: () => <div className="h-72 animate-pulse rounded-2xl bg-surface-2 sm:h-96" />,
});

/** How many titles a result lists before "and N more". */
const SHOW = 8;

interface LiveFilms {
  place_id: number;
  productions: { id: number; title: string; type: ProductionType; year: number | null }[];
}

/** The live list: still loading, loaded, or unavailable after a retry. */
type Live = "loading" | "failed" | LiveFilms;

/**
 * Titles filmed at the place, from the live database: the same query as the
 * place page (place_detail). The model's own list only changes with a model
 * release, so a place can have films the model doesn't know about yet. Until
 * this answers, the card never says "no productions". It tries twice.
 */
function useLiveFilms(qid: string | null): Live {
  // Remember which place an answer is for, so a new place starts as "loading".
  const [answer, setAnswer] = useState<{ qid: string; live: LiveFilms | "failed" } | null>(null);
  useEffect(() => {
    if (!qid) return;
    const ctrl = new AbortController();
    const get = () =>
      fetch(`/api/place-films?qid=${encodeURIComponent(qid)}`, { signal: ctrl.signal })
        .then((r) => (r.ok ? r.json() : null))
        .then((data: LiveFilms | null) => (data && Array.isArray(data.productions) ? data : null))
        .catch(() => null);
    (async () => {
      let data = await get();
      if (!data && !ctrl.signal.aborted) {
        await new Promise((r) => setTimeout(r, 1500));
        data = await get();
      }
      if (!ctrl.signal.aborted) setAnswer({ qid, live: data ?? "failed" });
    })();
    return () => ctrl.abort();
  }, [qid]);
  if (!qid) return "failed";
  return answer?.qid === qid ? answer.live : "loading";
}

const fill = (text: string, vars: Record<string, string | number>) =>
  text.replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? ""));

export function ResultView({ dict, result, preview, onReset }: {
  dict: Dictionary;
  result: RecogniseResult;
  preview: string;
  onReset: () => void;
}) {
  const place = result.place!;
  const label = confidenceLabel(result.confidence);
  const pct = Math.round(result.confidence * 100);
  const more = result.productions_total - result.productions.length;
  const lang = (usePathname()?.split("/")[1] || "en") as Locale;
  const live = useLiveFilms(place.wikidata_qid);
  const addLink = `/${lang}/add?${new URLSearchParams({ place: place.name, city: place.city })}`;

  return (
    <article className="flex flex-col gap-6">
      <div className="border-t-[3px] border-text bg-surface p-5 sm:p-8">
        <p className="kicker">{dict.result.found}</p>
        <h2 className="mt-2 font-display text-4xl font-semibold leading-[1.05] tracking-tight sm:text-5xl">{place.name}</h2>
        <p className="mt-1 text-muted">{place.city}, {place.country}</p>

        <div className="mt-5 max-w-sm">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium">{dict.result[label]}</span>
            <span className="tabular-nums text-muted">{dict.result.confidence} {pct}%</span>
          </div>
          <div className="mt-2 h-1.5 overflow-hidden bg-surface-2" role="meter"
               aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label={dict.result.confidence}>
            <div className="h-full bg-accent" style={{ width: `${pct}%` }} />
          </div>
          {result.used_gps && <p className="mt-2 text-xs text-teal">{dict.result.usedGps}</p>}
          <FeedbackButtons uploadId={result.upload_id} text={dict.feedback} />
          <FrameFilmNote uploadId={result.upload_id} text={dict.frameFilm} />
        </div>

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Figure src={preview} caption={dict.result.yourPhoto} />
          {place.photo && (
            <Figure
              src={place.photo.url}
              caption={dict.result.reference}
              credit={
                <>
                  <a href={place.photo.source_url} rel="noopener noreferrer" className="underline decoration-line underline-offset-2 hover:text-text">
                    {fill(dict.result.photoBy, { author: place.photo.author })}
                  </a>
                  {" · "}
                  {place.photo.licence_url ? (
                    <a href={place.photo.licence_url} rel="noopener noreferrer license" className="underline decoration-line underline-offset-2 hover:text-text">
                      {place.photo.licence}
                    </a>
                  ) : place.photo.licence}
                </>
              }
            />
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <section className="border-t border-text pt-4 lg:col-span-2">
          <h3 className="font-display text-2xl font-semibold italic">{dict.result.productionsTitle}</h3>
          {typeof live === "object" && live.productions.length > 0 ? (
            <ul className="mt-3 divide-y divide-line">
              {live.productions.slice(0, SHOW).map((p) => (
                <li key={p.id} className="py-2.5">
                  <ListLink href={titlePath(lang, p.id, p.title)} className="block min-w-0 hover:text-accent">
                    <span className="block truncate font-display text-lg font-semibold">{p.title}</span>
                    <span className="text-xs text-muted">{dict.types[p.type]}{p.year ? ` · ${p.year}` : ""}</span>
                  </ListLink>
                </li>
              ))}
              <li className="py-2.5 text-sm">
                <ListLink href={placePath(lang, live.place_id, place.name)} className="font-medium text-accent hover:text-accent-strong">
                  {live.productions.length > SHOW
                    ? `${fill(dict.result.productionsMore, { n: live.productions.length - SHOW })} · `
                    : ""}
                  {fill(dict.result.placePage, { place: place.name })} →
                </ListLink>
              </li>
            </ul>
          ) : result.productions.length > 0 ? (
            <ul className="mt-3 divide-y divide-line">
              {result.productions.map((p) => (
                <li key={`${p.wikidata_qid ?? p.title}-${p.year}`} className="flex items-center justify-between gap-3 py-2.5">
                  <span className="min-w-0">
                    <span className="block truncate font-display text-lg font-semibold">{p.title}</span>
                    <span className="text-xs text-muted">{dict.types[p.type]}{p.year ? ` · ${p.year}` : ""}</span>
                  </span>
                  {p.wikidata_qid && (
                    <a href={`https://www.wikidata.org/wiki/${p.wikidata_qid}`} rel="noopener noreferrer"
                       className="shrink-0 text-xs text-muted hover:text-text" aria-label={`${p.title} on Wikidata`}>↗</a>
                  )}
                </li>
              ))}
              {more > 0 && <li className="py-2.5 text-sm text-muted">{fill(dict.result.productionsMore, { n: more })}</li>}
            </ul>
          ) : live === "loading" ? (
            <div role="status" className="mt-3 space-y-2" aria-label={dict.result.loadingProductions}>
              <div className="h-4 w-2/3 animate-pulse rounded bg-surface-2" />
              <div className="h-4 w-1/2 animate-pulse rounded bg-surface-2" />
              <div className="h-4 w-3/5 animate-pulse rounded bg-surface-2" />
            </div>
          ) : live === "failed" ? (
            <p className="mt-3 text-sm text-muted">{dict.result.productionsUnavailable}</p>
          ) : (
            <div className="mt-3 text-sm text-muted">
              <p>{dict.result.noProductions}</p>
              <p className="mt-1">
                {dict.result.addHint}{" "}
                <ListLink href={addLink} className="font-medium text-accent hover:text-accent-strong">
                  {dict.nav.add} →
                </ListLink>
              </p>
            </div>
          )}

          {[
            { title: dict.result.inView, list: result.alternatives.filter((a) => a.in_view) },
            { title: dict.result.alternatives, list: result.alternatives.filter((a) => !a.in_view) },
          ].map(({ title, list }) =>
            list.length > 0 ? (
              <div key={title} className="mt-6">
                <h4 className="kicker !text-muted">{title}</h4>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {list.map((a) => (
                    <li key={a.place.key} className="border border-line px-3 py-1 text-sm">
                      {a.place.name}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null,
          )}
        </section>

        <section className="flex flex-col gap-3 lg:col-span-3">
          <SpotMap lat={place.lat} lon={place.lon} name={place.name} />
          <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
            <Directions lat={place.lat} lon={place.lon} name={place.name} text={dict.directions} />
            <span className="text-xs text-muted">{fill(dict.result.modelVersion, { version: result.model_version })}</span>
          </div>
        </section>
      </div>

      <button onClick={onReset} className="self-start border border-text px-6 py-3 text-[12px] font-semibold uppercase tracking-[0.12em] hover:bg-text hover:text-bg">
        {dict.result.tryAnother}
      </button>
    </article>
  );
}

function Figure({ src, caption, credit }: { src: string; caption: string; credit?: React.ReactNode }) {
  return (
    <figure className="overflow-hidden bg-surface-2">
      {/* eslint-disable-next-line @next/next/no-img-element -- local blob or credited Commons thumbnail */}
      <img src={src} alt={caption} className="aspect-[4/3] w-full object-cover" loading="lazy" referrerPolicy="no-referrer"
           crossOrigin={src.startsWith("https:") ? "anonymous" : undefined} />
      <figcaption className="bg-bg px-0 py-2 text-xs text-muted">
        <span className="kicker !text-text">{caption}</span>
        {credit && <span className="block truncate">{credit}</span>}
      </figcaption>
    </figure>
  );
}
