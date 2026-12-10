/** The "New on ShotSpot" feed: types and pure helpers (no network). */

import { googleDirections } from "./directions";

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
  /** How exact the place is: "spot", "area" or "city" (migration 0017). */
  place_precision?: string | null;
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

/**
 * Directions to an item's place in Google Maps (opens the app on phones).
 * None for a whole city: directions to the middle of Mumbai help nobody.
 */
export function mapUrl(item: FeedItem): string | null {
  if (item.lat == null || item.lon == null || item.place_precision === "city") return null;
  return googleDirections(item.lat, item.lon);
}

/**
 * Where "Source" leads, and what it says on hover. A spot read from a place's
 * Wikipedia article (source "wikipedia") links to that article, which is the
 * page that says the title was filmed there; the link jumps to and highlights
 * the title's name in it (a text fragment), so it doesn't look like a link
 * about the place alone.
 */
export function sourceLink(item: FeedItem): { href: string; label: string } | null {
  if (!item.source_url) return null;
  let url: URL;
  try {
    url = new URL(item.source_url);
  } catch {
    return null;
  }
  if (!url.hostname.endsWith(".wikipedia.org")) {
    return { href: item.source_url, label: url.hostname.replace(/^www\./, "") };
  }
  const page = decodeURIComponent(url.pathname.replace(/^\/wiki\//, "")).replace(/_/g, " ");
  if (item.source === "wikipedia" && item.production_id != null && !url.hash) {
    url.hash = `:~:text=${encodeURIComponent(item.title)}`;
  }
  return { href: url.toString(), label: `Wikipedia: ${page}` };
}
