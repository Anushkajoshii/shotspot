"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "maplibre-gl/dist/maplibre-gl.css";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import { cityPath, HOME_CITY, placePath, titlePath } from "@/lib/explore";
import { flight, searchMap, surprise, type FilmMapData, type Hit, type MapFilm, type MapPlace } from "@/lib/filmMap";
import { fill } from "@/lib/fill";
import { ListLink } from "./ListLink";
import { MUMBAI, nightStyle, WORKER_URL } from "@/lib/nightMap";

interface CardPhoto { url: string; author: string; licence: string; source: string | null }

const chip = "min-h-10 border border-line bg-surface px-2 text-center text-[12px] font-semibold uppercase tracking-[0.08em] hover:border-text";

/** Keeps the spot clear of the card: a side card from `lg:` up, a bottom sheet below. */
function room(m: import("maplibre-gl").Map): { offset: [number, number] } {
  const { clientWidth, clientHeight } = m.getContainer();
  return { offset: clientWidth >= 1024 ? [-40, 0] : [0, -clientHeight * 0.12] };
}

/** Every Mumbai spot on one full-screen map: search it, tap it, or be surprised. */
export function FilmMap({ data, lang, dict }: { data: FilmMapData; lang: Locale; dict: Dictionary }) {
  const t = dict.map;
  const el = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<import("maplibre-gl").Map | null>(null);
  const [open, setOpen] = useState<MapPlace | null>(null);
  const [film, setFilm] = useState<MapFilm | null>(null); // the movie this card is about, if it's about one
  const [flying, setFlying] = useState<number | null>(null); // the place a surprise is on its way to
  const [photos, setPhotos] = useState<Record<number, CardPhoto | null>>({});
  const [typed, setTyped] = useState("");
  const [onlyFilms, setOnlyFilms] = useState(false);
  const [lit, setLit] = useState<number[]>([]);
  const byId = useMemo(() => new Map(data.places.map((p) => [p.id, p])), [data]);
  const films = useMemo(() => new Map(data.films.map((f) => [f.id, f])), [data]);
  const hits = useMemo(() => searchMap(data, typed), [data, typed]);
  const filmed = useMemo(() => data.places.filter((p) => p.films.length > 0).length, [data]);

  const trip = useRef(0); // goes up whenever the visitor does something new, so an older flight stops there
  const landed = useRef<MapPlace | null>(null); // a surprise has already flown here
  const seen = useRef<number[]>([]);

  const show = useCallback((p: MapPlace | null, f: MapFilm | null = null) => {
    trip.current++;
    landed.current = null;
    setFlying(null);
    setOpen(p);
    setFilm(f);
    setLit(p ? [p.id] : []);
    // The address keeps the open spot, so it can be shared and survives a reload.
    history.replaceState(history.state, "", p ? `#${p.id}${f ? `-${f.id}` : ""}` : location.pathname);
  }, []);
  const tap = useRef(show);

  /** Pull out over the city, dive to a random spot, and only then say what it is. */
  const lucky = useCallback((m: import("maplibre-gl").Map | null) => {
    const found = surprise(data.places, seen.current);
    if (!m || !found) return;
    const { place, film: id } = found;
    seen.current.push(place.id);
    setTyped("");
    setOnlyFilms(false);
    show(null);
    setFlying(place.id);
    const mine = trip.current;
    const { out, drift, close } = flight();
    const at = m.getCenter();
    const { offset } = room(m);
    m.stop(); // ends an older flight before this one listens for its own end
    m.once("moveend", () => {
      if (trip.current !== mine) return;
      setLit([place.id]);
      m.once("moveend", () => {
        if (trip.current !== mine) return;
        show(place, id === null ? null : (films.get(id) ?? null));
        landed.current = place;
      });
      m.flyTo({ center: [place.lon, place.lat], zoom: close, duration: 2600, offset });
    });
    m.easeTo({ center: [(at.lng + MUMBAI[0]) / 2 + drift[0], (at.lat + MUMBAI[1]) / 2 + drift[1]], zoom: Math.min(out, m.getZoom() - 0.5), duration: 1300 });
  }, [data, films, show]);
  const surpriseMe = useRef(lucky);

  useEffect(() => {
    let cancelled = false;
    let made: import("maplibre-gl").Map | undefined;
    (async () => {
      const [lib, style] = await Promise.all([import("maplibre-gl"), nightStyle()]);
      if (cancelled || !el.current) return;
      lib.setWorkerUrl(WORKER_URL);
      const m = new lib.Map({
        container: el.current, style, center: MUMBAI, zoom: 10, minZoom: 8, maxZoom: 18,
        attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false,
      });
      made = m;
      m.touchZoomRotate.disableRotation();
      m.addControl(new lib.NavigationControl({ showCompass: false }), "bottom-right");
      // Not "load": that waits for every tile, and the dots need only the style.
      m.once("style.load", () => {
        if (cancelled) return;
        m.addSource("places", {
          type: "geojson",
          data: {
            type: "FeatureCollection",
            features: data.places.map((p) => ({
              type: "Feature", id: p.id, properties: { id: p.id, name: p.name, films: p.films.length },
              geometry: { type: "Point", coordinates: [p.lon, p.lat] },
            })),
          },
        });
        const has: import("maplibre-gl").ExpressionSpecification = [">", ["get", "films"], 0];
        m.addLayer({
          id: "dots", type: "circle", source: "places",
          layout: { "circle-sort-key": ["get", "films"] },
          paint: {
            "circle-radius": ["interpolate", ["linear"], ["zoom"],
              9, ["case", has, ["min", ["+", 5, ["sqrt", ["get", "films"]]], 11], 2.5],
              14, ["case", has, ["min", ["+", 9, ["*", 1.6, ["sqrt", ["get", "films"]]]], 20], 6]],
            "circle-color": ["case", has, "#f08a6c", "#a9c3cf"],
            "circle-opacity": ["case", has, 0.95, 0.8],
            "circle-stroke-width": 1.5,
            "circle-stroke-color": "#17130e",
          },
        });
        m.addLayer({
          id: "lit", type: "circle", source: "places", filter: ["in", ["get", "id"], ["literal", []]],
          paint: { "circle-radius": 17, "circle-color": "rgba(0,0,0,0)", "circle-stroke-width": 3, "circle-stroke-color": "#f2ece1" },
        });
        m.addLayer({
          id: "names", type: "symbol", source: "places", minzoom: 11,
          filter: ["any", has, [">=", ["zoom"], 13]],
          layout: { "text-field": ["get", "name"], "text-font": ["Noto Sans Regular"], "text-size": 12, "text-offset": [0, 1.4], "text-anchor": "top", "text-optional": true, "symbol-sort-key": ["-", 0, ["get", "films"]] },
          paint: { "text-color": "#f2ece1", "text-halo-color": "#17130e", "text-halo-width": 1.6 },
        });
        m.on("click", (e) => {
          // A finger is wider than a dot: take the nearest one within 14 px.
          const { x, y } = e.point;
          const near = m.queryRenderedFeatures([[x - 14, y - 14], [x + 14, y + 14]], { layers: ["dots"] })
            .map((f) => ({ id: f.properties.id as number, at: m.project((f.geometry as GeoJSON.Point).coordinates as [number, number]) }))
            .sort((a, b) => Math.hypot(a.at.x - x, a.at.y - y) - Math.hypot(b.at.x - x, b.at.y - y))[0];
          tap.current(near ? (byId.get(near.id) ?? null) : null);
        });
        m.on("mousemove", (e) => {
          m.getCanvas().style.cursor = m.queryRenderedFeatures(e.point, { layers: ["dots"] }).length ? "pointer" : "";
        });
        setMap(m);
        if (location.hash === "#surprise") return surpriseMe.current(m);
        const [placeId, filmId] = location.hash.slice(1).split("-").map(Number);
        const first = byId.get(placeId);
        if (first) tap.current(first, first.films.includes(filmId) ? (films.get(filmId) ?? null) : null);
      });
    })();
    return () => {
      cancelled = true;
      made?.remove();
    };
  }, [data, byId, films]);

  useEffect(() => {
    if (!map) return;
    map.setFilter("dots", onlyFilms ? [">", ["get", "films"], 0] : null);
    map.setFilter("lit", ["in", ["get", "id"], ["literal", lit]]);
  }, [map, onlyFilms, lit]);

  // Fly to the open spot, leaving room for the panel and the card.
  useEffect(() => {
    if (!map || !open || landed.current === open) return;
    map.flyTo({
      center: [open.lon, open.lat], zoom: Math.max(map.getZoom(), 13.5), duration: 1600, ...room(map),
    });
  }, [map, open]);

  // A surprise's photo is fetched during the flight, so it's there on landing.
  const wanted = open?.id ?? flying;
  useEffect(() => {
    if (wanted === null || wanted in photos) return;
    let stale = false;
    fetch(`/api/place?id=${wanted}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { photo: CardPhoto | null } | null) => d?.photo ?? null)
      .catch(() => null)
      .then((photo) => {
        if (stale) return;
        if (photo) {
          const img = new Image();
          img.referrerPolicy = "no-referrer";
          img.src = photo.url;
        }
        setPhotos((old) => ({ ...old, [wanted]: photo }));
      });
    return () => {
      stale = true;
    };
  }, [wanted, photos]);

  function choose(h: Hit) {
    setTyped("");
    setOnlyFilms(false);
    const spots = (h.kind === "place" ? [h.id] : h.places).flatMap((id) => byId.get(id) ?? []);
    if (spots.length === 1) return show(spots[0]);
    // A film with several spots: ring them all and fit them on screen.
    show(null);
    setLit(spots.map((s) => s.id));
    const lons = spots.map((s) => s.lon);
    const lats = spots.map((s) => s.lat);
    map?.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]], { padding: 120, maxZoom: 14, duration: 1200 });
  }

  const photo = open ? photos[open.id] : undefined;
  const here = open ? open.films.flatMap((id) => films.get(id) ?? []).filter((f) => f.id !== film?.id) : [];
  const elsewhere = film ? data.places.filter((p) => p.id !== open?.id && p.films.includes(film.id)) : [];

  return (
    <>
      {/* The map library sets position: relative on its own box, so the box around it fills the page. */}
      <div className="absolute inset-0">
        <div ref={el} role="application" aria-label={t.mapLabel} className="h-full w-full bg-surface-2" />
      </div>

      <section className="absolute inset-x-3 top-3 z-10 border border-line bg-bg/95 p-3 shadow-2xl sm:right-auto sm:w-[25rem] sm:p-4">
        <h1 className="font-display text-xl font-semibold sm:text-2xl">{t.title}</h1>
        <p className="mt-0.5 text-xs text-muted">{fill(t.counts, { places: data.places.length, spots: filmed, films: data.films.length })}</p>
        <form role="search" className="relative mt-3" onSubmit={(e) => { e.preventDefault(); const h = hits.find((x) => x.kind === "place" || x.places.length > 0); if (h) choose(h); }}>
          <input type="search" value={typed} onChange={(e) => setTyped(e.target.value)} maxLength={80} aria-label={t.search} placeholder={t.search}
            className="w-full border border-line bg-surface px-3 py-2.5 text-base outline-none placeholder:text-muted focus:border-accent" />
          {typed.trim() && (
            <ul className="absolute inset-x-0 top-full z-20 max-h-[45dvh] overflow-y-auto border border-line bg-surface shadow-2xl">
              {hits.length === 0 && <li className="px-3 py-3 text-sm text-muted">{t.noResults}</li>}
              {hits.map((h) => {
                const inner = (
                  <>
                    <span className="block truncate font-semibold">{h.name}{h.kind === "film" && h.year ? <span className="font-normal text-muted"> · {h.year}</span> : null}</span>
                    <span className="block truncate text-xs text-muted">
                      {h.kind === "place" ? t.place : h.places.length ? h.places.map((id) => byId.get(id)?.name).join(", ") : t.citywide}
                    </span>
                  </>
                );
                const row = "block w-full px-3 py-2.5 text-left text-sm hover:bg-surface-2";
                return (
                  <li key={`${h.kind}${h.id}`} className="border-b border-line last:border-0">
                    {h.kind === "film" && h.places.length === 0
                      ? <ListLink href={titlePath(lang, h.id, h.name)} className={row}>{inner}</ListLink>
                      : <button type="button" onClick={() => choose(h)} className={row}>{inner}</button>}
                  </li>
                );
              })}
            </ul>
          )}
        </form>
        <div className="mt-2 grid grid-cols-4 gap-2">
          <button type="button" onClick={() => lucky(map)} disabled={!map} aria-live="polite" className="col-span-2 min-h-10 bg-accent px-2 text-[12px] font-semibold uppercase tracking-[0.08em] text-accent-ink hover:bg-accent-strong disabled:opacity-60">{flying !== null ? t.flying : t.surprise}</button>
          <ListLink href={`/${lang}/guess`} className={`${chip} flex items-center justify-center`}>{t.play}</ListLink>
          <ListLink href={cityPath(lang, HOME_CITY)} className={`${chip} flex items-center justify-center leading-tight`}>{t.browse}</ListLink>
        </div>
        <div className="mt-2 hidden items-center gap-4 text-xs text-muted sm:flex">
          <button type="button" aria-pressed={onlyFilms} onClick={() => setOnlyFilms((x) => !x)} className="py-1 underline underline-offset-4 hover:text-text">
            {onlyFilms ? t.all : t.filming}
          </button>
          <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-full bg-accent" />{t.legendFilms}</span>
          <span className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-[#a9c3cf]" />{t.legendOther}</span>
        </div>
      </section>

      {open && (
        <article key={`${open.id}-${film?.id}`} aria-labelledby="spot-name" className="clue-in absolute inset-x-0 bottom-0 z-20 max-h-[52%] overflow-y-auto border-t border-line bg-bg shadow-2xl lg:inset-x-auto lg:bottom-10 lg:right-16 lg:max-h-[calc(100%-3.5rem)] lg:w-[22rem] lg:border">
          <button type="button" onClick={() => show(null)} aria-label={t.close} className="absolute right-2 top-2 z-10 h-10 w-10 bg-bg/90 text-lg hover:bg-surface-2">✕</button>
          {photo !== null && (
            <figure>
              {photo ? (
                // eslint-disable-next-line @next/next/no-img-element -- credited Wikimedia Commons photo
                <img src={photo.url} alt={open.name} width={960} height={640} referrerPolicy="no-referrer" className="h-36 w-full bg-surface-2 object-cover lg:h-52" />
              ) : (
                <div className="h-36 animate-pulse bg-surface-2 lg:h-52" />
              )}
              <figcaption className="h-6 truncate px-4 pt-1.5 text-[11px] text-muted">
                {photo && (photo.source
                  ? <a href={photo.source} rel="noopener noreferrer" className="hover:text-text">{photo.author}, {photo.licence}</a>
                  : `${photo.author}, ${photo.licence}`)}
              </figcaption>
            </figure>
          )}
          <div className="p-4 pt-2">
            {film ? (
              <>
                <div className="flex gap-4">
                  {film.poster && (
                    // eslint-disable-next-line @next/next/no-img-element -- TMDB poster, credited in the footer
                    <img src={film.poster} alt="" width={154} height={231} referrerPolicy="no-referrer" className="h-36 w-24 shrink-0 object-cover" />
                  )}
                  <div className="min-w-0">
                    <p className="kicker">{film.type === "film" ? t.aFilm : film.type === "series" ? t.aSeries : t.aVideo}{film.year ? ` · ${film.year}` : ""}</p>
                    <h2 id="spot-name" className="mt-1 font-display text-2xl font-semibold leading-tight">{film.title}</h2>
                    <button type="button" onClick={() => show(open)} className="mt-2 text-left font-semibold text-accent underline-offset-4 hover:underline">{fill(t.shotAt, { place: open.name })}</button>
                  </div>
                </div>
                {elsewhere.length > 0 && (
                  <>
                    <p className="kicker mt-4">{t.alsoAt}</p>
                    <ul className="mt-2 flex flex-wrap gap-2">
                      {elsewhere.map((p) => (
                        <li key={p.id}><button type="button" onClick={() => show(p, film)} className="min-h-9 border border-line bg-surface px-3 text-left text-sm hover:border-text">{p.name}</button></li>
                      ))}
                    </ul>
                  </>
                )}
              </>
            ) : (
              <>
                <p className="kicker">{t.aPlace}</p>
                <h2 id="spot-name" className="mt-1 pr-10 font-display text-2xl font-semibold leading-tight">{open.name}</h2>
              </>
            )}
            {here.length > 0 ? (
              <>
                <p className="kicker mt-4">{film ? t.alsoHere : t.filmedHere} · {here.length}</p>
                <ul className="mt-2 flex gap-3 overflow-x-auto pb-2">
                  {here.slice(0, 12).map((f) => (
                    <li key={f.id} className="w-24 shrink-0">
                      <ListLink href={titlePath(lang, f.id, f.title)} className="group block">
                        {f.poster ? (
                          // eslint-disable-next-line @next/next/no-img-element -- TMDB poster, credited in the footer
                          <img src={f.poster} alt="" width={154} height={231} loading="lazy" referrerPolicy="no-referrer" className="h-36 w-24 object-cover" />
                        ) : (
                          <span aria-hidden className="flex h-36 w-24 items-center justify-center bg-surface-2 font-display text-4xl italic text-muted">{f.title.charAt(0)}</span>
                        )}
                        <span className="mt-1 line-clamp-2 text-xs font-semibold group-hover:text-accent">{f.title}</span>
                        {f.year && <span className="text-xs text-muted">{f.year}</span>}
                      </ListLink>
                    </li>
                  ))}
                  {here.length > 12 && <li className="flex w-20 shrink-0 items-center text-sm text-muted">{fill(t.more, { n: here.length - 12 })}</li>}
                </ul>
              </>
            ) : !film && (
              <p className="mt-2 text-sm text-muted">{t.nothing}</p>
            )}
            <div className="mt-3 flex gap-2">
              <ListLink href={film ? titlePath(lang, film.id, film.title) : placePath(lang, open.id, open.name)} className={`${chip} flex flex-1 items-center justify-center`}>{film ? t.aboutFilm : t.fullPage}</ListLink>
              <button type="button" onClick={() => lucky(map)} className={`${chip} flex-1`}>{t.again}</button>
            </div>
          </div>
        </article>
      )}
    </>
  );
}
