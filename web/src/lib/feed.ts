/** The "New on ShotSpot" feed: types and pure helpers (no network). */

export type FeedKind = "place" | "production" | "shot" | "event";
export type ProductionType = "film" | "series" | "music_video" | "youtube";

/** One row from the database's feed() function. */
export interface FeedItem {
  item_kind: FeedKind;
  item_id: number;
  title: string;
  subtitle: string | null;
  production_type: ProductionType | null;
  place_id: number | null;
  production_id: number | null;
  lat: number | null;
  lon: number | null;
  poster_url: string | null;
  added_at: string;
  source: string | null;
  source_url: string | null;
}

/** The filter chips, in the order they appear. */
export const FILTERS = ["all", "film", "series", "music_video", "youtube", "place", "event"] as const;
export type Filter = (typeof FILTERS)[number];

export function matches(item: FeedItem, filter: Filter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "place":
    case "event":
      return item.item_kind === filter;
    default:
      return item.production_type === filter;
  }
}

/** Only the chips that would show something, so nobody taps into an empty list. */
export function availableFilters(items: FeedItem[]): Filter[] {
  return FILTERS.filter((f) => f === "all" || items.some((i) => matches(i, f)));
}

const KINDS = new Set<FeedKind>(["place", "production", "shot", "event"]);
const TYPES = new Set<ProductionType>(["film", "series", "music_video", "youtube"]);

/**
 * Keep only well-formed rows. The data comes from our own database, but the
 * page must never break (or render something odd) if a row is unexpected.
 */
export function cleanFeed(rows: unknown): FeedItem[] {
  if (!Array.isArray(rows)) return [];
  return rows.filter((r): r is FeedItem => {
    if (!r || typeof r !== "object") return false;
    const x = r as Record<string, unknown>;
    return (
      KINDS.has(x.item_kind as FeedKind) &&
      typeof x.item_id === "number" &&
      typeof x.title === "string" &&
      x.title.length > 0 &&
      typeof x.added_at === "string" &&
      !Number.isNaN(Date.parse(x.added_at)) &&
      (x.production_type == null || TYPES.has(x.production_type as ProductionType)) &&
      (x.source_url == null || (typeof x.source_url === "string" && /^https:\/\//.test(x.source_url))) &&
      (x.poster_url == null || (typeof x.poster_url === "string" && /^https:\/\//.test(x.poster_url)))
    );
  });
}

/**
 * Spread items out so one place doesn't fill the screen: take one item from
 * each place in turn (round-robin), keeping each place's own order. Items
 * keep their newest-first order across rounds.
 */
export function diversify(items: FeedItem[]): FeedItem[] {
  const groups = new Map<string, FeedItem[]>();
  for (const item of items) {
    const key = item.subtitle ?? `${item.item_kind}:${item.item_id}`;
    const list = groups.get(key);
    if (list) list.push(item);
    else groups.set(key, [item]);
  }
  const queues = [...groups.values()];
  const out: FeedItem[] = [];
  for (let round = 0; out.length < items.length; round++) {
    for (const q of queues) if (round < q.length) out.push(q[round]);
  }
  return out;
}

/** Map link for an item with coordinates (OpenStreetMap, no tracking). */
export function mapUrl(item: FeedItem): string | null {
  if (item.lat == null || item.lon == null) return null;
  const lat = item.lat.toFixed(5);
  const lon = item.lon.toFixed(5);
  return `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=15/${lat}/${lon}`;
}
