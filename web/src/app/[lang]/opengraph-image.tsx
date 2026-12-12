import { CARD_SIZE, CARD_TYPE, shareCard } from "@/lib/shareCard";

export const size = CARD_SIZE;
export const contentType = CARD_TYPE;
export const alt = "ShotSpot: find where a Mumbai film scene was shot";

export default function Image() {
  return shareCard({
    kicker: "Film tourism, Mumbai",
    title: "Upload a frame, find the spot",
    lines: ["Mumbai's filming spots, and the films shot at them", "Photo search that says when it doesn't know"],
  });
}
