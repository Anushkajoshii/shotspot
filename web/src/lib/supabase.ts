import "server-only";
import { cleanFeed, diversify, type FeedItem } from "./feed";

/**
 * Read-only calls to ShotSpot's public database functions (docs/database.md).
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
  return /^https:\/\//.test(SUPABASE_URL) && SUPABASE_KEY.length > 0;
}

async function rpc(name: string, args: Record<string, unknown>): Promise<unknown> {
  const res = await fetch(`${SUPABASE_URL}/rest/v1/rpc/${name}`, {
    method: "POST",
    // New-style keys (sb_publishable_…) go only in the apikey header.
    headers: { apikey: SUPABASE_KEY, "Content-Type": "application/json" },
    body: JSON.stringify(args),
    next: { revalidate: REVALIDATE_SECONDS },
    signal: AbortSignal.timeout(5000),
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
