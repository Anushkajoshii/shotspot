"use client";

import { useMemo, useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Locale } from "@/i18n/config";
import { formatDistance, placePath } from "@/lib/explore";
import { planTrip, tripDirections, tripMinutes, type TripPlace } from "@/lib/trips";
import { fill } from "@/lib/fill";
import { ListLink } from "./ListLink";
import { TrailMapLazy } from "./TrailMapLazy";

const HOURS = [1, 2, 3, 4] as const;

function duration(min: number): string {
  const h = Math.floor(min / 60);
  const m = min % 60;
  return h ? `${h} h${m ? ` ${m} min` : ""}` : `${m} min`;
}

export function TripPlanner({ places, defaultStart, lang, dict }: {
  places: TripPlace[];
  defaultStart: number;
  lang: Locale;
  dict: Dictionary;
}) {
  const t = dict.trips;
  const [start, setStart] = useState(defaultStart);
  const [hours, setHours] = useState(2);
  const route = useMemo(() => planTrip(places, start, hours), [places, start, hours]);
  const byName = useMemo(() => [...places].sort((a, b) => a.name.localeCompare(b.name)), [places]);
  const link = tripDirections(route);

  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-5">
      <div className="flex flex-col gap-6 lg:col-span-2">
        <label className="flex flex-col gap-2">
          <span className="kicker">{t.start}</span>
          <select
            value={start}
            onChange={(e) => setStart(Number(e.target.value))}
            className="border border-line bg-surface px-3 py-2.5 font-display text-lg"
          >
            {byName.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        </label>
        <fieldset className="flex flex-col gap-2">
          <legend className="kicker mb-2">{t.hours}</legend>
          <div className="flex gap-2">
            {HOURS.map((h) => (
              <button
                key={h}
                type="button"
                aria-pressed={hours === h}
                onClick={() => setHours(h)}
                className={`border px-4 py-2 text-sm font-semibold ${hours === h ? "border-accent bg-accent text-white" : "border-line hover:border-text"}`}
              >
                {fill(t.hour, { n: h })}
              </button>
            ))}
          </div>
        </fieldset>
        <ol className="divide-y divide-line border-t border-line">
          {route.map((s, i) => (
            <li key={s.id} className="flex gap-4 py-3">
              <span className="w-6 shrink-0 font-display text-2xl font-semibold text-accent">{i + 1}</span>
              <div className="min-w-0">
                <p className="text-xs text-muted">
                  {i === 0 ? t.start0 : fill(t.walk, { min: s.walkMin, distance: formatDistance(s.walkM) })}
                </p>
                <ListLink href={placePath(lang, s.id, s.name)} className="font-display text-lg font-semibold hover:text-accent">
                  {s.name}
                </ListLink>
                {s.films > 0 && <p className="text-sm text-muted">{fill(t.films, { n: s.films })}</p>}
              </div>
            </li>
          ))}
        </ol>
        {route.length < 3 ? (
          <p className="text-sm text-muted">{t.short}</p>
        ) : (
          <p className="text-sm text-muted">{fill(t.total, { stops: route.length, time: duration(tripMinutes(route)) })}</p>
        )}
        {link && (
          <a href={link} rel="noopener noreferrer" className="self-start bg-accent px-5 py-2.5 text-[12px] font-semibold uppercase tracking-[0.14em] text-white hover:bg-accent-strong">
            {t.open} ↗
          </a>
        )}
      </div>
      <div className="lg:col-span-3">
        <TrailMapLazy
          label={t.mapLabel}
          points={route.map((s, i) => ({ id: s.id, name: `${i + 1}. ${s.name}`, lat: s.lat, lon: s.lon, href: placePath(lang, s.id, s.name) }))}
        />
      </div>
    </div>
  );
}
