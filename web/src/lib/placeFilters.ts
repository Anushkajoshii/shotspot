import type { Coverage, ProductionRef } from "./explore";

/** Filters for a city's spots (build plan M20): kind of title, decade, coverage. */
export const KINDS = ["all", "film", "series", "music_video"] as const;
export const DECADES = ["all", "2020", "2010", "2000", "1990", "older"] as const;
export const TONES = ["all", "known", "some", "few"] as const;
export type Kind = (typeof KINDS)[number];
export type Decade = (typeof DECADES)[number];
export type Tone = (typeof TONES)[number];
export interface PlaceFilter { kind: Kind; decade: Decade; tone: Tone }
export const NO_FILTER: PlaceFilter = { kind: "all", decade: "all", tone: "all" };

function inDecade(year: number | null, d: Decade): boolean {
  if (d === "all") return true;
  if (year == null) return false;
  if (d === "older") return year < 1990;
  const start = Number(d);
  return year >= start && year < start + 10;
}

/** A spot passes when one of its titles matches both kind and decade. */
export function passes(p: { productions: ProductionRef[]; tone: Coverage | null }, f: PlaceFilter): boolean {
  if (f.tone !== "all" && p.tone !== f.tone) return false;
  if (f.kind === "all" && f.decade === "all") return true;
  return p.productions.some((x) => (f.kind === "all" || x.type === f.kind) && inDecade(x.year, f.decade));
}

/** Only the choices that would leave something on the map. */
export function usable<T extends { productions: ProductionRef[]; tone: Coverage | null }>(places: T[]) {
  const has = (f: Partial<PlaceFilter>) => places.some((p) => passes(p, { ...NO_FILTER, ...f }));
  return {
    kinds: KINDS.filter((k) => k === "all" || has({ kind: k })),
    decades: DECADES.filter((d) => d === "all" || has({ decade: d })),
    tones: TONES.filter((t) => t === "all" || has({ tone: t })),
  };
}
