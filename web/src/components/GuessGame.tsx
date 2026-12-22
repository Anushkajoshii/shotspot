"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries";
import { MAX_POINTS, metres, points, shareText, square, type Round } from "@/lib/guessr";
import { formatDistance } from "@/lib/explore";
import { fill } from "@/lib/fill";

const GuessMap = dynamic(() => import("./GuessMap").then((m) => m.GuessMap), {
  ssr: false,
  loading: () => <div className="h-80 animate-pulse rounded-lg bg-surface-2 sm:h-[28rem]" />,
});

type LatLon = { lat: number; lon: number };
interface Played { date: string; scores: number[]; distances: number[] }

const KEY = "shotspot.guessr.v1";

function load(date: string): Played {
  try {
    const p = JSON.parse(localStorage.getItem(KEY) ?? "null") as Played | null;
    if (p && p.date === date && Array.isArray(p.scores) && Array.isArray(p.distances)) {
      const ok = (x: unknown) => typeof x === "number" && Number.isFinite(x) && x >= 0;
      if (p.scores.every(ok) && p.distances.every(ok)) return { date, scores: p.scores.slice(0, 5), distances: p.distances.slice(0, 5) };
    }
  } catch {
    // unreadable: start today's game afresh
  }
  return { date, scores: [], distances: [] };
}

function save(p: Played) {
  try {
    localStorage.setItem(KEY, JSON.stringify(p));
  } catch {
    // storage full or blocked: the game still works, it just won't remember
  }
}

/**
 * Today's five rounds. Played in the browser only: nothing about a guess
 * leaves the phone (the score is kept in localStorage for today).
 */
export function GuessGame({ date, rounds, dict, shareUrl }: {
  date: string;
  rounds: Round[];
  dict: Dictionary;
  shareUrl: string;
}) {
  const t = dict.guess;
  const [played, setPlayed] = useState<Played>({ date, scores: [], distances: [] });
  const [guess, setGuess] = useState<LatLon | null>(null);
  const [revealed, setRevealed] = useState(false);
  const [copied, setCopied] = useState(false);

  // Read today's progress after the first render, so server and browser match.
  useEffect(() => {
    const read = () => setPlayed(load(date));
    read();
  }, [date]);

  const i = played.scores.length - (revealed ? 1 : 0);
  const round = rounds[Math.min(i, rounds.length - 1)];
  const done = played.scores.length >= rounds.length && !revealed;
  const total = played.scores.reduce((s, x) => s + x, 0);

  function submit() {
    if (!guess || revealed || !round) return;
    const d = metres(guess, round);
    const next = { date, scores: [...played.scores, points(d)], distances: [...played.distances, Math.round(d)] };
    setPlayed(next);
    save(next);
    setRevealed(true);
  }

  function advance() {
    setGuess(null);
    setRevealed(false);
  }

  async function share() {
    const text = shareText(date, played.scores, shareUrl);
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

  if (!rounds.length) return null;

  if (done) {
    return (
      <section aria-labelledby="done-title" className="rule-double">
        <p className="kicker">{t.doneTitle}</p>
        <h2 id="done-title" className="mt-2 font-display text-5xl font-semibold tracking-tight">
          {fill(t.total, { total: total.toLocaleString("en-IN"), max: (rounds.length * MAX_POINTS).toLocaleString("en-IN") })}
        </h2>
        <p className="mt-3 text-3xl" aria-hidden>{played.scores.map(square).join("")}</p>
        <ol className="mt-6 divide-y divide-line">
          {rounds.map((r, k) => (
            <li key={r.key} className="flex items-baseline justify-between gap-4 py-2.5">
              <span className="min-w-0 truncate font-display text-lg font-semibold">{r.name}</span>
              <span className="shrink-0 text-sm text-muted">
                {formatDistance(played.distances[k] ?? 0)} · {fill(t.points, { p: played.scores[k] ?? 0 })}
              </span>
            </li>
          ))}
        </ol>
        <div className="mt-6 flex flex-wrap items-center gap-4">
          <button type="button" onClick={share} className="bg-accent px-5 py-2.5 text-[12px] font-semibold uppercase tracking-[0.14em] text-white hover:bg-accent-strong">
            {copied ? t.copied : t.share}
          </button>
          <p className="text-sm text-muted">{t.again}</p>
        </div>
      </section>
    );
  }

  const last = revealed ? played.distances[played.distances.length - 1] : null;
  const lastPoints = revealed ? played.scores[played.scores.length - 1] : null;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <figure className="self-start overflow-hidden rounded-lg border border-line bg-surface-2">
        {/* eslint-disable-next-line @next/next/no-img-element -- credited Wikimedia Commons photo */}
        <img
          key={round.key}
          src={round.photo}
          alt={fill(t.photoAlt, { i: i + 1 })}
          width={960}
          height={640}
          referrerPolicy="no-referrer"
          className="aspect-[3/2] w-full object-cover"
        />
        <figcaption className="flex flex-wrap justify-between gap-2 px-4 py-2 text-xs text-muted">
          <span>{fill(t.round, { i: i + 1, total: rounds.length })} · {t.levels[round.level]}</span>
          <span>
            {fill(t.photoBy, { author: round.author, licence: round.licence })}
            {revealed && round.source && (
              <> · <a href={round.source} rel="noopener noreferrer" className="underline">{t.source}</a></>
            )}
          </span>
        </figcaption>
      </figure>
      <div className="flex flex-col gap-3">
        <GuessMap guess={guess} truth={revealed ? round : null} onPick={setGuess} label={t.mapLabel} />
        <div aria-live="polite" className="min-h-[3.5rem]">
          {revealed && last !== null && lastPoints !== null ? (
            <div>
              <p className="font-display text-2xl font-semibold">
                {last <= 50 ? t.onSpot : fill(t.away, { distance: formatDistance(last) })} · {fill(t.points, { p: lastPoints })}
              </p>
              <p className="text-sm text-muted">{fill(t.answer, { name: round.name })}</p>
            </div>
          ) : (
            <p className="text-sm text-muted">{t.tapMap}</p>
          )}
        </div>
        <div>
          {revealed ? (
            <button type="button" onClick={advance} className="bg-accent px-5 py-2.5 text-[12px] font-semibold uppercase tracking-[0.14em] text-white hover:bg-accent-strong">
              {played.scores.length >= rounds.length ? t.finish : t.next} →
            </button>
          ) : (
            <button type="button" onClick={submit} disabled={!guess} className="bg-accent px-5 py-2.5 text-[12px] font-semibold uppercase tracking-[0.14em] text-white hover:bg-accent-strong disabled:opacity-40">
              {t.guess}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
