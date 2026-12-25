import "server-only";
import { cleanFeed, diversify, type FeedItem } from "./feed";
import type {
  CityPlace,
  NearbyPlace,
  CitySummary,
  PersonDetail,
  PlaceDetail,
  ProductionDetail,
  TrailStop,
} from "./explore";
import { HOME_CITY, posterUrl } from "./explore";
import { filmMap, type FilmLinks, type FilmMapData } from "./filmMap";

/**
 * Read-only calls to ShotSpot's public database functions (db/migrations).
 *
 * Uses Supabase's public (publishable / anon) key, which is safe to expose:
 * Row Level Security decides what it can see. Runs on the server, so pages
 * come with their data already in them.
 */
const SUPABASE_URL = (process.env.NEXT_PUBLIC_SUPABASE_URL ?? "").replace(/\/$/, "");
const SUPABASE_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "";

/** How long the server reuses an answer before asking the database again. */
const REVALIDATE_SECONDS = 300;

export function supabaseConfigured(): boolean {
  // https only, except a database on this computer during development.
  const ok = /^https:\/\//.test(SUPABASE_URL) || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(SUPABASE_URL);
  return ok && SUPABASE_KEY.length > 0;
}

async function rpc(name: string, args: Record<string, unknown>, revalidate = REVALIDATE_SECONDS): Promise<unknown> {
  const res = await fetch(`${SUPABASE_URL}/rest/v1/rpc/${name}`, {
    method: "POST",
    // New-style keys (sb_publishable_…) go only in the apikey header.
    headers: { apikey: SUPABASE_KEY, "Content-Type": "application/json" },
    body: JSON.stringify(args),
    next: { revalidate },
    signal: AbortSignal.timeout(8000),
  });
  if (!res.ok) throw new Error(`Supabase ${name} answered ${res.status}`);
  return res.json();
}

/**
 * The newest items for the home page, spread across places.
 * Returns null when the feed can't be loaded, so the page can still render.
 */
export async function getFeed(days = 14): Promise<FeedItem[] | null> {
  if (!supabaseConfigured()) return null;
  try {
    return diversify(cleanFeed(await rpc("feed", { days, max_results: 200 })));
  } catch (err) {
    // Log the kind of failure only; never the key or full URL.
    console.error("feed unavailable:", err instanceof Error ? err.name : "unknown");
    return null;
  }
}

/** Detail pages change slowly; reuse answers for an hour. */
const PAGE_REVALIDATE = 3600;

/**
 * Call a function for a page. Returns null on any failure (the page then
 * shows "not found" or an unavailable note instead of crashing).
 */
async function forPage<T>(
  name: string,
  args: Record<string, unknown>,
  check: (x: unknown) => boolean,
  revalidate = PAGE_REVALIDATE,
): Promise<T | null> {
  if (!supabaseConfigured()) return null;
  try {
    const data = await rpc(name, args, revalidate);
    return check(data) ? (data as T) : null;
  } catch (err) {
    console.error(`${name} unavailable:`, err instanceof Error ? err.name : "unknown");
    return null;
  }
}

const isObject = (x: unknown) => !!x && typeof x === "object" && !Array.isArray(x);
const isList = (x: unknown) => Array.isArray(x);

export const getCities = () => forPage<CitySummary[]>("explore_cities", {}, isList);
export const getCityPlaces = (city: string) =>
  forPage<CityPlace[]>("explore_city", { city_name: city, max_results: 500 }, isList);
export const getPlace = (id: number) => forPage<PlaceDetail>("place_detail", { p_place_id: id }, isObject);
export const getProduction = (id: number) =>
  forPage<ProductionDetail>("production_detail", { p_production_id: id }, isObject);
export const getProductionTrail = (id: number) =>
  forPage<TrailStop[]>("production_trail", { p_production_id: id }, isList);
export const getPerson = (id: number) => forPage<PersonDetail>("person_detail", { p_person_id: id }, isObject);
export const getPersonTrail = (id: number) => forPage<TrailStop[]>("person_trail", { p_person_id: id }, isList);

/** What ShotSpot still needs (migration 0023): thin spots and films with no spot. */
export interface WorkList {
  thin: { id: number; name: string; index_photos: number; popularity: number }[];
  films: { id: number; title: string; type: string; year: number | null }[];
}
const isWorkList = (x: unknown) =>
  isObject(x) && Array.isArray((x as WorkList).thin) && Array.isArray((x as WorkList).films);
export const getWorkList = (city = "Mumbai") => forPage<WorkList>("work_list", { p_city: city }, isWorkList);

/** Totals of real searches per model version (migration 0022): never single searches. */
export interface ModelStats {
  model_version: string;
  searches: number;
  answered: number;
  rated: number;
  thumbs_up: number;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
}
export const getModelStats = (days = 30) => forPage<ModelStats[]>("model_stats", { p_days: days }, isList, 600);

/**
 * Every row of a public table, for the sitemap. Supabase returns at most
 * 1000 rows per request, so this reads page by page (capped at 20 pages).
 */
export async function listAll<T>(table: "places" | "productions" | "shots", select: string): Promise<T[]> {
  if (!supabaseConfigured()) return [];
  const out: T[] = [];
  try {
    for (let page = 0; page < 20; page++) {
      const from = page * 1000;
      const res = await fetch(`${SUPABASE_URL}/rest/v1/${table}?select=${select}&order=id`, {
        headers: { apikey: SUPABASE_KEY, Range: `${from}-${from + 999}`, "Range-Unit": "items" },
        next: { revalidate: PAGE_REVALIDATE },
        signal: AbortSignal.timeout(8000),
      });
      if (!res.ok) break;
      const rows = (await res.json()) as T[];
      out.push(...rows);
      if (rows.length < 1000) break;
    }
  } catch (err) {
    console.error(`${table} list unavailable:`, err instanceof Error ? err.name : "unknown");
  }
  return out;
}

/** The full-screen map and the game: every Mumbai place with all of its films. */
export async function getFilmMap(): Promise<FilmMapData | null> {
  const [places, shots, titles] = await Promise.all([
    getCityPlaces(HOME_CITY),
    // Row-level security returns live shots only; the filter states it too.
    listAll<FilmLinks["shots"][number]>("shots", "place_id,production_id&status=eq.live"),
    listAll<FilmLinks["titles"][number]>("productions", "id,title,type,year,poster_url"),
  ]);
  return places?.length ? filmMap(places, (u) => posterUrl(u, "w154"), { shots, titles }) : null;
}

/**
 * Places with live filming spots near a point (Near Me). The caller rounds the
 * point first; answers are reused for 5 minutes per rounded point.
 */
export const getNearby = (lat: number, lon: number, radiusM: number) =>
  forPage<NearbyPlace[]>(
    "nearby_places",
    { p_lat: lat, p_lon: lon, radius_m: radiusM, max_results: 100 },
    isList,
    REVALIDATE_SECONDS,
  );

/** A Wikidata item ID, as the recognition API returns it (e.g. "Q864862"). */
export const isQid = (x: string) => /^Q[1-9]\d{0,11}$/.test(x);

/**
 * The live place with this Wikidata ID. The recognition API's own list of
 * titles comes with the model and only changes with a model release; this
 * one includes everything the weekly job has added since.
 */
export async function getPlaceByQid(qid: string): Promise<PlaceDetail | null> {
  if (!supabaseConfigured() || !isQid(qid)) return null;
  try {
    const res = await fetch(`${SUPABASE_URL}/rest/v1/places?select=id&wikidata_qid=eq.${qid}&limit=1`, {
      headers: { apikey: SUPABASE_KEY },
      next: { revalidate: REVALIDATE_SECONDS },
      signal: AbortSignal.timeout(8000),
    });
    if (!res.ok) return null;
    const rows = (await res.json()) as { id: number }[];
    return rows[0] ? await getPlace(rows[0].id) : null;
  } catch (err) {
    console.error("place by qid unavailable:", err instanceof Error ? err.name : "unknown");
    return null;
  }
}
