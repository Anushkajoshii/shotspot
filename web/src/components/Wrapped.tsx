"use client";

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { ListLink } from "./ListLink";
import { readPhotoDetails } from "@/lib/exif";
import { placePath } from "@/lib/explore";
import { matchVisits, summarise, type PhotoPoint, type Summary, type Visit, type WrappedPlace } from "@/lib/wrapped";
import type { Locale } from "@/i18n/config";

export interface WrappedText {
  title: string;
  intro: string;
  choose: string;
  privacy: string;
  reading: string;
  loadingSpots: string;
  result: string;
  noGps: string;
  noVisits: string;
  unavailable: string;
  cardTitle: string;
  spots: string;
  spotsOne: string;
  cities: string;
  mostVisited: string;
  download: string;
  share: string;
  again: string;
  photosAt: string;
  photosAtOne: string;
}

const MAX_PHOTOS = 500;

/** The words on the card, worked out from the visits (no drawing, so it can be tested). */
export function cardLines(summary: Summary, visits: Visit[], text: WrappedText): { heading: string; big: string; lines: string[] } {
  const years = summary.years ? (summary.years[0] === summary.years[1] ? `${summary.years[0]}` : `${summary.years[0]}–${summary.years[1]}`) : "";
  const lines = visits.slice(0, 3).map((v) => `${v.place.name}${v.place.titles[0] ? ` · ${v.place.titles[0]}` : ""}`);
  if (summary.cities.length) lines.push(text.cities.replace("{cities}", summary.cities.join(", ")));
  if (summary.topTitle) lines.push(text.mostVisited.replace("{title}", summary.topTitle));
  return {
    heading: years ? `${text.cardTitle} ${years}` : text.cardTitle,
    big: summary.spots === 1 ? text.spotsOne : text.spots.replace("{n}", String(summary.spots)),
    lines,
  };
}

/** Text only: the card never contains anyone's photos. */
function drawCard(canvas: HTMLCanvasElement, card: ReturnType<typeof cardLines>) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const W = 1080;
  const H = 1350;
  canvas.width = W;
  canvas.height = H;
  const bg = ctx.createLinearGradient(0, 0, W, H);
  bg.addColorStop(0, "#1d1424");
  bg.addColorStop(1, "#0d0c10");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#f5a524";
  ctx.fillRect(80, 120, 120, 10);
  const font = (size: number, weight = 600) => `${weight} ${size}px system-ui, -apple-system, "Noto Sans Devanagari", sans-serif`;
  ctx.fillStyle = "#f3efe8";
  ctx.font = font(54);
  ctx.fillText(card.heading, 80, 220, W - 160);
  ctx.fillStyle = "#f5a524";
  ctx.font = font(120, 700);
  ctx.fillText(card.big, 80, 400, W - 160);
  ctx.fillStyle = "#f3efe8";
  ctx.font = font(42, 500);
  card.lines.forEach((line, i) => ctx.fillText(line, 80, 540 + i * 90, W - 160));
  ctx.fillStyle = "#a39dad";
  ctx.font = font(36, 500);
  ctx.fillText("ShotSpot · shotspot-by-aj.vercel.app", 80, H - 100, W - 160);
}

type Phase =
  | { kind: "idle" }
  | { kind: "working"; label: string }
  | { kind: "done"; photos: number; withGps: number; visits: Visit[]; summary: Summary }
  | { kind: "error"; message: string };

export function Wrapped({ text, lang }: { text: WrappedText; lang: Locale }) {
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const canvas = useRef<HTMLCanvasElement>(null);
  const [cardUrl, setCardUrl] = useState<string | null>(null);

  async function onFiles(e: ChangeEvent<HTMLInputElement>) {
    const files = [...(e.currentTarget.files ?? [])].slice(0, MAX_PHOTOS);
    e.currentTarget.value = "";
    if (!files.length) return;
    setPhase({ kind: "working", label: text.loadingSpots });
    let places: WrappedPlace[];
    try {
      const res = await fetch("/api/wrapped-places", { signal: AbortSignal.timeout(20_000) });
      if (!res.ok) throw new Error(String(res.status));
      places = ((await res.json()) as { places?: WrappedPlace[] }).places ?? [];
    } catch {
      return setPhase({ kind: "error", message: text.unavailable });
    }
    const points: PhotoPoint[] = [];
    for (let i = 0; i < files.length; i++) {
      setPhase({ kind: "working", label: text.reading.replace("{i}", String(i + 1)).replace("{n}", String(files.length)) });
      const d = await readPhotoDetails(files[i]); // on this device only
      if (d) points.push(d);
    }
    const visits = matchVisits(points, places);
    setPhase({ kind: "done", photos: files.length, withGps: points.length, visits, summary: summarise(visits) });
  }

  // Draw the card once there's something to show.
  useEffect(() => {
    if (phase.kind !== "done" || !phase.visits.length || !canvas.current) return;
    drawCard(canvas.current, cardLines(phase.summary, phase.visits, text));
    let url: string | null = null;
    canvas.current.toBlob((blob) => {
      if (!blob) return;
      url = URL.createObjectURL(blob);
      setCardUrl(url);
    }, "image/png");
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [phase, text]);

  async function share() {
    if (!cardUrl) return;
    const blob = await (await fetch(cardUrl)).blob();
    const file = new File([blob], "shotspot-wrapped.png", { type: "image/png" });
    if (navigator.canShare?.({ files: [file] })) await navigator.share({ files: [file], title: text.cardTitle }).catch(() => undefined);
  }

  const card = "rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6";
  return (
    <div className="flex flex-col gap-6">
      {(phase.kind === "idle" || phase.kind === "error") && (
        <div className={`${card} flex flex-col gap-3`}>
          <p>{text.intro}</p>
          <label className="self-start cursor-pointer rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong">
            {text.choose}
            <input type="file" accept="image/*" multiple onChange={(e) => void onFiles(e)} className="sr-only" />
          </label>
          {phase.kind === "error" && <p role="alert" className="text-sm text-muted">{phase.message}</p>}
          <p className="text-xs text-muted">{text.privacy}</p>
        </div>
      )}

      {phase.kind === "working" && (
        <p role="status" className={card}>{phase.label}</p>
      )}

      {phase.kind === "done" && (
        <>
          <p className="text-sm text-muted">
            {text.result.replace("{photos}", String(phase.photos)).replace("{gps}", String(phase.withGps))}
          </p>
          {phase.withGps === 0 ? (
            <p className={card}>{text.noGps}</p>
          ) : phase.visits.length === 0 ? (
            <p className={card}>{text.noVisits}</p>
          ) : (
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="flex flex-col gap-3">
                <canvas ref={canvas} className="w-full rounded-3xl border border-line shadow-card" aria-label={text.cardTitle} role="img" />
                <div className="flex flex-wrap gap-2">
                  {cardUrl && (
                    <a href={cardUrl} download="shotspot-wrapped.png" className="rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong">
                      {text.download}
                    </a>
                  )}
                  {cardUrl && typeof navigator !== "undefined" && "share" in navigator && (
                    <button type="button" onClick={() => void share()} className="rounded-xl border border-line px-5 py-3 font-semibold hover:border-accent">
                      {text.share}
                    </button>
                  )}
                </div>
              </div>
              <ul className={`${card} divide-y divide-line self-start`}>
                {phase.visits.map((v) => (
                  <li key={v.place.id} className="py-2.5">
                    <ListLink href={placePath(lang, v.place.id, v.place.name)} className="font-medium hover:text-accent">
                      {v.place.name}
                    </ListLink>
                    <span className="block text-xs text-muted">
                      {v.place.city}
                      {v.place.titles.length ? ` · ${v.place.titles.join(", ")}` : ""}
                      {" · "}
                      {v.photos === 1 ? text.photosAtOne : text.photosAt.replace("{n}", String(v.photos))}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <button type="button" onClick={() => setPhase({ kind: "idle" })} className="self-start rounded-xl border border-line px-4 py-2 text-sm hover:border-accent">
            {text.again}
          </button>
        </>
      )}
    </div>
  );
}
