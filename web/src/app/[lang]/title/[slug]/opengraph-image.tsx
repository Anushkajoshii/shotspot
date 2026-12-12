import { getProduction, getProductionTrail } from "@/lib/supabase";
import { idFromSlug } from "@/lib/explore";
import { CARD_SIZE, CARD_TYPE, shareCard } from "@/lib/shareCard";

export const size = CARD_SIZE;
export const contentType = CARD_TYPE;
export const alt = "Where a film was shot, on ShotSpot";

const KIND: Record<string, string> = { film: "Film", series: "Series", music_video: "Music video", youtube: "Video" };

export default async function Image({ params }: { params: Promise<{ lang: string; slug: string }> }) {
  const { slug } = await params;
  const id = idFromSlug(slug);
  const [prod, trail] = id === null ? [null, null] : await Promise.all([getProduction(id), getProductionTrail(id)]);
  if (!prod) return shareCard({ kicker: "Filming spots", title: "Find where it was filmed", lines: [] });
  const stops = trail ?? [];
  // A stop named after its own city is "shot in Mumbai", not a spot.
  const spots = [...new Set(stops.filter((s) => s.place_name !== s.city).map((s) => s.place_name))];
  const city = stops[0]?.city;
  return shareCard({
    kicker: `${KIND[prod.type] ?? "Title"}${prod.year ? ` · ${prod.year}` : ""} · Where it was shot`,
    title: prod.title,
    lines: [
      spots.length
        ? `Shot at ${spots.slice(0, 3).join(", ")}${spots.length > 3 ? ` and ${spots.length - 3} more` : ""}`
        : city ? `Shot in ${city}` : "",
      spots.length ? "Visit the spots on ShotSpot" : "Know the exact spot? Tell ShotSpot",
    ],
  });
}
