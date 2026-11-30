"use client";

import { useEffect, useRef, useState } from "react";
import { ListLink } from "./ListLink";
import { bearing, distance, headingFrom, needsCalibration, screenX, smoothHeading, type OrientationReading } from "@/lib/compass";
import { formatDistance, placePath, type NearbyPlace } from "@/lib/explore";
import type { Locale } from "@/i18n/config";

export interface CameraText {
  start: string;
  starting: string;
  stop: string;
  intro: string;
  privacy: string;
  facing: string;
  calibrate: string;
  noCompass: string;
  noCamera: string;
  noLocation: string;
  none: string;
  unavailable: string;
  turn: string;
  nearMe: string;
}

interface Target {
  id: number;
  name: string;
  bearing: number;
  distance: number;
  titles: string;
}

const RADIUS_M = 2000;
const COMPASS_WAIT_MS = 3000;
const DIRECTIONS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];

type Phase = "idle" | "starting" | "running" | { error: string };

/**
 * Point the phone: labels show which filming spots lie in that direction.
 * The camera picture stays on the phone; it is never sent or recorded.
 */
export function CameraView({ text, lang }: { text: CameraText; lang: Locale }) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const smoothed = useRef<number | null>(null);
  const frame = useRef<number | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [heading, setHeading] = useState<number | null>(null);
  const [calibrate, setCalibrate] = useState(false);
  const [noCompass, setNoCompass] = useState(false);
  const [targets, setTargets] = useState<Target[] | null>(null);

  function stop() {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    smoothed.current = null;
    setHeading(null);
    setTargets(null);
    setPhase("idle");
  }

  // Compass listener while running.
  useEffect(() => {
    if (phase !== "running") return;
    let sawHeading = false;
    const onOrientation = (e: Event) => {
      const reading = e as unknown as OrientationReading;
      const angle = typeof screen !== "undefined" && screen.orientation ? screen.orientation.angle : 0;
      const h = headingFrom(reading, angle);
      setCalibrate(needsCalibration(reading));
      if (h === null) return;
      sawHeading = true;
      smoothed.current = smoothHeading(smoothed.current, h);
      if (frame.current === null) {
        // At most one screen update per frame, however fast the sensor fires.
        frame.current = requestAnimationFrame(() => {
          frame.current = null;
          setHeading(smoothed.current);
        });
      }
    };
    window.addEventListener("deviceorientationabsolute", onOrientation);
    window.addEventListener("deviceorientation", onOrientation);
    const timer = window.setTimeout(() => setNoCompass(!sawHeading), COMPASS_WAIT_MS);
    return () => {
      window.removeEventListener("deviceorientationabsolute", onOrientation);
      window.removeEventListener("deviceorientation", onOrientation);
      window.clearTimeout(timer);
    };
  }, [phase]);

  // Always release the camera when leaving the page.
  useEffect(() => () => stream.current?.getTracks().forEach((t) => t.stop()), []);

  async function start() {
    setPhase("starting");
    setNoCompass(false);
    // iOS asks for motion and compass access, and only from a tap.
    const DOE = (globalThis as { DeviceOrientationEvent?: { requestPermission?: () => Promise<string> } })
      .DeviceOrientationEvent;
    if (DOE?.requestPermission) {
      try {
        if ((await DOE.requestPermission()) !== "granted") setNoCompass(true);
      } catch {
        setNoCompass(true);
      }
    }
    if (!navigator.mediaDevices?.getUserMedia) return setPhase({ error: text.noCamera });
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false,
      });
    } catch {
      return setPhase({ error: text.noCamera });
    }
    if (video.current) {
      video.current.srcObject = stream.current;
      void video.current.play().catch(() => undefined);
    }
    setPhase("running");

    if (!("geolocation" in navigator)) return setTargets([]);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const me = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        try {
          const q = new URLSearchParams({ lat: me.lat.toFixed(5), lon: me.lon.toFixed(5), r: String(RADIUS_M) });
          const res = await fetch(`/api/nearby?${q}`, { signal: AbortSignal.timeout(15_000) });
          if (!res.ok) throw new Error(String(res.status));
          const places = ((await res.json()) as { places?: NearbyPlace[] }).places ?? [];
          // Only exact spots have a real direction (ADR-008).
          setTargets(
            places
              .filter((p) => p.precision === "spot")
              .map((p) => ({
                id: p.place_id,
                name: p.name,
                bearing: bearing(me, p),
                distance: distance(me, p),
                titles: p.productions.slice(0, 2).map((x) => x.title).join(" · "),
              })),
          );
        } catch {
          setPhase({ error: text.unavailable });
        }
      },
      () => setPhase({ error: text.noLocation }),
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 30_000 },
    );
  }

  const running = phase === "running";
  const visible =
    running && heading !== null && targets
      ? targets
          .map((t) => ({ ...t, x: screenX(t.bearing, heading) }))
          .filter((t): t is Target & { x: number } => t.x !== null)
          .sort((a, b) => a.distance - b.distance)
          .slice(0, 6)
      : [];
  const compassLabel = heading === null ? "" : `${DIRECTIONS[Math.round(heading / 45) % 8]} ${Math.round(heading)}°`;

  return (
    <div className="flex flex-col gap-4">
      <div className={`relative overflow-hidden rounded-3xl border border-line bg-black ${running ? "aspect-[3/4] sm:aspect-video" : "hidden"}`}>
        {/* The picture stays on this phone: it is shown, never sent or recorded. */}
        <video ref={video} playsInline muted className="h-full w-full object-cover" aria-hidden="true" />
        {running && (
          <>
            <div className="absolute inset-x-0 top-0 flex justify-center p-3">
              <span className="rounded-full bg-black/60 px-3 py-1 text-sm text-white" aria-live="polite">
                {heading === null ? text.turn : text.facing.replace("{dir}", compassLabel)}
              </span>
            </div>
            {visible.map((t, i) => (
              <ListLink
                key={t.id}
                href={placePath(lang, t.id, t.name)}
                className="absolute max-w-[45%] -translate-x-1/2 rounded-xl bg-black/70 px-3 py-2 text-white shadow-lg backdrop-blur hover:bg-black/85"
                style={{ left: `${(t.x * 100).toFixed(1)}%`, top: `${30 + i * 11}%` }}
              >
                <span className="block truncate text-sm font-semibold">{t.name}</span>
                <span className="block truncate text-xs text-white/80">
                  {formatDistance(t.distance)}
                  {t.titles ? ` · ${t.titles}` : ""}
                </span>
              </ListLink>
            ))}
            {(calibrate || noCompass) && (
              <p role="status" className="absolute inset-x-3 bottom-16 rounded-xl bg-black/75 p-3 text-sm text-white">
                {noCompass ? text.noCompass : text.calibrate}
              </p>
            )}
            {targets && targets.length === 0 && (
              <p role="status" className="absolute inset-x-3 bottom-16 rounded-xl bg-black/75 p-3 text-sm text-white">
                {text.none}
              </p>
            )}
            <button
              type="button"
              onClick={stop}
              className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full bg-white px-5 py-2 text-sm font-semibold text-black"
            >
              {text.stop}
            </button>
          </>
        )}
      </div>

      {!running && (
        <div className="flex flex-col gap-3 rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6">
          <p>{text.intro}</p>
          <button
            type="button"
            onClick={() => void start()}
            disabled={phase === "starting"}
            className="self-start rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong disabled:opacity-60"
          >
            📷 {phase === "starting" ? text.starting : text.start}
          </button>
          {typeof phase === "object" && (
            <p role="alert" className="text-sm text-muted">
              {phase.error}{" "}
              <ListLink href={`/${lang}/near`} className="font-medium text-accent hover:text-accent-strong">
                {text.nearMe} →
              </ListLink>
            </p>
          )}
          <p className="text-xs text-muted">{text.privacy}</p>
        </div>
      )}
    </div>
  );
}
