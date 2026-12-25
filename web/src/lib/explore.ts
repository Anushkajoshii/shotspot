/** Explore pages: addresses, city order and data shapes. Pure: no network. */

import type { Locale } from "@/i18n/config";
import type { ProductionType } from "./feed";

// ---- Addresses ----------------------------------------------------------------

/** "Gateway of India" -> "gateway-of-india". Non-Latin names give "" (the id alone is enough). */
export function slugify(name: string): string {
  return name
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60)
    .replace(/-+$/g, "");
}

/** "/en/place/12-gateway-of-india" -> 12. Anything else -> null. */
export function idFromSlug(slug: string): number | null {
  const m = /^(\d{1,12})(?:-|$)/.exec(slug);
  if (!m) return null;
  const id = Number(m[1]);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

const withSlug = (id: number, name: string) => {
  const s = slugify(name);
  return s ? `${id}-${s}` : String(id);
};

export const placePath = (lang: Locale, id: number, name: string) => `/${lang}/place/${withSlug(id, name)}`;
export const titlePath = (lang: Locale, id: number, title: string) => `/${lang}/title/${withSlug(id, title)}`;
export const starPath = (lang: Locale, id: number, name: string) => `/${lang}/star/${withSlug(id, name)}`;
export const cityPath = (lang: Locale, city: string) => `/${lang}/explore/${slugify(city)}`;

// ---- Cities -------------------------------------------------------------------

/** ShotSpot knows one city, in depth (ADR-024). */
export const HOME_CITY = "Mumbai";
export const FEATURED_CITIES = [HOME_CITY];

export function sortCities<T extends { city: string; shots: number }>(cities: T[]): T[] {
  const rank = (c: T) => {
    const i = FEATURED_CITIES.indexOf(c.city);
    return i === -1 ? FEATURED_CITIES.length : i;
  };
  return [...cities].sort((a, b) => rank(a) - rank(b) || b.shots - a.shots || a.city.localeCompare(b.city));
}

// ---- Safety -------------------------------------------------------------------

/** Only https links ever reach an href or src. */
export function safeUrl(url: unknown): string | null {
  return typeof url === "string" && /^https:\/\/[^\s"'<>]+$/.test(url) ? url : null;
}

/**
 * Whether TMDB's posters may be shown. TMDB's free API terms cover
 * non-commercial use only (ADR-026): set NEXT_PUBLIC_TMDB_IMAGES=off before
 * the site earns money without a TMDB commercial licence, and every poster
 * falls back to the lettered tile.
 */
export const tmdbImages = () => process.env.NEXT_PUBLIC_TMDB_IMAGES !== "off";

/** A TMDB poster at the size wanted, or null if it isn't one of TMDB's image links. */
export function posterUrl(url: unknown, size: "w154" | "w342" = "w342"): string | null {
  if (!tmdbImages()) return null;
  const safe = safeUrl(url);
  const m = safe && /^https:\/\/image\.tmdb\.org\/t\/p\/w\d+(\/[A-Za-z0-9_-]+\.(?:jpg|png|webp))$/.exec(safe);
  return m ? `https://image.tmdb.org/t/p/${size}${m[1]}` : null;
}

// ---- Data shapes (from db/migrations/0005 and 0008) -------------------------------

export interface CitySummary {
  city: string;
  country: string;
  places: number;
  shots: number;
  lat: number;
  lon: number;
}

export interface Photo {
  url: string;
  author: string;
  licence: string;
  licence_url: string | null;
  source_url: string | null;
}

export interface ProductionRef {
  id: number;
  title: string;
  type: ProductionType;
  year: number | null;
  poster_url: string | null;
  scene_note?: string | null;
  role?: string | null;
}

export interface PlaceDetail {
  id: number;
  name: string;
  city: string;
  country: string;
  lat: number;
  lon: number;
  precision: "city" | "area" | "spot";
  wikidata_qid: string | null;
  source_url: string | null;
  photo: Photo | null;
  productions: ProductionRef[];
  nearby: { id: number; name: string; city: string; distance_m: number }[];
}

export interface CityPlace {
  place_id: number;
  name: string;
  city: string;
  country: string;
  lat: number;
  lon: number;
  precision: "city" | "area" | "spot";
  popularity: number;
  productions: ProductionRef[];
  /** Photos of it in the live recognition index; null or missing: not counted yet. */
  index_photos?: number | null;
}

export interface ProductionDetail {
  id: number;
  title: string;
  type: ProductionType;
  year: number | null;
  poster_url: string | null;
  imdb_id: string | null;
  wikidata_qid: string | null;
  youtube_id: string | null;
  source_url: string | null;
  people: { id: number; name: string; role: "actor" | "singer" | "director" }[];
}

export interface TrailStop {
  place_id: number;
  place_name: string;
  city: string;
  country: string;
  lat: number;
  lon: number;
  scene_note?: string | null;
  episode?: string | null;
  kind?: string;
  title?: string | null;
  production_id?: number | null;
  event_date?: string | null;
  source_url?: string | null;
}

export interface PersonDetail {
  id: number;
  name: string;
  wikidata_qid: string | null;
  source_url: string | null;
  productions: ProductionRef[];
}

/** Map points for a trail: one per place, with how many stops are there. */
export function trailPoints(stops: TrailStop[]): { id: number; name: string; lat: number; lon: number; count: number }[] {
  const byPlace = new Map<number, { id: number; name: string; lat: number; lon: number; count: number }>();
  for (const s of stops) {
    const p = byPlace.get(s.place_id);
    if (p) p.count += 1;
    else byPlace.set(s.place_id, { id: s.place_id, name: s.place_name, lat: s.lat, lon: s.lon, count: 1 });
  }
  return [...byPlace.values()];
}

/** "457 m" / "2.8 km" */
/**
 * How well photo search knows a place, from its photos in the live index
 * (ADR-022, Mumbai test set): 10+ photos, right first time 85-92% of the time;
 * 5-9, about 70%; under 5, about a third. null: not counted, so say nothing.
 */
export type Coverage = "known" | "some" | "few";

export function coverage(indexPhotos: number | null | undefined): Coverage | null {
  if (indexPhotos == null || !Number.isFinite(indexPhotos)) return null;
  return indexPhotos >= 10 ? "known" : indexPhotos >= 5 ? "some" : "few";
}

/** Map pin dot per coverage: solid (known), ringed (some photos), grey (few). */
export const PIN: Record<Coverage, string> = {
  known: "border-2 border-white bg-[var(--accent)]",
  some: "border-[3px] border-[var(--accent)] bg-white",
  few: "border-2 border-white bg-neutral-400",
};

export function formatDistance(m: number): string {
  return m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1).replace(/\.0$/, "")} km`;
}

/** One place from nearby_places() (db/migrations/0012). */
export interface NearbyPlace {
  place_id: number;
  name: string;
  city: string;
  country: string;
  lat: number;
  lon: number;
  precision: "city" | "area" | "spot";
  distance_m: number;
  popularity: number;
  productions: ProductionRef[];
}

/** Rounded to 3 decimals (about 100 m): enough to find spots, not to find a person. */
export function roundCoord(x: number): number {
  return Math.round(x * 1000) / 1000;
}

/** Search radius in metres, limited to what Near Me offers. */
export function clampRadius(r: number): number {
  return Number.isFinite(r) ? Math.min(Math.max(Math.round(r), 500), 50_000) : 5000;
}
