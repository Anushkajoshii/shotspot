"use client";

import { useMemo, useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import { placePath, type CityPlace, type Coverage } from "@/lib/explore";
import { NO_FILTER, passes, usable, type PlaceFilter } from "@/lib/placeFilters";
import { CoverageKey } from "./CoverageKey";
import { fill } from "@/lib/fill";
import { ListLink } from "./ListLink";
import { TrailMapLazy } from "./TrailMapLazy";

type Spot = CityPlace & { tone: Coverage | null };

function Chips<T extends string>({ label, options, value, name, onChange }: {
  label: string;
  options: readonly T[];
  value: T;
  name: (v: T) => string;
  onChange: (v: T) => void;
}) {
  if (options.length <= 2) return null; // "All" plus one choice filters nothing
  return (
    <div role="group" aria-label={label} className="flex flex-wrap items-center gap-1.5">
      <span className="mr-1 text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">{label}</span>
      {options.map((o) => (
        <button
          key={o}
          type="button"
          aria-pressed={value === o}
          onClick={() => onChange(o)}
          className={`border px-2.5 py-1 text-xs ${value === o ? "border-accent bg-accent text-white" : "border-line hover:border-text"}`}
        >
          {name(o)}
        </button>
      ))}
    </div>
  );
}

/** A city's map and spot list, with filters by kind, decade and coverage. */
export function CityExplorer({ places, city, lang, dict }: { places: Spot[]; city: string; lang: Locale; dict: Dictionary }) {
  const e = dict.explore;
  const f = dict.filters;
  const [filter, setFilter] = useState<PlaceFilter>(NO_FILTER);
  const choices = useMemo(() => usable(places), [places]);
  const shown = useMemo(() => places.filter((p) => passes(p, filter)), [places, filter]);
  const counts = useMemo(() => {
    const c: Record<Coverage, number> = { known: 0, some: 0, few: 0 };
    for (const p of places) if (p.tone) c[p.tone] += 1;
    return c;
  }, [places]);
  const counted = counts.known + counts.some + counts.few > 0;
  const filtered = filter.kind !== "all" || filter.decade !== "all" || filter.tone !== "all";
  const set = (k: keyof PlaceFilter) => (v: string) => setFilter((old) => ({ ...old, [k]: v }));

  return (
    <>
      <section aria-label={f.label} className="mb-4 flex flex-col gap-2">
        <Chips label={f.kind} options={choices.kinds} value={filter.kind} onChange={set("kind")}
          name={(k) => (k === "all" ? f.all : dict.types[k])} />
        <Chips label={f.decadeLabel} options={choices.decades} value={filter.decade} onChange={set("decade")}
          name={(d) => (d === "all" ? f.all : d === "older" ? f.older : fill(f.decade, { d }))} />
        {counted && (
          <Chips label={f.tone} options={choices.tones} value={filter.tone} onChange={set("tone")}
            name={(t) => (t === "all" ? f.all : e.coverage[t])} />
        )}
        {filtered && (
          <p className="text-xs text-muted" aria-live="polite">
            {fill(f.showing, { n: shown.length, total: places.length })} ·{" "}
            <button type="button" onClick={() => setFilter(NO_FILTER)} className="underline hover:text-text">{f.clear}</button>
          </p>
        )}
      </section>
      {shown.length === 0 ? (
        <p className="border border-line p-5 text-sm text-muted">{f.none}</p>
      ) : (
        <TrailMapLazy
          label={fill(e.mapOf, { name: city })}
          points={shown.slice(0, 300).map((p) => ({
            id: p.place_id,
            name: p.name,
            lat: p.lat,
            lon: p.lon,
            href: placePath(lang, p.place_id, p.name),
            label:
              [p.productions.length ? fill(e.scenes, { n: p.productions.length }) : null, p.tone && e.coverage[p.tone]]
                .filter(Boolean)
                .join(" · ") || undefined,
            tone: p.tone ?? undefined,
          }))}
        />
      )}
      {counted && <CoverageKey counts={counts} text={e.coverage} />}
      <ul className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((p) => (
          <li key={p.place_id}>
            <ListLink
              href={placePath(lang, p.place_id, p.name)}
              className="block h-full rounded-2xl border border-line bg-surface p-4 shadow-card hover:border-accent"
            >
              <h2 className="truncate font-semibold">{p.name}</h2>
              {p.tone && <p className="mt-0.5 text-xs font-medium text-muted">{e.coverage[p.tone]}</p>}
              <p className="mt-1 line-clamp-2 text-sm text-muted">
                {p.productions.length ? p.productions.slice(0, 3).map((x) => x.title).join(" · ") : e.nothingFilmed}
              </p>
            </ListLink>
          </li>
        ))}
      </ul>
    </>
  );
}
