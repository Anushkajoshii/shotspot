"use client";

import { useEffect, useRef } from "react";
import "maplibre-gl/dist/maplibre-gl.css";

const STYLE = "https://tiles.openfreemap.org/styles/liberty";
const WORKER_URL = "/vendor/maplibre-gl-worker.mjs";
const MUMBAI: [number, number] = [72.87, 19.07];

type LatLon = { lat: number; lon: number };

/** The ShotGuessr map: tap to guess; after the guess, the answer and a line. */
export function GuessMap({ guess, truth, onPick, label }: {
  guess: LatLon | null;
  truth: LatLon | null;
  onPick: (p: LatLon) => void;
  label: string;
}) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<import("maplibre-gl").Map | null>(null);
  const lib = useRef<typeof import("maplibre-gl") | null>(null);
  const marks = useRef<import("maplibre-gl").Marker[]>([]);
  const pick = useRef(onPick);
  const locked = useRef(false);
  useEffect(() => {
    pick.current = onPick;
    locked.current = truth !== null;
  }, [onPick, truth]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const maplibregl = await import("maplibre-gl");
      if (cancelled || !el.current) return;
      maplibregl.setWorkerUrl(WORKER_URL);
      lib.current = maplibregl;
      const m = new maplibregl.Map({
        container: el.current,
        style: STYLE,
        center: MUMBAI,
        zoom: 10,
        attributionControl: { compact: true },
        cooperativeGestures: true,
      });
      m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      m.on("click", (e) => {
        if (!locked.current) pick.current({ lat: e.lngLat.lat, lon: e.lngLat.lng });
      });
      map.current = m;
    })();
    return () => {
      cancelled = true;
      map.current?.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const m = map.current;
    const maplibregl = lib.current;
    if (!m || !maplibregl) return;
    for (const mk of marks.current) mk.remove();
    marks.current = [];
    const dot = (cls: string) => {
      const d = document.createElement("span");
      d.className = `block h-4 w-4 rounded-full border-2 border-white shadow-md ${cls}`;
      return d;
    };
    if (guess) marks.current.push(new maplibregl.Marker({ element: dot("bg-neutral-900") }).setLngLat([guess.lon, guess.lat]).addTo(m));
    if (truth) marks.current.push(new maplibregl.Marker({ element: dot("bg-[var(--accent)]") }).setLngLat([truth.lon, truth.lat]).addTo(m));

    const line = guess && truth
      ? { type: "Feature" as const, properties: {}, geometry: { type: "LineString" as const, coordinates: [[guess.lon, guess.lat], [truth.lon, truth.lat]] } }
      : null;
    const draw = () => {
      if (m.getLayer("guess-line")) m.removeLayer("guess-line");
      if (m.getSource("guess-line")) m.removeSource("guess-line");
      if (!line) return;
      m.addSource("guess-line", { type: "geojson", data: line });
      m.addLayer({ id: "guess-line", type: "line", source: "guess-line", paint: { "line-color": "#9b2a1c", "line-width": 2, "line-dasharray": [2, 2] } });
    };
    if (m.isStyleLoaded()) draw();
    else m.once("load", draw);

    if (guess && truth) {
      const b = new maplibregl.LngLatBounds([guess.lon, guess.lat], [guess.lon, guess.lat]).extend([truth.lon, truth.lat]);
      m.fitBounds(b, { padding: 64, maxZoom: 15, duration: 600 });
    } else if (!guess) {
      m.jumpTo({ center: MUMBAI, zoom: 10 });
    }
  }, [guess, truth]);

  return <div ref={el} role="application" aria-label={label} className="h-80 overflow-hidden rounded-lg border border-line bg-surface-2 sm:h-[28rem]" />;
}
