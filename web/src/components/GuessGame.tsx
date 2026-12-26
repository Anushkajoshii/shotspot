"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import {
  filmDeck, HINT_COST, HINT_RADIUS_M, hintCentre, LIFE_LINE, LIVES, livesLeft, MAX_POINTS, nearest,
  photoDeck, points, rank, shareText, verdict, type Clue, type Mode, type Spot,
} from "@/lib/guessr";
import { formatDistance, placePath } from "@/lib/explore";
import { fill } from "@/lib/fill";
import { ListLink } from "./ListLink";

const GuessMap = dynamic(() => import("./GuessMap").then((m) => m.GuessMap), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse bg-surface-2" />,
});

type LatLon = { lat: number; lon: number };
interface Game { mode: Mode; deck: Clue[]; scores: number[]; distances: number[] }
/** Stands in while the visitor is still choosing. */
const NO_GAME: Game = { mode: "places", deck: [], scores: [], distances: [] };
interface Reveal { spot: Spot; distance: number; score: number }

const BEST_KEY = "shotspot.guessr.best.v1";
const MODES: Mode[] = ["places", "movies"];
const num = (n: number) => n.toLocaleString("en-IN");
const sum = (xs: number[]) => xs.reduce((s, x) => s + x, 0);

function read(key: string): unknown {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return null; // unreadable or blocked: start afresh
  }
}

function write(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // storage full or blocked: the game still works, it just won't remember
  }
}

function bestOf(mode: Mode): number {
  const b = (read(BEST_KEY) as Record<string, unknown> | null)?.[mode];
  return typeof b === "number" && Number.isFinite(b) && b > 0 ? b : 0;
}

const primary = "bg-accent px-5 py-3 text-[12px] font-semibold uppercase tracking-[0.12em] text-accent-ink transition-colors hover:bg-accent-strong disabled:cursor-not-allowed disabled:opacity-40";
const secondary = "border border-line bg-surface px-4 py-3 text-[12px] font-semibold uppercase tracking-[0.1em] hover:border-text";

/** Points as a bar out of the most a round can give, so a score always has its scale. */
function Bar({ value, max }: { value: number; max: number }) {
  const share = Math.round((100 * value) / max);
  const colour = share >= 70 ? "bg-teal" : share >= 40 ? "bg-[#e5b45b]" : "bg-accent";
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2" aria-hidden>
      <div className={`score-bar h-full rounded-full ${colour}`} style={{ width: `${share}%` }} />
    </div>
  );
}

/**
 * ShotGuessr. Played in the browser only: nothing about a guess leaves the
 * phone (best scores are kept in localStorage).
 */
export function GuessGame({ spots, films, lang, dict, shareUrl }: {
  spots: Spot[];
  films: Clue[];
  lang: Locale;
  dict: Dictionary;
  shareUrl: string;
}) {
  const t = dict.guess;
  const known = useMemo(() => new Map(spots.map((s) => [s.name, s])), [spots]);
  const [game, setGame] = useState<Game | null>(null); // null: still choosing what to play
  const [guess, setGuess] = useState<LatLon | null>(null);
  const [hinted, setHinted] = useState(false);
  const [reveal, setReveal] = useState<Reveal | null>(null);
  const [best, setBest] = useState(0);
  const [record, setRecord] = useState(false);
  const [copied, setCopied] = useState(false);
  const [large, setLarge] = useState(false);

  function clearRound() {
    setGuess(null);
    setHinted(false);
    setReveal(null);
    setLarge(false);
  }

  function start(mode: Mode) {
    clearRound();
    setCopied(false);
    setRecord(false);
    setBest(bestOf(mode));
    const deck = mode === "places" ? photoDeck(known) : filmDeck(films);
    setGame({ mode, deck, scores: [], distances: [] });
  }

  const { mode, deck, scores, distances } = game ?? NO_GAME;
  const i = scores.length - (reveal ? 1 : 0);
  const clue: Clue | undefined = deck[i];
  const lives = livesLeft(scores);
  const total = sum(scores);
  const max = scores.length * MAX_POINTS; // the most the rounds played so far could give
  const last = game !== null && (scores.length >= deck.length || lives === 0);
  const over = last && !reveal;
  const hint = useMemo(() => (hinted && clue ? { ...hintCentre(clue), radius: HINT_RADIUS_M } : null), [hinted, clue]);

  function submit() {
    if (!game || !guess || reveal || !clue) return;
    const { spot, distance } = nearest(guess, clue);
    const score = points(distance, hinted);
    const next = { ...game, scores: [...scores, score], distances: [...distances, Math.round(distance)] };
    setGame(next);
    setReveal({ spot, distance, score });
    if (sum(next.scores) > bestOf(mode)) {
      write(BEST_KEY, { ...((read(BEST_KEY) as object | null) ?? {}), [mode]: sum(next.scores) });
      setRecord(true);
      setBest(sum(next.scores));
    }
  }

  async function share() {
    const text = shareText(t.modes[mode], scores, shareUrl);
    try {
      if (navigator.share) await navigator.share({ text });
      else {
        await navigator.clipboard.writeText(text);
        setCopied(true);
      }
    } catch {
      // the visitor closed the share sheet
    }
  }

  const noFilms = films.length === 0;
  const surprise = `/${lang}/map#surprise`; // not a round: the map flies to something and tells its story

  const tabs = (
    <div role="group" aria-label={t.title} className="grid grid-cols-3 border border-line">
      {MODES.map((m) => (
        <button key={m} type="button" aria-pressed={mode === m} onClick={() => start(m)} disabled={m === "movies" && noFilms}
          className={`min-h-11 px-1 text-[12px] font-semibold uppercase tracking-[0.08em] disabled:opacity-40 ${mode === m ? "bg-accent text-accent-ink" : "bg-surface hover:bg-surface-2"}`}>
          {t.modes[m]}
        </button>
      ))}
      <ListLink href={surprise} className="flex min-h-11 items-center justify-center bg-surface px-1 text-center text-[12px] font-semibold uppercase tracking-[0.08em] hover:bg-surface-2">{t.modes.surprise}</ListLink>
    </div>
  );

  const rules = (
    <details className="text-sm text-muted">
      <summary className="cursor-pointer py-1 font-semibold text-text">{t.how}</summary>
      <p className="mt-1">{fill(t.howText, { max: num(MAX_POINTS), line: LIFE_LINE })}</p>
      <ul className="mt-2 grid grid-cols-2 gap-x-6">
        {[100, 500, 1000, 3000, 5000, 10_000].map((d) => (
          <li key={d} className="flex justify-between border-b border-line py-1">
            <span>{fill(t.howRow, { distance: formatDistance(d) })}</span>
            <span className="font-semibold tabular-nums text-text">{num(points(d))}</span>
          </li>
        ))}
      </ul>
    </details>
  );

  if (over) {
    const title = rank(total, max);
    return (
      <section aria-labelledby="done-title" className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-2xl px-4 py-8 sm:px-6">
          {tabs}
          <p className="kicker mt-8">{t.modes[mode]} · {lives > 0 ? t.allDone : t.doneTitle}</p>
          <h1 id="done-title" className="mt-2 font-display text-5xl font-semibold tracking-tight tabular-nums sm:text-6xl">
            {num(total)} <span className="text-3xl text-muted sm:text-4xl">/ {num(max)}</span>
          </h1>
          <div className="mt-4"><Bar value={total} max={max || 1} /></div>
          <p className="mt-4 font-display text-2xl font-semibold italic text-accent">{t.ranks[title]}</p>
          <p className="mt-1 text-sm text-muted">
            {fill(t.percent, { p: max ? Math.round((100 * total) / max) : 0, n: scores.length })}
            {" · "}{record ? t.newBest : fill(t.best, { p: num(best) })}
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <button type="button" onClick={() => start(mode)} className={primary}>{t.again}</button>
            {MODES.filter((m) => m !== mode && !(m === "movies" && noFilms)).map((m) => (
              <button key={m} type="button" onClick={() => start(m)} className={secondary}>{t.play[m]}</button>
            ))}
            <ListLink href={surprise} className={secondary}>{t.play.surprise}</ListLink>
            <button type="button" onClick={share} className={secondary}>{copied ? t.copied : t.share}</button>
            <ListLink href={`/${lang}/map`} className={secondary}>{t.openMap}</ListLink>
          </div>
          <ol className="mt-8 divide-y divide-line border-t border-line">
            {deck.slice(0, scores.length).map((c, k) => (
              <li key={c.key} className="py-3">
                <div className="flex items-baseline justify-between gap-4">
                  <span className="min-w-0 truncate font-display text-lg font-semibold">{c.film ? `${c.film.title}: ${c.spots[0].name}` : c.spots[0].name}</span>
                  <span className="shrink-0 text-sm tabular-nums">{fill(t.outOf, { p: num(scores[k] ?? 0), max: num(MAX_POINTS) })}</span>
                </div>
                <div className="mt-2 flex items-center gap-3">
                  <Bar value={scores[k] ?? 0} max={MAX_POINTS} />
                  <span className="w-16 shrink-0 text-right text-xs text-muted">{formatDistance(distances[k] ?? 0)}</span>
                </div>
              </li>
            ))}
          </ol>
          <div className="mt-6">{rules}</div>
        </div>
      </section>
    );
  }

  if (!game) {
    return (
      <>
        <section aria-labelledby="choose-title" className="z-10 shrink-0 bg-bg p-4 lg:absolute lg:left-4 lg:top-4 lg:w-[24rem] lg:border lg:border-line lg:p-5 lg:shadow-2xl">
          <p className="kicker">{t.title}</p>
          <h1 id="choose-title" className="mt-1 font-display text-2xl font-semibold lg:text-3xl">{t.choose}</h1>
          <div className="mt-4 grid gap-3">
            {MODES.map((m) => (
              <button key={m} type="button" onClick={() => start(m)} disabled={m === "movies" && noFilms}
                className="group flex items-center justify-between gap-4 border border-line bg-surface p-4 text-left transition-colors hover:border-text disabled:opacity-40">
                <span>
                  <span className="block font-display text-xl font-semibold">{t.play[m]}</span>
                  <span className="mt-0.5 block text-sm text-muted">{t.about[m]}</span>
                </span>
                <span aria-hidden className="text-xl transition-transform group-hover:translate-x-1">→</span>
              </button>
            ))}
            <ListLink href={surprise} className="group flex items-center justify-between gap-4 border border-accent bg-accent p-4 text-left text-accent-ink transition-colors hover:bg-accent-strong">
              <span>
                <span className="block font-display text-xl font-semibold">{t.play.surprise}</span>
                <span className="mt-0.5 block text-sm">{t.about.surprise}</span>
              </span>
              <span aria-hidden className="text-xl transition-transform group-hover:translate-x-1">→</span>
            </ListLink>
          </div>
          <p className="mt-4 text-sm text-muted">{t.threeLives}</p>
        </section>
        <div className="relative min-h-0 flex-1 lg:absolute lg:inset-0" inert>
          <GuessMap guess={null} truth={null} hint={null} onPick={() => {}} label={t.mapLabel} />
        </div>
      </>
    );
  }

  if (!clue) return null;
  const { photo, film } = clue;

  return (
    <>
      <section aria-label={t.title} className="z-10 flex shrink-0 flex-col gap-2 bg-bg p-3 lg:absolute lg:left-4 lg:top-4 lg:max-h-[calc(100%-2rem)] lg:w-[24rem] lg:gap-3 lg:overflow-y-auto lg:border lg:border-line lg:p-4 lg:shadow-2xl">
        <h1 className="sr-only">{t.title}: {t.subtitle}</h1>
        {tabs}
        <p className="hidden text-sm text-muted lg:block">{t.about[mode]}</p>
        <div className="flex items-end justify-between gap-3">
          <p className="text-sm font-semibold">
            {fill(t.round, { i: i + 1 })}
            {photo && <span className="font-normal text-muted"> · {t.levels[photo.level]}</span>}
            <span role="img" aria-label={fill(t.lives, { n: lives, max: LIVES })} className="ml-2 inline-flex gap-1 align-middle">
              {Array.from({ length: LIVES }, (_, k) => (
                <span key={k} className={`h-2.5 w-2.5 rounded-full border border-accent ${k < lives ? "bg-accent" : ""}`} />
              ))}
            </span>
          </p>
          <p className="text-right leading-none">
            <span className="sr-only">{t.score} </span>
            <span className="font-display text-2xl font-semibold tabular-nums">{num(total)}</span>
            {max > 0 && <span className="text-sm text-muted tabular-nums"> / {num(max)}</span>}
          </p>
        </div>
        {photo ? (
          <figure key={clue.key} className="clue-in overflow-hidden border border-line bg-surface">
            <button type="button" onClick={() => setLarge(true)} aria-label={t.zoomPhoto} className="block w-full cursor-zoom-in">
              {/* eslint-disable-next-line @next/next/no-img-element -- credited Wikimedia Commons photo */}
              <img src={photo.url} alt={fill(t.photoAlt, { i: i + 1 })} width={960} height={640} referrerPolicy="no-referrer"
                className="h-[21dvh] w-full object-cover lg:h-auto lg:aspect-[3/2]" />
            </button>
            <figcaption className="truncate px-3 py-1.5 text-xs text-muted">
              {fill(t.photoBy, { author: photo.author, licence: photo.licence })}
              {reveal && photo.source && <> · <a href={photo.source} rel="noopener noreferrer" className="underline">{t.source}</a></>}
            </figcaption>
          </figure>
        ) : film && (
          <div key={clue.key} className="clue-in flex items-center gap-4 border border-line bg-surface p-3 lg:p-4">
            {film.poster && (
              // eslint-disable-next-line @next/next/no-img-element -- TMDB poster, credited in the footer
              <img src={film.poster} alt="" width={154} height={231} referrerPolicy="no-referrer" className="h-24 w-16 shrink-0 object-cover lg:h-40 lg:w-[6.7rem]" />
            )}
            <div className="min-w-0">
              <p className="font-display text-2xl font-semibold leading-tight lg:text-3xl">{film.title}</p>
              {film.year && <p className="mt-1 text-sm text-muted">{film.year}</p>}
              <p className="mt-2 text-sm font-semibold text-accent">{t.whereShot}</p>
            </div>
          </div>
        )}
        <div className="hidden lg:block">{rules}</div>
      </section>

      <div className="relative min-h-0 flex-1 lg:absolute lg:inset-0">
        <GuessMap guess={guess} truth={reveal?.spot ?? null} hint={hint} onPick={setGuess} label={t.mapLabel} />
      </div>

      <section className="z-10 shrink-0 border-t border-line bg-bg p-3 lg:absolute lg:bottom-10 lg:left-[calc(50%+12rem)] lg:w-[30rem] lg:max-w-[calc(100%-28rem)] lg:-translate-x-1/2 lg:border lg:p-4 lg:shadow-2xl">
        <div aria-live="polite">
          {reveal ? (
            <div>
              <div className="flex items-baseline justify-between gap-3">
                <p className="font-display text-xl font-semibold lg:text-2xl">{t.verdicts[verdict(reveal.distance)]}</p>
                <p className="shrink-0 tabular-nums">
                  <span className="font-display text-3xl font-semibold">{num(reveal.score)}</span>
                  <span className="text-sm text-muted"> / {num(MAX_POINTS)}</span>
                </p>
              </div>
              <div className="mt-2"><Bar value={reveal.score} max={MAX_POINTS} /></div>
              <p className="mt-2 text-sm">
                <strong>{fill(film ? t.answerFilm : t.answer, { name: reveal.spot.name })}</strong>
                <span className="text-muted"> · {fill(t.away, { distance: formatDistance(reveal.distance) })}{hinted && ` · ${fill(t.hintUsed, { n: HINT_COST })}`}</span>
              </p>
              {!film && reveal.spot.films.length > 0 && (
                <p className="line-clamp-1 text-sm text-muted">{fill(t.filmedHere, { films: reveal.spot.films.join(", ") })}</p>
              )}
              {reveal.score < LIFE_LINE && <p className="text-sm font-semibold text-accent">{fill(t.lifeLost, { n: LIFE_LINE })}</p>}
            </div>
          ) : (
            <p className="text-sm text-muted">{hinted ? `${t.hinted}. ` : ""}{guess ? t.moveOk : t.tapMap}</p>
          )}
        </div>
        <div className="mt-3 flex gap-3">
          {reveal ? (
            <>
              <button type="button" onClick={clearRound} className={`${primary} flex-1`}>{last ? t.finish : t.next} →</button>
              {reveal.spot.id !== null && (
                <ListLink href={placePath(lang, reveal.spot.id, reveal.spot.name)} target="_blank" className={secondary}>{t.openSpot}</ListLink>
              )}
            </>
          ) : (
            <>
              <button type="button" onClick={submit} disabled={!guess} className={`${primary} flex-1`}>{t.guess}</button>
              <button type="button" onClick={() => setHinted(true)} disabled={hinted} className={`${secondary} disabled:opacity-40`}>{fill(t.hint, { n: HINT_COST })}</button>
            </>
          )}
        </div>
      </section>

      {large && photo && (
        <button type="button" autoFocus onClick={() => setLarge(false)} onKeyDown={(e) => e.key === "Escape" && setLarge(false)} aria-label={t.closePhoto}
          className="absolute inset-0 z-30 flex cursor-zoom-out items-center justify-center bg-black/85 p-4">
          {/* eslint-disable-next-line @next/next/no-img-element -- the same credited photo, larger */}
          <img src={photo.url} alt={fill(t.photoAlt, { i: i + 1 })} referrerPolicy="no-referrer" className="max-h-full max-w-full object-contain" />
        </button>
      )}
    </>
  );
}
