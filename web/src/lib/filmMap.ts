import type { CityPlace, ProductionRef } from "./explore";
import { slugify } from "./explore";
import type { Clue, Spot } from "./guessr";

/** The full-screen map's data: small enough to send with the page. Pure. */
export interface MapPlace { id: number; name: string; lat: number; lon: number; films: number[] }
export interface MapFilm { id: number; title: string; year: number | null; type: ProductionRef["type"]; poster: string | null }
export interface FilmMapData { places: MapPlace[]; films: MapFilm[]; citywide: number[] }

/** Every live film-to-place link and every title, straight from the public tables. */
export interface FilmLinks {
  shots: { place_id: number; production_id: number }[];
  titles: { id: number; title: string; type: ProductionRef["type"]; year: number | null; poster_url: string | null }[];
}

/**
 * Exact spots become dots. A title known only as "Mumbai" goes in `citywide`,
 * so a search for it can say so instead of finding nothing.
 *
 * `links` holds every film: explore_city() lists at most 20 per place, and Film
 * City has over 50. Without it (tables unreachable) those 20 still make a map.
 */
export function filmMap(all: CityPlace[], poster: (url: unknown) => string | null, links?: FilmLinks): FilmMapData {
  const full = !!links && links.shots.length > 0 && links.titles.length > 0;
  const titles = full ? links.titles : [...new Map(all.flatMap((p) => p.productions).map((x) => [x.id, x])).values()];
  const films = new Map<number, MapFilm>(
    [...titles]
      .sort((a, b) => (b.year ?? 0) - (a.year ?? 0) || a.title.localeCompare(b.title))
      .map((x) => [x.id, { id: x.id, title: x.title, year: x.year, type: x.type, poster: poster(x.poster_url) }]),
  );
  const order = new Map([...films.keys()].map((id, i) => [id, i]));
  const at = new Map<number, Set<number>>();
  const pairs = full ? links.shots : all.flatMap((p) => p.productions.map((x) => ({ place_id: p.place_id, production_id: x.id })));
  for (const s of pairs) {
    if (films.has(s.production_id)) at.set(s.place_id, (at.get(s.place_id) ?? new Set()).add(s.production_id));
  }
  const places = all
    .filter((p) => p.precision === "spot")
    .map((p) => ({
      id: p.place_id, name: p.name, lat: p.lat, lon: p.lon,
      films: [...(at.get(p.place_id) ?? [])].sort((a, b) => (order.get(a) ?? 0) - (order.get(b) ?? 0)),
    }));
  const onMap = new Set(places.flatMap((p) => p.films));
  return { places, films: [...films.values()], citywide: [...films.keys()].filter((id) => !onMap.has(id)) };
}

export type Hit =
  | { kind: "place"; id: number; name: string; films: number }
  | { kind: "film"; id: number; name: string; year: number | null; places: number[] };

/** Places and films whose name holds every word typed; names that start with it first. */
export function searchMap(data: FilmMapData, typed: string, max = 8): Hit[] {
  const q = slugify(typed);
  if (!q) return [];
  const words = q.split("-");
  const score = (name: string) => {
    const s = slugify(name);
    if (!words.every((w) => s.includes(w))) return 0;
    return s === q ? 4 : s.startsWith(q) ? 3 : s.includes(`-${q}`) ? 2 : 1;
  };
  const at = new Map<number, number[]>();
  for (const p of data.places) for (const f of p.films) at.set(f, [...(at.get(f) ?? []), p.id]);
  const hits: { s: number; hit: Hit }[] = [];
  for (const p of data.places) {
    const s = score(p.name);
    if (s) hits.push({ s: s + (p.films.length ? 0.5 : 0), hit: { kind: "place", id: p.id, name: p.name, films: p.films.length } });
  }
  for (const f of data.films) {
    const s = score(f.title);
    const places = at.get(f.id) ?? [];
    if (s) hits.push({ s: s + (places.length ? 0.6 : 0), hit: { kind: "film", id: f.id, name: f.title, year: f.year, places } });
  }
  return hits.sort((a, b) => b.s - a.s || a.hit.name.localeCompare(b.hit.name)).slice(0, max).map((h) => h.hit);
}

/** What Surprise me found: a place, or a movie and the place it was shot at. */
export interface Surprise { place: MapPlace; film: number | null }

/**
 * A random filming spot, told as a place or as one of its movies, half and half.
 * The place is drawn first, so Film City's 50-odd films don't win every time.
 * `seen` lists the places already shown: the latest half of the pool is skipped.
 */
export function surprise(places: MapPlace[], seen: number[] = [], rand: () => number = Math.random): Surprise | null {
  const filmed = places.filter((p) => p.films.length > 0);
  const skip = Math.floor(filmed.length / 2);
  const recent = new Set(skip ? seen.slice(-skip) : []);
  const pool = filmed.filter((p) => !recent.has(p.id));
  const place = pool[Math.floor(rand() * pool.length)];
  if (!place) return null;
  return { place, film: rand() < 0.5 ? place.films[Math.floor(rand() * place.films.length)] : null };
}

/** How far the camera pulls out, where it drifts and how close it lands: new each time. */
export function flight(rand: () => number = Math.random): { out: number; drift: [number, number]; close: number } {
  return {
    out: 8.6 + rand() * 1.6,
    drift: [(rand() - 0.5) * 0.24, (rand() - 0.5) * 0.24],
    close: 14 + rand() * 2.2,
  };
}

/** What the game needs: each spot by name, and one clue per film with an exact spot. */
export function gameData(data: FilmMapData): { spots: Spot[]; films: Clue[] } {
  const film = new Map(data.films.map((f) => [f.id, f]));
  const spots = data.places.map((p) => ({
    id: p.id, name: p.name, lat: p.lat, lon: p.lon, films: p.films.slice(0, 3).map((id) => film.get(id)?.title ?? ""),
  }));
  const at = new Map<number, Spot[]>();
  data.places.forEach((p, i) => p.films.forEach((id) => at.set(id, [...(at.get(id) ?? []), spots[i]])));
  const films = [...at].flatMap(([id, where]) => {
    const f = film.get(id);
    return f ? [{ key: `film-${id}`, spots: where, film: { title: f.title, year: f.year, poster: f.poster } }] : [];
  });
  return { spots, films };
}
