"use client";

import { useEffect, useRef } from "react";
import "maplibre-gl/dist/maplibre-gl.css";
import { PIN, type Coverage } from "@/lib/explore";

const STYLE = "https://tiles.openfreemap.org/styles/liberty";
const WORKER_URL = "/vendor/maplibre-gl-worker.mjs";

export interface MapPoint {
  id: number;
  name: string;
  lat: number;
  lon: number;
  href?: string;
  label?: string; // e.g. "3 scenes"
  /** How well photo search knows it; changes the pin. Missing: the plain pin. */
  tone?: Coverage;
}

// Known spots are drawn last, so they sit on top where pins overlap.
const DRAW_ORDER: Record<Coverage, number> = { few: 0, some: 1, known: 2 };

/**
 * A map with many pins (a city, a film's trail, a star's trail), zoomed to fit
 * them all. Tapping a pin shows its name and a link to its page.
 */
export function TrailMap({ points, label }: { points: MapPoint[]; label: string }) {
  const el = useRef<HTMLDivElement>(null);
  const key = points.map((p) => `${p.id}:${p.lat},${p.lon}`).join("|");

  useEffect(() => {
    let map: import("maplibre-gl").Map | undefined;
    let cancelled = false;
    (async () => {
      const maplibregl = await import("maplibre-gl");
      if (cancelled || !el.current || points.length === 0) return;
      maplibregl.setWorkerUrl(WORKER_URL);
      const m = new maplibregl.Map({
        container: el.current,
        style: STYLE,
        center: [points[0].lon, points[0].lat],
        zoom: 12,
        attributionControl: { compact: true },
        cooperativeGestures: true,
      });
      map = m;
      m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

      const bounds = new maplibregl.LngLatBounds();
      const ordered = [...points].sort((a, b) => DRAW_ORDER[a.tone ?? "known"] - DRAW_ORDER[b.tone ?? "known"]);
      for (const p of ordered) {
        bounds.extend([p.lon, p.lat]);
        const pin = document.createElement("button");
        pin.type = "button";
        pin.setAttribute("aria-label", p.name);
        // 24 px to tap (accessibility guideline), with the usual 16 px dot inside.
        pin.className = "flex h-6 w-6 items-center justify-center rounded-full";
        const dot = document.createElement("span");
        dot.className = `h-4 w-4 rounded-full shadow-md ${PIN[p.tone ?? "known"]}`;
        pin.append(dot);
        // Built from text nodes, never HTML strings, so a name can't inject markup.
        const box = document.createElement("div");
        box.className = "text-sm text-black";
        const title = document.createElement(p.href ? "a" : "strong");
        title.textContent = p.name;
        if (p.href && title instanceof HTMLAnchorElement) {
          title.href = p.href;
          title.className = "font-semibold underline";
        }
        box.append(title);
        if (p.label) {
          const sub = document.createElement("div");
          sub.textContent = p.label;
          box.append(sub);
        }
        new maplibregl.Marker({ element: pin })
          .setLngLat([p.lon, p.lat])
          .setPopup(new maplibregl.Popup({ offset: 12, closeButton: false }).setDOMContent(box))
          .addTo(m);
      }
      if (points.length > 1) m.fitBounds(bounds, { padding: 48, maxZoom: 15, duration: 0 });
      else m.setZoom(14);
    })();
    return () => {
      cancelled = true;
      map?.remove();
    };
    // `key` captures every point; the array itself changes identity each render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return (
    <div
      ref={el}
      role="img"
      aria-label={label}
      className="h-72 overflow-hidden rounded-3xl border border-line bg-surface-2 shadow-card sm:h-96"
    />
  );
}
