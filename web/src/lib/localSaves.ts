"use client";

/**
 * The bucket list for someone who hasn't signed in: kept in this browser
 * only (localStorage), never sent anywhere. Signing in later moves it into
 * the account (mergeLocalSaves in lib/auth/mine.ts).
 */

export interface LocalSave {
  place_id: number;
  name: string;
  city: string;
  visited: boolean;
  saved_at: string;
}

const KEY = "shotspot.saves.v1";
const MAX = 500;
const EVENT = "shotspot:saves";

function clean(x: unknown): LocalSave | null {
  if (!x || typeof x !== "object") return null;
  const r = x as Record<string, unknown>;
  if (typeof r.place_id !== "number" || !Number.isInteger(r.place_id) || r.place_id <= 0) return null;
  const text = (v: unknown, n: number) => (typeof v === "string" ? v.slice(0, n) : "");
  return {
    place_id: r.place_id,
    name: text(r.name, 200),
    city: text(r.city, 60),
    visited: r.visited === true,
    saved_at: text(r.saved_at, 40) || new Date(0).toISOString(),
  };
}

/** What this browser has saved, newest first. Anything malformed is dropped. */
export function readLocalSaves(): LocalSave[] {
  try {
    const raw = JSON.parse(window.localStorage.getItem(KEY) ?? "[]");
    if (!Array.isArray(raw)) return [];
    return raw.map(clean).filter((s): s is LocalSave => s !== null).slice(0, MAX);
  } catch {
    return [];
  }
}

function write(saves: LocalSave[]) {
  try {
    if (saves.length === 0) window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, JSON.stringify(saves.slice(0, MAX)));
  } catch {
    // Storage full or blocked (private mode): the save just doesn't stick.
  }
  window.dispatchEvent(new Event(EVENT));
}

export const isSavedLocally = (placeId: number) => readLocalSaves().some((s) => s.place_id === placeId);

export function saveLocally(place: { id: number; name: string; city: string }) {
  const rest = readLocalSaves().filter((s) => s.place_id !== place.id);
  write([{ place_id: place.id, name: place.name, city: place.city, visited: false, saved_at: new Date().toISOString() }, ...rest]);
}

export const unsaveLocally = (placeId: number) => write(readLocalSaves().filter((s) => s.place_id !== placeId));

export const setVisitedLocally = (placeId: number, visited: boolean) =>
  write(readLocalSaves().map((s) => (s.place_id === placeId ? { ...s, visited } : s)));

export const clearLocalSaves = () => write([]);

/** Call back when the list changes, in this tab or another. Returns the unsubscribe. */
export function onLocalSaves(fn: () => void): () => void {
  const storage = (e: StorageEvent) => e.key === KEY && fn();
  window.addEventListener(EVENT, fn);
  window.addEventListener("storage", storage);
  return () => {
    window.removeEventListener(EVENT, fn);
    window.removeEventListener("storage", storage);
  };
}
