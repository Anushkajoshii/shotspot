import { NextResponse } from "next/server";
import { getCities, getCityPlaces } from "@/lib/supabase";
import type { WrappedPlace } from "@/lib/wrapped";

/** Rebuilt at most once an hour; it's the same public list for everyone. */
export const revalidate = 3600;

/**
 * GET /api/wrapped-places: every filming spot with a known location (exact or
 * area-level) and a few of its titles. Public catalogue data only. Wrapped
 * downloads this and matches photo locations against it in the browser, so
 * nobody's photo locations are ever sent here.
 */
export async function GET() {
  const cities = await getCities();
  if (!cities) return NextResponse.json({ error: "unavailable" }, { status: 503 });
  const lists = await Promise.all(cities.map((c) => getCityPlaces(c.city)));
  const places: WrappedPlace[] = lists
    .flatMap((l) => l ?? [])
    .filter((p) => p.precision !== "city" && p.productions.length > 0)
    .map((p) => ({
      id: p.place_id,
      name: p.name,
      city: p.city,
      lat: Math.round(p.lat * 1e5) / 1e5,
      lon: Math.round(p.lon * 1e5) / 1e5,
      precision: p.precision as "spot" | "area",
      titles: p.productions.slice(0, 3).map((x) => x.title),
    }));
  return NextResponse.json({ places }, { headers: { "Cache-Control": "public, max-age=600, s-maxage=3600" } });
}
