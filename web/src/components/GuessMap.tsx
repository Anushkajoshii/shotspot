"use client";

import { useEffect, useRef, useState } from "react";
import "maplibre-gl/dist/maplibre-gl.css";
import { MUMBAI, nightStyle, WORKER_URL } from "@/lib/nightMap";

type LatLon = { lat: number; lon: number };
type Lib = typeof import("maplibre-gl");

const EMPTY = { type: "FeatureCollection" as const, features: [] };

/** A circle on the ground as a polygon (good enough at a few km). */
function circle(c: LatLon, radiusM: number) {
  const ring = Array.from({ length: 65 }, (_, i) => {
    const a = (i / 64) * 2 * Math.PI;
    return [
      c.lon + (Math.sin(a) * radiusM) / (111_320 * Math.cos((c.lat * Math.PI) / 180)),
      c.lat + (Math.cos(a) * radiusM) / 111_320,
    ];
  });
  return { type: "Feature" as const, properties: {}, geometry: { type: "Polygon" as const, coordinates: [ring] } };
}

/** The game's map: tap to guess; after the guess, the answer and a line to it. */
export function GuessMap({ guess, truth, hint, onPick, label }: {
  guess: LatLon | null;
  truth: LatLon | null;
  hint: (LatLon & { radius: number }) | null;
  onPick: (p: LatLon) => void;
  label: string;
}) {
  const el = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState<{ m: import("maplibre-gl").Map; lib: Lib } | null>(null);
  const pick = useRef(onPick);
  const locked = useRef(false);
  useEffect(() => {
    pick.current = onPick;
    locked.current = truth !== null;
  }, [onPick, truth]);

  useEffect(() => {
    let cancelled = false;
    let map: import("maplibre-gl").Map | undefined;
    (async () => {
      const [lib, style] = await Promise.all([import("maplibre-gl"), nightStyle()]);
      if (cancelled || !el.current) return;
      lib.setWorkerUrl(WORKER_URL);
      const m = new lib.Map({
        container: el.current, style, center: MUMBAI, zoom: 9.8, minZoom: 8, maxZoom: 17,
        attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false,
      });
      map = m;
      m.touchZoomRotate.disableRotation();
      m.addControl(new lib.NavigationControl({ showCompass: false }), "top-right");
      m.getCanvas().style.cursor = "crosshair";
      m.on("click", (e) => {
        if (!locked.current) pick.current({ lat: e.lngLat.lat, lon: e.lngLat.lng });
      });
      m.on("load", () => {
        if (cancelled) return;
        m.addSource("hint", { type: "geojson", data: EMPTY });
        m.addLayer({ id: "hint", type: "fill", source: "hint", paint: { "fill-color": "#4fd1c1", "fill-opacity": 0.14 } });
        m.addLayer({ id: "hint-edge", type: "line", source: "hint", paint: { "line-color": "#4fd1c1", "line-width": 2 } });
        m.addSource("line", { type: "geojson", data: EMPTY });
        m.addLayer({ id: "line", type: "line", source: "line", paint: { "line-color": "#f2ece1", "line-width": 2.5, "line-dasharray": [1.5, 1.5] } });
        setReady({ m, lib });
      });
    })();
    return () => {
      cancelled = true;
      map?.remove();
    };
  }, []);

  useEffect(() => {
    if (!ready) return;
    const { m, lib } = ready;
    const set = (id: string, data: Parameters<import("maplibre-gl").GeoJSONSource["setData"]>[0]) =>
      (m.getSource(id) as import("maplibre-gl").GeoJSONSource | undefined)?.setData(data);
    const pin = (cls: string) => {
      // The map moves the outer element with a transform, so the look (which tilts
      // and pulses) goes on an inner one.
      const outer = document.createElement("div");
      const d = document.createElement("div");
      d.className = cls;
      outer.append(d);
      return outer;
    };
    const marks: import("maplibre-gl").Marker[] = [];
    if (guess) marks.push(new lib.Marker({ element: pin("guess-pin"), anchor: "bottom" }).setLngLat([guess.lon, guess.lat]).addTo(m));
    if (truth) marks.push(new lib.Marker({ element: pin("truth-pin") }).setLngLat([truth.lon, truth.lat]).addTo(m));
    set("hint", hint && !truth ? circle(hint, hint.radius) : EMPTY);
    set("line", guess && truth
      ? { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[guess.lon, guess.lat], [truth.lon, truth.lat]] } }
      : EMPTY);
    return () => marks.forEach((x) => x.remove());
  }, [ready, guess, truth, hint]);

  // Move the camera when the round changes state, not on every tap.
  const step = truth ? "truth" : hint ? "hint" : guess ? "guess" : "start";
  useEffect(() => {
    if (!ready) return;
    const { m, lib } = ready;
    const wide = m.getContainer().clientWidth >= 1000;
    const padding = wide ? { left: 440, right: 80, top: 80, bottom: 270 } : { left: 48, right: 48, top: 48, bottom: 48 };
    m.resize(); // on a phone the result box has just taken some of the map's height
    if (truth && guess) {
      const b = new lib.LngLatBounds([guess.lon, guess.lat], [guess.lon, guess.lat]).extend([truth.lon, truth.lat]);
      m.fitBounds(b, { padding, maxZoom: 14.5, duration: 1100 });
    } else if (step === "hint" && hint) {
      const ring = circle(hint, hint.radius).geometry.coordinates[0] as [number, number][];
      m.fitBounds(ring.reduce((b, c) => b.extend(c), new lib.LngLatBounds(ring[0], ring[0])), { padding, duration: 900 });
    } else if (step === "start") {
      m.flyTo({ center: MUMBAI, zoom: wide ? 9.8 : 9, offset: wide ? [180, 0] : [0, 0], duration: 700 });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- a tap that only moves the guess must not move the map
  }, [ready, step]);

  return <div ref={el} role="application" aria-label={label} className="h-full w-full bg-surface-2" />;
}
