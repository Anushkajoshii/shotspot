import { NextResponse } from "next/server";
import { safeUrl } from "@/lib/explore";
import { getPlace } from "@/lib/supabase";

/** GET /api/place?id=360: a place's credited photo, for the card on the map. */
export async function GET(request: Request) {
  const id = new URL(request.url).searchParams.get("id") ?? "";
  if (!/^[1-9]\d{0,9}$/.test(id)) return NextResponse.json({ error: "bad_id" }, { status: 400 });
  const place = await getPlace(Number(id));
  if (!place) return NextResponse.json({ error: "not_found" }, { status: 404 });
  const p = place.photo;
  const url = safeUrl(p?.url);
  const photo = p && url ? { url, author: p.author, licence: p.licence, source: safeUrl(p.source_url) } : null;
  return NextResponse.json(
    { id: place.id, photo },
    { headers: { "Cache-Control": "public, s-maxage=3600, stale-while-revalidate=86400" } },
  );
}
