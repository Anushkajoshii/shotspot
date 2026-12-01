"use client";

import { useState } from "react";
import { ListLink } from "./ListLink";
import { TrailMapLazy } from "./TrailMapLazy";
import { formatDistance, placePath, type NearbyPlace } from "@/lib/explore";
import type { Locale } from "@/i18n/config";

export interface NearText {
  useLocation: string;
  locating: string;
  searching: string;
  radius: string;
  orPick: string;
  spots: string;
  aroundCity: string;
  aroundCityNote: string;
  none: string;
  denied: string;
  noGps: string;
  unavailable: string;
  privacy: string;
  mapLabel: string;
  you: string;
  scenes: string;
}

/** City centres for people who'd rather not share their location. */
export const CITY_CENTRES = [
  { name: "Mumbai", lat: 19.076, lon: 72.878, r: 25_000 },
  { name: "Delhi", lat: 28.614, lon: 77.209, r: 25_000 },
  { name: "Hyderabad", lat: 17.385, lon: 78.487, r: 50_000 },
  { name: "Jaipur", lat: 26.912, lon: 75.787, r: 25_000 },
  { name: "Agra", lat: 27.177, lon: 78.008, r: 15_000 },
  { name: "Udaipur", lat: 24.585, lon: 73.713, r: 15_000 },
  { name: "Jodhpur", lat: 26.239, lon: 73.024, r: 15_000 },
  { name: "Goa", lat: 15.491, lon: 73.828, r: 50_000 },
  { name: "Los Angeles", lat: 34.052, lon: -118.244, r: 50_000 },
];
const RADII = [1000, 5000, 25_000];

type State =
  | { kind: "idle" }
  | { kind: "busy"; label: string }
  | { kind: "done"; places: NearbyPlace[]; at: { lat: number; lon: number; mine: boolean } }
  | { kind: "error"; message: string };

export function NearMe({ text, lang }: { text: NearText; lang: Locale }) {
  const [state, setState] = useState<State>({ kind: "idle" });
  const [radius, setRadius] = useState(5000);
  const [last, setLast] = useState<{ lat: number; lon: number; mine: boolean } | null>(null);

  async function search(at: { lat: number; lon: number; mine: boolean }, r: number) {
    setLast(at);
    setState({ kind: "busy", label: text.searching });
    try {
      const q = new URLSearchParams({ lat: at.lat.toFixed(5), lon: at.lon.toFixed(5), r: String(r) });
      const res = await fetch(`/api/nearby?${q}`, { signal: AbortSignal.timeout(15_000) });
      if (!res.ok) throw new Error(String(res.status));
      const body = (await res.json()) as { places?: NearbyPlace[] };
      setState({ kind: "done", places: Array.isArray(body.places) ? body.places : [], at });
    } catch {
      setState({ kind: "error", message: text.unavailable });
    }
  }

  function locate() {
    if (!("geolocation" in navigator)) return setState({ kind: "error", message: text.noGps });
    setState({ kind: "busy", label: text.locating });
    navigator.geolocation.getCurrentPosition(
      (pos) => void search({ lat: pos.coords.latitude, lon: pos.coords.longitude, mine: true }, radius),
      (err) => setState({ kind: "error", message: err.code === err.PERMISSION_DENIED ? text.denied : text.noGps }),
      { enableHighAccuracy: false, timeout: 10_000, maximumAge: 60_000 },
    );
  }

  const places = state.kind === "done" ? state.places : [];
  const spots = places.filter((p) => p.precision !== "city");
  const cityLevel = places.filter((p) => p.precision === "city");

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={locate}
            disabled={state.kind === "busy"}
            className="rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong disabled:opacity-60"
          >
            📍 {state.kind === "busy" ? state.label : text.useLocation}
          </button>
          <div role="group" aria-label={text.radius} className="flex gap-1.5">
            {RADII.map((r) => (
              <button
                key={r}
                type="button"
                aria-pressed={radius === r}
                onClick={() => {
                  setRadius(r);
                  if (last?.mine) void search(last, r);
                }}
                className={`rounded-full border px-3 py-1.5 text-sm ${radius === r ? "border-accent bg-accent-soft text-text" : "border-line text-muted hover:border-accent"}`}
              >
                {formatDistance(r)}
              </button>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">{text.orPick}</span>
          {CITY_CENTRES.map((c) => (
            <button
              key={c.name}
              type="button"
              onClick={() => void search({ lat: c.lat, lon: c.lon, mine: false }, c.r)}
              className="rounded-full border border-line px-3 py-1 hover:border-accent"
            >
              {c.name}
            </button>
          ))}
        </div>
        <p className="text-xs text-muted">{text.privacy}</p>
      </div>

      <div aria-live="polite">
        {state.kind === "error" && <p className="rounded-xl border border-line p-4 text-sm text-muted">{state.message}</p>}
        {state.kind === "done" && places.length === 0 && (
          <p className="rounded-xl border border-line p-4 text-sm text-muted">{text.none}</p>
        )}
      </div>

      {state.kind === "done" && places.length > 0 && (
        <>
          <TrailMapLazy
            label={text.mapLabel}
            points={[
              ...(state.at.mine ? [{ id: 0, name: text.you, lat: state.at.lat, lon: state.at.lon }] : []),
              ...spots.map((p) => ({
                id: p.place_id,
                name: p.name,
                lat: p.lat,
                lon: p.lon,
                href: placePath(lang, p.place_id, p.name),
                label: `${formatDistance(p.distance_m)} · ${text.scenes.replace("{n}", String(p.productions.length))}`,
              })),
            ]}
          />
          {spots.length > 0 && (
            <section aria-labelledby="near-spots">
              <h2 id="near-spots" className="font-semibold">{text.spots}</h2>
              <ul className="mt-3 grid gap-3 sm:grid-cols-2">
                {spots.map((p) => (
                  <PlaceCard key={p.place_id} place={p} lang={lang} distance={state.at.mine ? formatDistance(p.distance_m) : null} />
                ))}
              </ul>
            </section>
          )}
          {cityLevel.length > 0 && (
            <section aria-labelledby="near-city">
              <h2 id="near-city" className="font-semibold">{text.aroundCity}</h2>
              <p className="mt-1 text-xs text-muted">{text.aroundCityNote}</p>
              <ul className="mt-3 grid gap-3 sm:grid-cols-2">
                {cityLevel.map((p) => (
                  <PlaceCard key={p.place_id} place={p} lang={lang} distance={null} />
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}

function PlaceCard({ place, lang, distance }: { place: NearbyPlace; lang: Locale; distance: string | null }) {
  return (
    <li className="rounded-2xl border border-line bg-surface p-4 shadow-card">
      <div className="flex items-baseline justify-between gap-3">
        <ListLink href={placePath(lang, place.place_id, place.name)} className="truncate font-semibold hover:text-accent">
          {place.name}
        </ListLink>
        {distance && <span className="shrink-0 text-xs tabular-nums text-muted">{distance}</span>}
      </div>
      <p className="mt-1 line-clamp-2 text-sm text-muted">
        {place.productions.slice(0, 4).map((x) => x.title).join(" · ")}
      </p>
    </li>
  );
}
