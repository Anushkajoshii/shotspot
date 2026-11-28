"use client";

import { useEffect, useRef } from "react";
import "maplibre-gl/dist/maplibre-gl.css";

// Free OpenStreetMap vector tiles, no key needed.
const STYLE = "https://tiles.openfreemap.org/styles/liberty";
// Served by us; see scripts/copy-maplibre-worker.mjs.
const WORKER_URL = "/vendor/maplibre-gl-worker.mjs";

export function SpotMap({ lat, lon, name }: { lat: number; lon: number; name: string }) {
  const el = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let map: import("maplibre-gl").Map | undefined;
    let cancelled = false;
    (async () => {
      const maplibregl = await import("maplibre-gl");
      if (cancelled || !el.current) return;
      maplibregl.setWorkerUrl(WORKER_URL);
      const m = new maplibregl.Map({
        container: el.current,
        style: STYLE,
        center: [lon, lat],
        zoom: 15.5,
        attributionControl: { compact: true },
        cooperativeGestures: true, // one-finger scroll moves the page, not the map
      });
      map = m;
      m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      const pin = document.createElement("div");
      pin.className = "h-5 w-5 rounded-full border-[3px] border-white bg-[var(--accent)] shadow-lg";
      new maplibregl.Marker({ element: pin }).setLngLat([lon, lat]).addTo(m);
    })();
    return () => {
      cancelled = true;
      map?.remove();
    };
  }, [lat, lon]);

  return (
    <div
      ref={el}
      role="img"
      aria-label={`Map showing ${name}`}
      className="h-72 overflow-hidden rounded-3xl border border-line bg-surface-2 shadow-card sm:h-96"
    />
  );
}
