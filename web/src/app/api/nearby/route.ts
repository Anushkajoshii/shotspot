import { NextResponse } from "next/server";
import { clampRadius, roundCoord } from "@/lib/explore";
import { getNearby } from "@/lib/supabase";

/**
 * GET /api/nearby?lat=..&lon=..&r=5000  (Near Me)
 *
 * The visitor's position is rounded to about 100 m here, before it goes
 * anywhere else, and is used for this one search: it isn't logged or stored.
 */
export async function GET(request: Request) {
  const q = new URL(request.url).searchParams;
  const lat = Number(q.get("lat"));
  const lon = Number(q.get("lon"));
  if (!q.get("lat") || !q.get("lon") || !Number.isFinite(lat) || !Number.isFinite(lon)
      || Math.abs(lat) > 90 || Math.abs(lon) > 180) {
    return NextResponse.json({ error: "bad_location" }, { status: 400 });
  }
  const places = await getNearby(roundCoord(lat), roundCoord(lon), clampRadius(Number(q.get("r") ?? 5000)));
  if (places === null) return NextResponse.json({ error: "unavailable" }, { status: 503 });
  return NextResponse.json({ places }, { headers: { "Cache-Control": "no-store" } });
}
