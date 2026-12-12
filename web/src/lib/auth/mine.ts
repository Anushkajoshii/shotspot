"use client";

import { supabaseBrowser } from "./browser";
import { clearLocalSaves, readLocalSaves } from "@/lib/localSaves";

/**
 * A signed-in person's own bucket list (saves) and follows. Every call runs
 * with their session; Row Level Security (db/migrations/0002) means they can
 * only ever read or change their own rows.
 */

export type FollowTarget = { production_id: number } | { person_id: number } | { city: string };

export interface SavedPlace {
  place_id: number;
  visited: boolean;
  created_at: string;
  places: { id: number; name: string; city: string } | null;
}

export interface Follow {
  id: number;
  production_id: number | null;
  person_id: number | null;
  city: string | null;
  productions: { id: number; title: string } | null;
  people: { id: number; name: string } | null;
}

async function userId(): Promise<string> {
  const { data } = await supabaseBrowser().auth.getUser();
  if (!data.user) throw new Error("not_signed_in");
  return data.user.id;
}

function check<T>(res: { data: T | null; error: unknown }): T {
  if (res.error) throw new Error("request_failed");
  return res.data as T;
}

export async function isSaved(placeId: number): Promise<boolean> {
  const res = await supabaseBrowser().from("saves").select("place_id").eq("place_id", placeId).maybeSingle();
  return Boolean(check(res));
}

export async function save(placeId: number): Promise<void> {
  check(await supabaseBrowser().from("saves").upsert({ user_id: await userId(), place_id: placeId }));
}

export async function unsave(placeId: number): Promise<void> {
  check(await supabaseBrowser().from("saves").delete().eq("place_id", placeId));
}

export async function setVisited(placeId: number, visited: boolean): Promise<void> {
  check(await supabaseBrowser().from("saves").update({ visited }).eq("place_id", placeId));
}

export async function listSaves(): Promise<SavedPlace[]> {
  return check(
    await supabaseBrowser()
      .from("saves")
      .select("place_id, visited, created_at, places(id, name, city)")
      .order("created_at", { ascending: false })
      .limit(500),
  ) as unknown as SavedPlace[];
}

/** The column and value that identify what's followed. */
function targetColumn(t: FollowTarget): [string, string | number] {
  if ("production_id" in t) return ["production_id", t.production_id];
  if ("person_id" in t) return ["person_id", t.person_id];
  return ["city", t.city];
}

export async function followId(t: FollowTarget): Promise<number | null> {
  const [column, value] = targetColumn(t);
  const res = await supabaseBrowser().from("follows").select("id").eq(column, value).maybeSingle();
  return (check(res) as { id: number } | null)?.id ?? null;
}

export async function follow(t: FollowTarget): Promise<void> {
  check(await supabaseBrowser().from("follows").insert({ user_id: await userId(), ...t }));
}

export async function unfollow(id: number): Promise<void> {
  check(await supabaseBrowser().from("follows").delete().eq("id", id));
}

export async function listFollows(): Promise<Follow[]> {
  return check(
    await supabaseBrowser()
      .from("follows")
      .select("id, production_id, person_id, city, productions(id, title), people(id, name)")
      .order("created_at", { ascending: false })
      .limit(500),
  ) as unknown as Follow[];
}

/** Remove everything this person saved or followed. */
export async function removeAll(): Promise<void> {
  const id = await userId();
  check(await supabaseBrowser().from("saves").delete().eq("user_id", id));
  check(await supabaseBrowser().from("follows").delete().eq("user_id", id));
}

/**
 * Move what this browser saved while signed out into the account, once,
 * keeping "visited". The browser's copy is cleared only after it's stored.
 */
export async function mergeLocalSaves(): Promise<number> {
  const local = readLocalSaves();
  if (local.length === 0) return 0;
  const id = await userId();
  const rows = local.map((s) => ({ user_id: id, place_id: s.place_id, visited: s.visited }));
  const saves = () => supabaseBrowser().from("saves");
  const all = await saves().upsert(rows, { onConflict: "user_id,place_id" });
  if (all.error) {
    // One bad row (a place since removed) fails the batch: store the rest one by one.
    for (const row of rows) await saves().upsert(row, { onConflict: "user_id,place_id" });
  }
  clearLocalSaves();
  return local.length;
}
