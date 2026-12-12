import ROUNDS from "./guessr.json";

/**
 * ShotGuessr, the daily game (build plan M19): five Mumbai spot photos a day,
 * guess each on the map, score by distance.
 *
 * Every player gets the same five on the same India date. The days walk
 * through one fixed shuffle of all spots, five at a time, so no spot repeats
 * until every other spot has been used (about 46 days with 231 spots).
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
export const PER_DAY = 5;
export const MAX_POINTS = 1000;
const FIRST_DAY = Date.UTC(2026, 11, 12); // game no. 1
const IST_MS = 5.5 * 3600 * 1000;
const LEVEL_ORDER = { easy: 0, medium: 1, hard: 2 } as const;

/** Today's date in India as YYYY-MM-DD. */
export function indiaDate(now = Date.now()): string {
  return new Date(now + IST_MS).toISOString().slice(0, 10);
}

/** Game number: 1 on the first day. */
export function gameNumber(date: string): number {
  return Math.floor((Date.parse(`${date}T00:00:00Z`) - FIRST_DAY) / 86_400_000) + 1;
}

/** A small seeded random generator (mulberry32): same seed, same numbers. */
function seeded(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** One shuffle per pass through all spots, so every pass has a new order. */
function shuffled(rounds: Round[], pass: number): Round[] {
  const out = [...rounds];
  const rand = seeded(0x5107 + pass * 7919);
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/** The five rounds for a date, easiest first. */
export function roundsFor(date: string, rounds: Round[] = ALL_ROUNDS): Round[] {
  const perPass = Math.floor(rounds.length / PER_DAY);
  if (perPass === 0) return [];
  const n = Math.max(gameNumber(date) - 1, 0);
  const pass = Math.floor(n / perPass);
  const start = (n % perPass) * PER_DAY;
  return shuffled(rounds, pass)
    .slice(start, start + PER_DAY)
    .sort((a, b) => LEVEL_ORDER[a.level] - LEVEL_ORDER[b.level]);
}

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

/** 1000 points on the spot, about half at 1.4 km, near nothing past 10 km. */
export function points(distanceM: number): number {
  if (!Number.isFinite(distanceM) || distanceM < 0) return 0;
  if (distanceM <= 50) return MAX_POINTS;
  return Math.round(MAX_POINTS * Math.exp(-distanceM / 2000));
}

/** One square per round for the share text. */
export function square(p: number): string {
  return p >= 800 ? "🟩" : p >= 400 ? "🟨" : p >= 100 ? "🟧" : "🟥";
}

export function shareText(date: string, scores: number[], url: string): string {
  const total = scores.reduce((s, x) => s + x, 0);
  return `ShotGuessr #${gameNumber(date)} · ${total.toLocaleString("en-IN")}/${PER_DAY * MAX_POINTS}\n${scores.map(square).join("")}\n${url}`;
}
