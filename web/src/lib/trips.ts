import { metres } from "./guessr";

/**
 * Filmy day trips (build plan M20): from a start spot and the hours you have,
 * a walking route of up to 6 spots, the filmed and famous ones first.
 *
 * Greedy and explainable: from where you stand, go to the spot with the best
 * value for the walk, while the time adds up. Walking is 4.5 km/h on the
 * straight-line distance times 1.3 for real streets, plus 20 minutes a stop.
 */
export interface TripPlace {
  id: number;
  name: string;
  lat: number;
  lon: number;
  films: number;
  popularity: number;
}

export interface TripStop extends TripPlace {
  /** From the stop before; 0 for the start. */
  walkM: number;
  walkMin: number;
}

export const STOP_MIN = 20;
export const MAX_STOPS = 6;
const WALK_M_PER_MIN = 4500 / 60;
const STREET_FACTOR = 1.3;
const MAX_LEG_M = 2500;

export function walkMinutes(straightM: number): number {
  return Math.round((straightM * STREET_FACTOR) / WALK_M_PER_MIN);
}

/** Why go: films shot there count most, then fame. */
function value(p: TripPlace): number {
  return 2 * p.films + Math.log1p(Math.max(p.popularity, 0));
}

export function planTrip(places: TripPlace[], startId: number, hours: number): TripStop[] {
  const start = places.find((p) => p.id === startId);
  if (!start || !(hours > 0)) return [];
  const budget = Math.min(hours, 8) * 60;
  const route: TripStop[] = [{ ...start, walkM: 0, walkMin: 0 }];
  let used = STOP_MIN;
  const left = new Set(places.filter((p) => p.id !== startId).map((p) => p.id));
  while (route.length < MAX_STOPS) {
    const here = route[route.length - 1];
    let best: { p: TripPlace; m: number; min: number; score: number } | null = null;
    for (const p of places) {
      if (!left.has(p.id)) continue;
      const m = metres(here, p);
      if (m > MAX_LEG_M) continue;
      const min = walkMinutes(m);
      if (used + min + STOP_MIN > budget) continue;
      const score = value(p) / (1 + min / 15);
      if (!best || score > best.score) best = { p, m, min, score };
    }
    if (!best) break;
    route.push({ ...best.p, walkM: Math.round(best.m), walkMin: best.min });
    used += best.min + STOP_MIN;
    left.delete(best.p.id);
  }
  return route;
}

export function tripMinutes(route: TripStop[]): number {
  return route.reduce((s, r) => s + r.walkMin + STOP_MIN, 0);
}

/** The whole walk in Google Maps (a plain link; nothing loads until tapped). */
export function tripDirections(route: TripStop[]): string | null {
  if (route.length < 2) return null;
  const at = (p: TripPlace) => `${p.lat.toFixed(6)},${p.lon.toFixed(6)}`;
  const middle = route.slice(1, -1).map(at).join("|");
  return (
    `https://www.google.com/maps/dir/?api=1&travelmode=walking&origin=${at(route[0])}` +
    `&destination=${at(route[route.length - 1])}${middle ? `&waypoints=${encodeURIComponent(middle)}` : ""}`
  );
}
