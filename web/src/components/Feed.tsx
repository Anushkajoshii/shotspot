"use client";

import { ListLink } from "@/components/ListLink";
import { useMemo, useState } from "react";
import { availableFilters, mapUrl, matches, sourceLink, type FeedItem, type Filter } from "@/lib/feed";
import { placePath, posterUrl, titlePath } from "@/lib/explore";
import type { Locale } from "@/i18n/config";

/** The words the feed needs; a slice of the page dictionary. */
export interface FeedText {
  title: string;
  subtitle: string;
  filtersLabel: string;
  filters: Record<Filter, string>;
  kinds: Record<FeedItem["item_kind"], string>;
  types: Record<string, string>;
  added: string;
  map: string;
  cityOnly: string;
  cityOnlyHelp: string;
  source: string;
  showMore: string;
  empty: string;
  unavailable: string;
  noMatches: string;
}

const PAGE = 24;

export function Feed({ items, text, lang }: { items: FeedItem[] | null; text: FeedText; lang: Locale }) {
  const [filter, setFilter] = useState<Filter>("all");
  const [shown, setShown] = useState(PAGE);
  const chips = useMemo(() => availableFilters(items ?? []), [items]);
  const visible = useMemo(() => (items ?? []).filter((i) => matches(i, filter)), [items, filter]);
  const date = useMemo(
    () =>
      new Intl.DateTimeFormat("en-IN", {
        day: "numeric",
        month: "short",
        timeZone: "Asia/Kolkata", // same answer on the server and in every browser
      }),
    [],
  );

  return (
    <section aria-labelledby="feed-title" className="rule-double mt-20">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="feed-title" className="font-display text-3xl font-semibold tracking-tight sm:text-4xl">
            {text.title}
          </h2>
          <p className="mt-1 text-sm text-muted">{text.subtitle}</p>
        </div>
      </div>

      {items === null && <p className="mt-6 rounded-xl border border-line p-5 text-sm text-muted">{text.unavailable}</p>}
      {items?.length === 0 && <p className="mt-6 rounded-xl border border-line p-5 text-sm text-muted">{text.empty}</p>}

      {items && items.length > 0 && (
        <>
          <div role="group" aria-label={text.filtersLabel} className="mt-5 flex flex-wrap gap-x-5 gap-y-2 border-b border-line">
            {chips.map((f) => (
              <button
                key={f}
                type="button"
                aria-pressed={filter === f}
                onClick={() => {
                  setFilter(f);
                  setShown(PAGE);
                }}
                className={`border-b-2 px-1 py-1 text-[12px] font-semibold uppercase tracking-[0.12em] transition-colors ${
                  filter === f
                    ? "border-accent text-accent"
                    : "border-transparent text-muted hover:text-text"
                }`}
              >
                {text.filters[f]}
              </button>
            ))}
          </div>

          {visible.length === 0 ? (
            <p className="mt-6 text-sm text-muted">{text.noMatches}</p>
          ) : (
            <ul className="mt-8 grid grid-cols-1 gap-x-8 sm:grid-cols-2 lg:grid-cols-3">
              {visible.slice(0, shown).map((item) => (
                <FeedCard key={`${item.item_kind}-${item.item_id}`} item={item} text={text} date={date} lang={lang} />
              ))}
            </ul>
          )}

          {visible.length > shown && (
            <div className="mt-6 text-center">
              <button
                type="button"
                onClick={() => setShown((n) => n + PAGE)}
                className="border border-text px-6 py-3 text-[12px] font-semibold uppercase tracking-[0.12em] hover:bg-text hover:text-bg"
              >
                {text.showMore}
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function FeedCard({ item, text, date, lang }: { item: FeedItem; text: FeedText; date: Intl.DateTimeFormat; lang: Locale }) {
  const map = mapUrl(item);
  const source = sourceLink(item);
  const poster = posterUrl(item.poster_url, "w154");
  // Where the title and the place line lead.
  const titleHref =
    item.production_id != null
      ? titlePath(lang, item.production_id, item.title)
      : item.item_kind === "place" && item.place_id != null
        ? placePath(lang, item.place_id, item.title)
        : null;
  const placeName = item.subtitle?.split(", ")[0] ?? "";
  const placeHref =
    item.item_kind !== "place" && item.item_kind !== "production" && item.place_id != null
      ? placePath(lang, item.place_id, placeName)
      : null;
  const typeLabel = item.production_type ? text.types[item.production_type] : null;
  return (
    <li className="flex gap-4 border-b border-line py-5">
      {poster ? (
        // eslint-disable-next-line @next/next/no-img-element -- TMDB poster, linked not copied (ADR-011)
        <img
          src={poster}
          alt=""
          width={64}
          height={96}
          loading="lazy"
          referrerPolicy="no-referrer"
          className="h-24 w-16 shrink-0 bg-surface-2 object-cover shadow-[0_1px_0_var(--border)]"
        />
      ) : (
        <div
          aria-hidden="true"
          className="flex h-24 w-16 shrink-0 items-center justify-center bg-surface-2 font-display text-2xl font-semibold italic text-accent"
        >
          {item.title.trim().charAt(0).toUpperCase()}
        </div>
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-accent">
            {text.kinds[item.item_kind]}
          </span>
          {typeLabel && (
            <span className="text-[11px] uppercase tracking-[0.14em] text-muted before:mr-1.5 before:content-['·']">{typeLabel}</span>
          )}
        </div>
        <h3 className="mt-1 truncate font-display text-lg font-semibold leading-snug" title={item.title}>
          {titleHref ? (
            <ListLink href={titleHref} className="block truncate py-0.5 hover:text-accent">
              {item.title}
            </ListLink>
          ) : (
            item.title
          )}
        </h3>
        {item.subtitle && (
          <p className="truncate text-sm text-muted">
            {placeHref ? (
              <ListLink href={placeHref} className="block truncate py-0.5 hover:text-text">
                {item.subtitle}
              </ListLink>
            ) : (
              item.subtitle
            )}
          </p>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
          <span>{text.added.replace("{date}", date.format(new Date(item.added_at)))}</span>
          {map ? (
            <a href={map} target="_blank" rel="noopener noreferrer" className="hover:text-text">
              {text.map} ↗
            </a>
          ) : item.place_precision === "city" ? (
            <span title={text.cityOnlyHelp}>{text.cityOnly}</span>
          ) : null}
          {source && (
            <a href={source.href} title={source.label} aria-label={`${text.source}: ${source.label}`}
               target="_blank" rel="noopener noreferrer" className="hover:text-text">
              {text.source} ↗
            </a>
          )}
        </div>
      </div>
    </li>
  );
}
