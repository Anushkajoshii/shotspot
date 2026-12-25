"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import {
  filmDeck, gameNumber, HINT_COST, HINT_RADIUS_M, hintCentre, LIFE_LINE, LIVES, livesLeft, MAX_POINTS, nearest,
  photoClue, photoDeck, points, rank, shareText, square, verdict, type Clue, type Mode, type Round, type Spot,
} from "@/lib/guessr";
import { formatDistance, placePath } from "@/lib/explore";
import { fill } from "@/lib/fill";
import { ListLink } from "./ListLink";

const GuessMap = dynamic(() => import("./GuessMap").then((m) => m.GuessMap), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse bg-surface-2" />,
});

type LatLon = { lat: number; lon: number };
interface Played { date: string; scores: number[]; distances: number[] }
interface Game { mode: Mode; deck: Clue[]; scores: number[]; distances: number[] }
interface Reveal { spot: Spot; distance: number; score: number }

const DAILY_KEY = "shotspot.guessr.v1";
const BEST_KEY = "shotspot.guessr.best.v1";
const MODES: Mode[] = ["daily", "endless", "films"];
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

function today(date: string, rounds: number): Played {
  const p = read(DAILY_KEY) as Played | null;
  const ok = (x: unknown) => Array.isArray(x) && x.every((n) => typeof n === "number" && Number.isFinite(n) && n >= 0);
  if (p && p.date === date && ok(p.scores) && ok(p.distances) && p.scores.length === p.distances.length) {
    return { date, scores: p.scores.slice(0, rounds), distances: p.distances.slice(0, rounds) };
  }
  return { date, scores: [], distances: [] };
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
 * phone (today's score and the best scores are kept in localStorage).
 */
export function GuessGame({ date, rounds, spots, films, lang, dict, shareUrl }: {
  date: string;
  rounds: Round[];
  spots: Spot[];
  films: Clue[];
  lang: Locale;
  dict: Dictionary;
  shareUrl: string;
}) {
  const t = dict.guess;
  const known = useMemo(() => new Map(spots.map((s) => [s.name, s])), [spots]);
  const daily = useMemo(() => rounds.map((r) => photoClue(r, known)), [rounds, known]);
  const [game, setGame] = useState<Game>({ mode: "daily", deck: daily, scores: [], distances: [] });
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
    if (mode === "daily") {
      const p = today(date, daily.length);
      setGame({ mode, deck: daily, scores: p.scores, distances: p.distances });
    } else {
      setGame({ mode, deck: mode === "films" ? filmDeck(films) : photoDeck(known), scores: [], distances: [] });
    }
  }

  // Read today's progress after the first render, so server and browser match.
  useEffect(() => {
    const load = () => {
      const p = today(date, daily.length);
      setGame((g) => (g.mode === "daily" ? { mode: "daily", deck: daily, scores: p.scores, distances: p.distances } : g));
    };
    load();
  }, [date, daily]);

  const { mode, deck, scores, distances } = game;
  const endless = mode !== "daily";
  const i = scores.length - (reveal ? 1 : 0);
  const clue: Clue | undefined = deck[i];
  const lives = livesLeft(scores);
  const total = sum(scores);
  // Daily is always out of 5,000; an endless game is out of the rounds played so far.
  const max = (endless ? scores.length : deck.length) * MAX_POINTS;
  const last = scores.length >= deck.length || (endless && lives === 0);
  const over = last && !reveal;
  const hint = useMemo(() => (hinted && clue ? { ...hintCentre(clue), radius: HINT_RADIUS_M } : null), [hinted, clue]);

  function submit() {
    if (!guess || reveal || !clue) return;
    const { spot, distance } = nearest(guess, clue);
    const score = points(distance, hinted);
    const next = { ...game, scores: [...scores, score], distances: [...distances, Math.round(distance)] };
    setGame(next);
    setReveal({ spot, distance, score });
    if (mode === "daily") {
      write(DAILY_KEY, { date, scores: next.scores, distances: next.distances });
    } else if (sum(next.scores) > bestOf(mode)) {
      write(BEST_KEY, { ...((read(BEST_KEY) as object | null) ?? {}), [mode]: sum(next.scores) });
      setRecord(true);
      setBest(sum(next.scores));
    }
  }

  async function share() {
    const text = mode === "daily"
      ? shareText(date, scores, shareUrl)
      : `ShotGuessr ${t.modes[mode]} · ${num(total)}/${num(max)}\n${scores.slice(-20).map(square).join("")}\n${shareUrl}`;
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

  if (!daily.length) return null;

  const tabs = (
    <div role="group" aria-label={t.title} className="grid grid-cols-3 border border-line">
      {MODES.map((m) => (
        <button key={m} type="button" aria-pressed={mode === m} onClick={() => start(m)} disabled={m === "films" && films.length === 0}
          className={`min-h-11 px-1 text-[12px] font-semibold uppercase tracking-[0.08em] disabled:opacity-40 ${mode === m ? "bg-accent text-accent-ink" : "bg-surface hover:bg-surface-2"}`}>
          {t.modes[m]}
        </button>
      ))}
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
          <p className="kicker mt-8">{endless && lives > 0 ? t.allDone : t.doneTitle[mode]}</p>
          <h1 id="done-title" className="mt-2 font-display text-5xl font-semibold tracking-tight tabular-nums sm:text-6xl">
            {num(total)} <span className="text-3xl text-muted sm:text-4xl">/ {num(max)}</span>
          </h1>
          <div className="mt-4"><Bar value={total} max={max || 1} /></div>
          <p className="mt-4 font-display text-2xl font-semibold italic text-accent">{t.ranks[title]}</p>
          <p className="mt-1 text-sm text-muted">
            {fill(t.percent, { p: max ? Math.round((100 * total) / max) : 0, n: scores.length })}
            {endless && <> · {record ? t.newBest : fill(t.best, { p: num(best) })}</>}
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <button type="button" onClick={() => start(endless ? mode : "endless")} className={primary}>{endless ? t.again : t.playEndless}</button>
            {mode !== "films" && films.length > 0 && <button type="button" onClick={() => start("films")} className={secondary}>{t.playFilms}</button>}
            <button type="button" onClick={share} className={secondary}>{copied ? t.copied : t.share}</button>
            <ListLink href={`/${lang}/map`} className={secondary}>{t.openMap}</ListLink>
          </div>
          {!endless && <p className="mt-4 text-sm text-muted">{t.tomorrow}</p>}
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

  if (!clue) return null;
  const { photo, film } = clue;

  return (
    <>
      <section aria-label={t.title} className="z-10 flex shrink-0 flex-col gap-2 bg-bg p-3 lg:absolute lg:left-4 lg:top-4 lg:max-h-[calc(100%-2rem)] lg:w-[24rem] lg:gap-3 lg:overflow-y-auto lg:border lg:border-line lg:p-4 lg:shadow-2xl">
        <h1 className="sr-only">{t.title}: {t.subtitle}</h1>
        {tabs}
        <p className="hidden text-sm text-muted lg:block">{fill(t.about[mode], { n: gameNumber(date) })}</p>
        <div className="flex items-end justify-between gap-3">
          <p className="text-sm font-semibold">
            {endless ? fill(t.roundOpen, { i: i + 1 }) : fill(t.round, { i: i + 1, total: deck.length })}
            {photo && <span className="font-normal text-muted"> · {t.levels[photo.level]}</span>}
            {endless && (
              <span role="img" aria-label={fill(t.lives, { n: lives, max: LIVES })} className="ml-2 inline-flex gap-1 align-middle">
                {Array.from({ length: LIVES }, (_, k) => (
                  <span key={k} className={`h-2.5 w-2.5 rounded-full border border-accent ${k < lives ? "bg-accent" : ""}`} />
                ))}
              </span>
            )}
          </p>
          <p className="text-right leading-none">
            <span className="sr-only">{t.score} </span>
            <span className="font-display text-2xl font-semibold tabular-nums">{num(total)}</span>
            {max > 0 && <span className="text-sm text-muted tabular-nums"> / {num(max)}</span>}
          </p>
        </div>
        {!endless && (
          <div className="flex gap-1" aria-hidden>
            {deck.map((c, k) => {
              const s = scores[k];
              return <span key={c.key} className={`h-1.5 flex-1 rounded-full ${s === undefined ? (k === i ? "bg-text" : "bg-surface-2") : s >= 700 ? "bg-teal" : s >= 400 ? "bg-[#e5b45b]" : "bg-accent"}`} />;
            })}
          </div>
        )}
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
              {endless && reveal.score < LIFE_LINE && <p className="text-sm font-semibold text-accent">{fill(t.lifeLost, { n: LIFE_LINE })}</p>}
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
