import { NextResponse } from "next/server";
import { getPlaceByQid, isQid } from "@/lib/supabase";

/**
 * GET /api/place-films?qid=Q864862
 *
 * The films and series filmed at a recognised place, from the live database,
 * so a result shows titles added after the model was released.
 */
export async function GET(request: Request) {
  const qid = new URL(request.url).searchParams.get("qid") ?? "";
  if (!isQid(qid)) return NextResponse.json({ error: "bad_qid" }, { status: 400 });
  const place = await getPlaceByQid(qid);
  if (!place) return NextResponse.json({ error: "not_found" }, { status: 404 });
  const productions = place.productions.map(({ id, title, type, year }) => ({ id, title, type, year }));
  return NextResponse.json(
    { place_id: place.id, name: place.name, productions },
    { headers: { "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600" } },
  );
}
