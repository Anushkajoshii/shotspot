import { ImageResponse } from "next/og";

/** Share cards (build plan M18): text only, so no photo licence is involved. */
export const CARD_SIZE = { width: 1200, height: 630 };
export const CARD_TYPE = "image/png";

const PAPER = "#f5f0e6";
const INK = "#17130e";
const MUTED = "#5d554b";
const ACCENT = "#9b2a1c";

/** Cut to a length that fits the card, on a word if one is near. */
export function clip(text: string, max: number): string {
  const t = text.trim();
  if (t.length <= max) return t;
  const cut = t.slice(0, max - 1);
  const space = cut.lastIndexOf(" ");
  return `${space > max * 0.6 ? cut.slice(0, space) : cut}…`;
}

export function shareCard({ kicker, title, lines }: { kicker: string; title: string; lines: string[] }) {
  const name = clip(title, 70);
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: PAPER, color: INK, padding: "56px 72px" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingBottom: 18 }}>
          <div style={{ display: "flex", fontSize: 40, fontStyle: "italic", fontWeight: 700 }}>ShotSpot</div>
          <div style={{ display: "flex", fontSize: 20, letterSpacing: 4, color: MUTED }}>MUMBAI EDITION</div>
        </div>
        {/* the magazine's double rule */}
        <div style={{ display: "flex", height: 1, background: INK }} />
        <div style={{ display: "flex", height: 1, background: INK, marginTop: 3 }} />
        <div style={{ display: "flex", marginTop: 56, fontSize: 24, letterSpacing: 5, color: ACCENT, fontWeight: 700 }}>
          {clip(kicker, 60).toUpperCase()}
        </div>
        <div style={{ display: "flex", marginTop: 16, fontSize: name.length > 34 ? 64 : 84, fontWeight: 700, lineHeight: 1.05, letterSpacing: -2 }}>
          {name}
        </div>
        <div style={{ display: "flex", flexDirection: "column", marginTop: "auto", fontSize: 28, color: MUTED }}>
          {lines.filter(Boolean).slice(0, 2).map((l) => (
            <div key={l} style={{ display: "flex" }}>{clip(l, 80)}</div>
          ))}
        </div>
      </div>
    ),
    CARD_SIZE,
  );
}
