/** Typed client for the ShotSpot model API. */

import { turnstileHeaders } from "./turnstile";

export const API_URL = (process.env.NEXT_PUBLIC_SHOTSPOT_API ?? "http://localhost:7860").replace(/\/$/, "");
// The API runs on a free server that sleeps when idle; waking it takes up to
// about two minutes, so give the first search that long (ADR-015).
const TIMEOUT_MS = 180_000;

export type ProductionType = "film" | "series" | "music_video" | "youtube";

export interface Credit {
  url: string;
  author: string;
  licence: string;
  licence_url: string | null;
  source_url: string;
}

export interface Place {
  key: string;
  name: string;
  city: string;
  country: string;
  lat: number;
  lon: number;
  precision: "city" | "area" | "spot";
  wikidata_qid: string | null;
  photo: Credit | null;
}

export interface Production {
  title: string;
  type: ProductionType;
  year: number | null;
  wikidata_qid: string | null;
  imdb_id: string | null;
}

export interface RecogniseResult {
  status: "match" | "not_known";
  upload_id: string;
  model_version: string;
  place: Place | null;
  confidence: number;
  /** in_view: next to the answer and nearly as similar, so likely in the photo too. */
  alternatives: { place: Place; similarity: number; in_view?: boolean }[];
  productions: Production[];
  productions_total: number;
  used_gps: boolean;
  latency_ms: number;
  /** The person ticked "help improve ShotSpot" and the photo was kept. */
  kept?: boolean;
}

export type ErrorCode =
  | "not_an_image"
  | "image_too_large"
  | "too_many_requests"
  | "network"
  | "timeout"
  | "server"
  | "unsupported";

export class ApiError extends Error {
  constructor(public code: ErrorCode, public retryAfterS?: number) {
    super(code);
    this.name = "ApiError";
  }
}

/** Map an HTTP failure to one of our friendly error codes. */
export function errorFromResponse(status: number, body: unknown, retryAfter: string | null): ApiError {
  const code = typeof body === "object" && body && "error" in body ? String((body as { error: unknown }).error) : "";
  if (status === 429) return new ApiError("too_many_requests", Number(retryAfter) || undefined);
  if (status === 413 || code === "image_too_large") return new ApiError("image_too_large");
  if (status === 400 || code === "not_an_image" || code === "empty_upload") return new ApiError("not_an_image");
  return new ApiError("server");
}

export async function recognise(
  image: Blob,
  coords?: { lat: number; lon: number } | null,
  fetchImpl: typeof fetch = fetch,
  keep = false,
): Promise<RecogniseResult> {
  const form = new FormData();
  form.append("image", image, "photo.jpg");
  if (keep) form.append("keep", "true");
  if (coords) {
    form.append("lat", coords.lat.toFixed(5));
    form.append("lon", coords.lon.toFixed(5));
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetchImpl(`${API_URL}/recognise`, { method: "POST", body: form, signal: controller.signal });
  } catch (err) {
    throw new ApiError(err instanceof DOMException && err.name === "AbortError" ? "timeout" : "network");
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw errorFromResponse(res.status, body, res.headers.get("Retry-After"));
  }
  return (await res.json()) as RecogniseResult;
}

/** How we describe the calibrated probability that the answer is right. */
export function confidenceLabel(probability: number): "strong" | "good" | "possible" {
  if (probability >= 0.85) return "strong";
  if (probability >= 0.65) return "good";
  return "possible";
}

/**
 * Thumbs up / down on a result. Stored only next to that search's log row
 * (model version, answer, confidence): never the photo, never who sent it.
 * Returns true when it was saved; feedback is best-effort and never throws.
 */
export async function sendFeedback(uploadId: string, correct: boolean, fetchImpl: typeof fetch = fetch): Promise<boolean> {
  try {
    const res = await fetchImpl(`${API_URL}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ upload_id: uploadId, correct }),
      signal: AbortSignal.timeout(10_000),
    });
    return res.status === 204;
  } catch {
    return false;
  }
}

async function postJson(
  path: string,
  body: unknown,
  fetchImpl: typeof fetch,
  extraHeaders: () => Promise<Record<string, string>> = async () => ({}),
): Promise<boolean> {
  try {
    const res = await fetchImpl(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(await extraHeaders()) },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(10_000),
    });
    return res.status === 204;
  } catch {
    return false;
  }
}

/** Delete a photo the person gave us. */
export function forgetPhoto(uploadId: string, fetchImpl: typeof fetch = fetch): Promise<boolean> {
  return postJson("/forget", { upload_id: uploadId }, fetchImpl);
}

/** Where a photo the person gave us really is, in their words. */
export function sendPlaceHint(uploadId: string, place: string, fetchImpl: typeof fetch = fetch): Promise<boolean> {
  return postJson("/hint", { upload_id: uploadId, place: place.trim().slice(0, 120) }, fetchImpl);
}

/** "This frame is from <film>" after a confident answer: a proposal for review (ADR-031). */
export function sendFrameFilm(uploadId: string, title: string, fetchImpl: typeof fetch = fetch): Promise<boolean> {
  return postJson("/frame-film", { upload_id: uploadId, title: title.trim().slice(0, 200) }, fetchImpl, () => turnstileHeaders());
}
