import { getPlace } from "@/lib/supabase";
import { idFromSlug } from "@/lib/explore";
import { CARD_SIZE, CARD_TYPE, shareCard } from "@/lib/shareCard";

export const size = CARD_SIZE;
export const contentType = CARD_TYPE;
export const alt = "A ShotSpot filming spot";

export default async function Image({ params }: { params: Promise<{ lang: string; slug: string }> }) {
  const { slug } = await params;
  const id = idFromSlug(slug);
  const place = id === null ? null : await getPlace(id);
  if (!place) return shareCard({ kicker: "Filming spots", title: "Find where it was filmed", lines: [] });
  const films = place.productions.map((p) => p.title);
  return shareCard({
    kicker: `Filming spot · ${place.city}`,
    title: place.name,
    lines: [
      films.length ? `Filmed here: ${films.slice(0, 3).join(", ")}${films.length > 3 ? ` and ${films.length - 3} more` : ""}` : "",
      "Upload a photo or a film frame to find the spot",
    ],
  });
}
