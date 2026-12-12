"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ListLink } from "./ListLink";
import { useUser } from "@/lib/auth/useUser";
import { supabaseBrowser } from "@/lib/auth/browser";
import { listFollows, listSaves, mergeLocalSaves, removeAll, setVisited, unfollow, unsave, type Follow, type SavedPlace } from "@/lib/auth/mine";
import { onLocalSaves, readLocalSaves, setVisitedLocally, unsaveLocally, type LocalSave } from "@/lib/localSaves";
import { cityPath, placePath, starPath, titlePath } from "@/lib/explore";
import { cleanFeed, type FeedItem } from "@/lib/feed";
import type { Locale } from "@/i18n/config";

export interface MeText {
  title: string;
  signedInAs: string;
  signInPrompt: string;
  signIn: string;
  localNote: string;
  syncTitle: string;
  syncNote: string;
  bucket: string;
  bucketEmpty: string;
  visited: string;
  remove: string;
  following: string;
  followingEmpty: string;
  newForYou: string;
  newEmpty: string;
  signOut: string;
  removeAll: string;
  removeAllConfirm: string;
  removed: string;
  failed: string;
}

/** Items from the last 30 days that touch something this person follows. */
export function forYou(items: FeedItem[], follows: Follow[]): FeedItem[] {
  const productions = new Set(follows.map((f) => f.production_id).filter(Boolean));
  const cities = follows.map((f) => f.city).filter((c): c is string => Boolean(c)).map((c) => c.toLowerCase());
  return items
    .filter(
      (i) =>
        (i.production_id != null && productions.has(i.production_id)) ||
        cities.some((c) => (i.subtitle ?? "").toLowerCase().split(", ").includes(c)),
    )
    .slice(0, 20);
}

export function MyShotSpot({ text, lang }: { text: MeText; lang: Locale }) {
  const user = useUser();
  const router = useRouter();
  const [saves, setSaves] = useState<SavedPlace[] | null>(null);
  const [follows, setFollows] = useState<Follow[] | null>(null);
  const [news, setNews] = useState<FeedItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let alive = true;
    (async () => {
      try {
        await mergeLocalSaves().catch(() => 0);
        const [s, f] = await Promise.all([listSaves(), listFollows()]);
        if (!alive) return;
        setSaves(s);
        setFollows(f);
        const { data } = await supabaseBrowser().rpc("feed", { days: 30, max_results: 200 });
        if (alive) setNews(forYou(cleanFeed(data), f));
      } catch {
        if (alive) setError(text.failed);
      }
    })();
    return () => {
      alive = false;
    };
  }, [user, text.failed]);

  if (user === undefined) return null;
  if (user === null) return <LocalBucket text={text} lang={lang} />;

  async function act(fn: () => Promise<void>, after: () => void) {
    try {
      await fn();
      after();
    } catch {
      setError(text.failed);
    }
  }

  const card = "rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6";
  return (
    <div className="flex flex-col gap-6">
      <p className="text-sm text-muted">{text.signedInAs.replace("{email}", user.email ?? "")}</p>
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}

      <section className={card} aria-labelledby="me-bucket">
        <h2 id="me-bucket" className="font-semibold">{text.bucket}</h2>
        {saves && saves.length === 0 && <p className="mt-2 text-sm text-muted">{text.bucketEmpty}</p>}
        <ul className="mt-3 divide-y divide-line">
          {(saves ?? []).map((s) => (
            <li key={s.place_id} className="flex items-center justify-between gap-3 py-2.5">
              <label className="flex min-w-0 items-center gap-3">
                <input
                  type="checkbox"
                  checked={s.visited}
                  aria-label={`${text.visited}: ${s.places?.name ?? ""}`}
                  onChange={(e) => {
                    const visited = e.currentTarget.checked;
                    void act(() => setVisited(s.place_id, visited), () =>
                      setSaves((all) => (all ?? []).map((x) => (x.place_id === s.place_id ? { ...x, visited } : x))),
                    );
                  }}
                  className="h-4 w-4 accent-[var(--accent)]"
                />
                {s.places ? (
                  <ListLink href={placePath(lang, s.places.id, s.places.name)} className={`truncate hover:text-accent ${s.visited ? "text-muted line-through" : ""}`}>
                    {s.places.name}, {s.places.city}
                  </ListLink>
                ) : null}
              </label>
              <button
                type="button"
                onClick={() => void act(() => unsave(s.place_id), () => setSaves((all) => (all ?? []).filter((x) => x.place_id !== s.place_id)))}
                className="shrink-0 text-xs text-muted hover:text-text"
              >
                {text.remove}
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className={card} aria-labelledby="me-following">
        <h2 id="me-following" className="font-semibold">{text.following}</h2>
        {follows && follows.length === 0 && <p className="mt-2 text-sm text-muted">{text.followingEmpty}</p>}
        <ul className="mt-3 flex flex-wrap gap-2">
          {(follows ?? []).map((f) => {
            const href = f.productions
              ? titlePath(lang, f.productions.id, f.productions.title)
              : f.people
                ? starPath(lang, f.people.id, f.people.name)
                : cityPath(lang, f.city ?? "");
            const name = f.productions?.title ?? f.people?.name ?? f.city ?? "";
            return (
              <li key={f.id} className="inline-flex items-center gap-1 rounded-full border border-line py-1 pr-1 pl-3 text-sm">
                <ListLink href={href} className="hover:text-accent">{name}</ListLink>
                <button
                  type="button"
                  aria-label={`${text.remove}: ${name}`}
                  onClick={() => void act(() => unfollow(f.id), () => setFollows((all) => (all ?? []).filter((x) => x.id !== f.id)))}
                  className="rounded-full px-2 text-muted hover:text-text"
                >
                  ×
                </button>
              </li>
            );
          })}
        </ul>
      </section>

      <section className={card} aria-labelledby="me-new">
        <h2 id="me-new" className="font-semibold">{text.newForYou}</h2>
        {news.length === 0 ? (
          <p className="mt-2 text-sm text-muted">{text.newEmpty}</p>
        ) : (
          <ul className="mt-3 divide-y divide-line">
            {news.map((i) => (
              <li key={`${i.item_kind}-${i.item_id}`} className="py-2.5 text-sm">
                <span className="font-medium">{i.title}</span>
                {i.subtitle ? <span className="text-muted"> · {i.subtitle}</span> : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={async () => {
            await supabaseBrowser().auth.signOut();
            router.push(`/${lang}`);
          }}
          className="rounded-xl border border-line px-4 py-2 text-sm hover:border-accent"
        >
          {text.signOut}
        </button>
        <button
          type="button"
          onClick={() => {
            if (!window.confirm(text.removeAllConfirm)) return;
            void act(removeAll, () => {
              setSaves([]);
              setFollows([]);
              setNews([]);
              setError(text.removed);
            });
          }}
          className="rounded-xl border border-line px-4 py-2 text-sm text-danger hover:border-danger"
        >
          {text.removeAll}
        </button>
      </div>
    </div>
  );
}

/** The bucket list kept in this browser, for someone without an account. */
function LocalBucket({ text, lang }: { text: MeText; lang: Locale }) {
  const [saves, setSaves] = useState<LocalSave[] | null>(null);
  useEffect(() => {
    const read = () => setSaves(readLocalSaves());
    read();
    return onLocalSaves(read);
  }, []);
  if (saves === null) return null;
  return (
    <div className="flex flex-col gap-8">
      <section className="border-t-[3px] border-text pt-4" aria-labelledby="me-bucket">
        <h2 id="me-bucket" className="font-display text-2xl font-semibold italic">{text.bucket}</h2>
        <p className="mt-1 text-sm text-muted">{text.localNote}</p>
        {saves.length === 0 && <p className="mt-3 text-sm text-muted">{text.bucketEmpty}</p>}
        <ul className="mt-3 divide-y divide-line">
          {saves.map((s) => (
            <li key={s.place_id} className="flex items-center justify-between gap-3 py-2.5">
              <label className="flex min-w-0 items-center gap-3">
                <input
                  type="checkbox"
                  checked={s.visited}
                  aria-label={`${text.visited}: ${s.name}`}
                  onChange={(e) => setVisitedLocally(s.place_id, e.currentTarget.checked)}
                  className="h-4 w-4 accent-[var(--accent)]"
                />
                <ListLink href={placePath(lang, s.place_id, s.name)} className={`truncate hover:text-accent ${s.visited ? "text-muted line-through" : ""}`}>
                  {s.name}{s.city ? `, ${s.city}` : ""}
                </ListLink>
              </label>
              <button type="button" onClick={() => unsaveLocally(s.place_id)} className="shrink-0 text-xs text-muted hover:text-text">
                {text.remove}
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section className="border border-line bg-surface p-5 sm:p-6" aria-labelledby="me-sync">
        <h2 id="me-sync" className="font-display text-xl font-semibold">{text.syncTitle}</h2>
        <p className="mt-1 text-sm text-muted">{text.syncNote}</p>
        <ListLink href={`/${lang}/signin?next=/${lang}/me`} className="mt-4 inline-block bg-accent px-5 py-3 text-[12px] font-semibold uppercase tracking-[0.12em] text-accent-ink hover:bg-accent-strong">
          {text.signIn}
        </ListLink>
      </section>
    </div>
  );
}
