import { API_URL } from "@/lib/api";
import { getModelStats, type ModelStats } from "@/lib/supabase";

/** The release's test-set numbers, as the API's /health reports them. */
export interface ReleaseNumbers {
  protocol?: string;
  "recall@1"?: number;
  "recall@5"?: number;
  right_answers?: number;
  known_answered?: number;
  unknown_caught?: number;
  test_photos?: number;
  target_precision?: number;
}

export interface ModelCard {
  version: string;
  photos: number;
  places: number;
  evaluation: ReleaseNumbers | null;
  live: ModelStats | null; // this version's searches over the last 30 days
}

const num = (x: unknown) => (typeof x === "number" && Number.isFinite(x) ? x : undefined);

/** Only the known fields, and only numbers where numbers belong. */
export function cleanRelease(x: unknown): ReleaseNumbers | null {
  if (!x || typeof x !== "object") return null;
  const r = x as Record<string, unknown>;
  const out: ReleaseNumbers = {
    protocol: typeof r.protocol === "string" ? r.protocol.slice(0, 200) : undefined,
    "recall@1": num(r["recall@1"]),
    "recall@5": num(r["recall@5"]),
    right_answers: num(r.right_answers),
    known_answered: num(r.known_answered),
    unknown_caught: num(r.unknown_caught),
    test_photos: num(r.test_photos),
    target_precision: num(r.target_precision),
  };
  return out["recall@1"] === undefined ? null : out;
}

/** "0.913" -> "91.3%"; missing -> "–". */
export const pct = (x: number | undefined) => (x === undefined ? "–" : `${(x * 100).toFixed(1)}%`);

/** The live model and how it does, or null when the API can't be reached. */
export async function getModelCard(): Promise<ModelCard | null> {
  try {
    const res = await fetch(`${API_URL}/health`, { next: { revalidate: 300 }, signal: AbortSignal.timeout(30_000) });
    if (!res.ok) return null;
    const h = (await res.json()) as Record<string, unknown>;
    if (typeof h.model_version !== "string") return null;
    const stats = (await getModelStats()) ?? [];
    return {
      version: h.model_version,
      photos: num(h.photos_indexed) ?? 0,
      places: num(h.places_indexed) ?? 0,
      evaluation: cleanRelease(h.evaluation),
      live: stats.find((s) => s.model_version === h.model_version) ?? null,
    };
  } catch {
    return null;
  }
}
