import ROUNDS from "./guessr.json";

/**
 * ShotGuessr (ADR-039): find Mumbai spots on the map, score by distance. Three
 * ways to play: places (from a photo), movies (from a title), or a surprise mix.
 * This file holds the rules; components/GuessGame.tsx plays them.
 */
export interface Round {
  key: string;
  name: string;
  lat: number;
  lon: number;
  photo: string;
  author: string;
  licence: string;
  source: string | null;
  neighbours: number;
  level: "easy" | "medium" | "hard";
}

export const ALL_ROUNDS = ROUNDS as Round[];
export const MAX_POINTS = 1000;
const LEVEL_ORDER = { easy: 0, medium: 1, hard: 2 } as const;

/** Metres between two points on the ground (haversine). */
export function metres(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const r = 6_371_000;
  const p1 = (a.lat * Math.PI) / 180;
  const p2 = (b.lat * Math.PI) / 180;
  const dp = p2 - p1;
  const dl = ((b.lon - a.lon) * Math.PI) / 180;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(h));
}

/** Within this distance the guess counts as on the spot. */
export const ON_SPOT_M = 100;
export const HINT_COST = 250;

/** 1,000 points on the spot, about 780 at 1 km, 470 at 3 km, 80 at 10 km. */
export function points(distanceM: number, hinted = false): number {
  if (!Number.isFinite(distanceM) || distanceM < 0) return 0;
  const p = distanceM <= ON_SPOT_M ? MAX_POINTS : Math.round(MAX_POINTS * Math.exp(-distanceM / 4000));
  return hinted ? Math.max(p - HINT_COST, 0) : p;
}

/** One square per round for the share text. */
export function square(p: number): string {
  return p >= 800 ? "🟩" : p >= 400 ? "🟨" : p >= 100 ? "🟧" : "🟥";
}

export function shareText(mode: string, scores: number[], url: string): string {
  const total = scores.reduce((s, x) => s + x, 0);
  const num = (n: number) => n.toLocaleString("en-IN");
  return `ShotGuessr: ${mode} · ${num(total)}/${num(scores.length * MAX_POINTS)}\n${scores.slice(-20).map(square).join("")}\n${url}`;
}

// ---- Clues and decks --------------------------------------------------------

export interface Spot { id: number | null; name: string; lat: number; lon: number; films: string[] }

/** What a round shows, and where it is. A film can have several right spots. */
export interface Clue {
  key: string;
  spots: Spot[];
  photo?: { url: string; author: string; licence: string; source: string | null; level: Round["level"] };
  film?: { title: string; year: number | null; poster: string | null };
}

export type Mode = "places" | "movies" | "surprise";
export const LIVES = 3;
/** A round under this many points costs a life. */
export const LIFE_LINE = 400;

/** A photo round as a clue, with what was filmed there if the site knows it. */
export function photoClue(r: Round, known: Map<string, Spot>): Clue {
  const live = known.get(r.name);
  return {
    key: r.key,
    spots: [{ id: live?.id ?? null, name: r.name, lat: r.lat, lon: r.lon, films: live?.films ?? [] }],
    photo: { url: r.photo, author: r.author, licence: r.licence, source: r.source, level: r.level },
  };
}

/** The right spot nearest to the guess, and how far away it is. */
export function nearest(guess: { lat: number; lon: number }, clue: Clue): { spot: Spot; distance: number } {
  return clue.spots
    .map((spot) => ({ spot, distance: metres(guess, spot) }))
    .reduce((a, b) => (b.distance < a.distance ? b : a));
}

export function shuffle<T>(items: T[], rand: () => number = Math.random): T[] {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/** Every photo once, in a new order each game, getting harder as it goes. */
export function photoDeck(known: Map<string, Spot>, rand: () => number = Math.random): Clue[] {
  return ALL_ROUNDS.map((r) => ({ r, at: LEVEL_ORDER[r.level] + rand() * 1.6 }))
    .sort((a, b) => a.at - b.at)
    .map(({ r }) => photoClue(r, known));
}

/** Films in a new order, with no spot asked twice: Film City alone has over 50. */
export function filmDeck(clues: Clue[], rand: () => number = Math.random): Clue[] {
  const used = new Set<string>();
  return shuffle(clues, rand).filter((c) => {
    if (c.spots.some((s) => used.has(s.name))) return false;
    for (const s of c.spots) used.add(s.name);
    return true;
  });
}

/** Photos and films mixed, one of each per pair in either order, no spot twice. */
export function surpriseDeck(known: Map<string, Spot>, films: Clue[], rand: () => number = Math.random): Clue[] {
  const movies = filmDeck(films, rand);
  const taken = new Set(movies.flatMap((c) => c.spots.map((s) => s.name)));
  const photos = photoDeck(known, rand).filter((c) => !taken.has(c.spots[0].name));
  const out: Clue[] = [];
  for (let i = 0; i < Math.max(movies.length, photos.length); i++) {
    const pair = [photos[i], movies[i]].filter((c) => c !== undefined);
    out.push(...(rand() < 0.5 ? pair : pair.reverse()));
  }
  return out;
}

/** Lives left in a game. */
export const livesLeft = (scores: number[]) => Math.max(LIVES - scores.filter((s) => s < LIFE_LINE).length, 0);

export type Verdict = "spot" | "close" | "near" | "far" | "lost";
export function verdict(distanceM: number): Verdict {
  if (distanceM <= ON_SPOT_M) return "spot";
  return distanceM <= 1000 ? "close" : distanceM <= 3500 ? "near" : distanceM <= 10_000 ? "far" : "lost";
}

export type Rank = "director" | "scout" | "local" | "tourist";
/** A title for the share of points won. */
export function rank(total: number, max: number): Rank {
  const share = max > 0 ? total / max : 0;
  return share >= 0.85 ? "director" : share >= 0.65 ? "scout" : share >= 0.4 ? "local" : "tourist";
}

/** A 3 km circle that holds the spot without being centred on it. */
export const HINT_RADIUS_M = 3000;
export function hintCentre(clue: Clue): { lat: number; lon: number } {
  const s = clue.spots[0];
  let h = 7;
  for (const ch of clue.key) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const angle = ((h % 360) * Math.PI) / 180;
  const off = 0.3 + ((h >>> 9) % 50) / 100; // 30 to 79% of the way to the edge
  const north = (Math.cos(angle) * HINT_RADIUS_M * off) / 111_320;
  const east = (Math.sin(angle) * HINT_RADIUS_M * off) / (111_320 * Math.cos((s.lat * Math.PI) / 180));
  return { lat: s.lat + north, lon: s.lon + east };
}
