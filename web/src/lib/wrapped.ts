/** Filmy Travel Wrapped: which filming spots your photos were taken at. Pure. */

import { distance } from "./compass";

/** One filming spot, from /api/wrapped-places (public catalogue data). */
export interface WrappedPlace {
  id: number;
  name: string;
  city: string;
  lat: number;
  lon: number;
  precision: "spot" | "area";
  titles: string[];
}

export interface PhotoPoint {
  lat: number;
  lon: number;
  taken: Date | null;
}

export interface Visit {
  place: WrappedPlace;
  photos: number;
  first: Date | null;
}

/** How close a photo must be: an exact spot is small, an area (a beach, a district) bigger. */
export const RADIUS_M = { spot: 300, area: 1500 } as const;

/** Each photo counts for the closest spot it's near; each spot once, with its photo count. */
export function matchVisits(points: PhotoPoint[], places: WrappedPlace[]): Visit[] {
  const visits = new Map<number, Visit>();
  for (const pt of points) {
    let best: { place: WrappedPlace; d: number } | null = null;
    for (const place of places) {
      const d = distance(pt, place);
      if (d <= RADIUS_M[place.precision] && (!best || d < best.d)) best = { place, d };
    }
    if (!best) continue;
    const v = visits.get(best.place.id);
    if (v) {
      v.photos += 1;
      if (pt.taken && (!v.first || pt.taken < v.first)) v.first = pt.taken;
    } else {
      visits.set(best.place.id, { place: best.place, photos: 1, first: pt.taken });
    }
  }
  return [...visits.values()].sort((a, b) => b.photos - a.photos || a.place.name.localeCompare(b.place.name));
}

export interface Summary {
  spots: number;
  cities: string[];
  titles: string[]; // most-visited first
  topTitle: string | null;
  years: [number, number] | null;
}

export function summarise(visits: Visit[]): Summary {
  const titleCount = new Map<string, number>();
  for (const v of visits) for (const t of v.place.titles) titleCount.set(t, (titleCount.get(t) ?? 0) + v.photos);
  const titles = [...titleCount.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([t]) => t);
  const years = visits.map((v) => v.first?.getFullYear()).filter((y): y is number => typeof y === "number");
  return {
    spots: visits.length,
    cities: [...new Set(visits.map((v) => v.place.city))],
    titles,
    topTitle: titles[0] ?? null,
    years: years.length ? [Math.min(...years), Math.max(...years)] : null,
  };
}
