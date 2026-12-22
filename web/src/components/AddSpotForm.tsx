"use client";

import { useEffect, useState, type FormEvent } from "react";
import { API_URL } from "@/lib/api";
import { turnstileHeaders } from "@/lib/turnstile";
import { WAKE_NOTE_MS, WAKE_TIMEOUT_MS } from "@/lib/waking";

export interface AddSpotText {
  production: string;
  productionHint: string;
  place: string;
  placeHint: string;
  city: string;
  cityOther: string;
  link: string;
  linkHint: string;
  note: string;
  send: string;
  sending: string;
  waking: string;
  thanks: string;
  another: string;
  tooFast: string;
  unavailable: string;
  invalid: string;
  privacy: string;
}

const CITIES = ["Mumbai"]; // ShotSpot knows Mumbai only (ADR-024)

type State = "idle" | "sending" | "sent" | { error: string };

/** "I know a spot!" Sends a suggestion to POST /submit; it waits for review. */
export function AddSpotForm({ text, defaults }: { text: AddSpotText; defaults?: { production?: string; place?: string; city?: string } }) {
  const [state, setState] = useState<State>("idle");
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (state !== "sending") return;
    const timer = setTimeout(() => setSlow(true), WAKE_NOTE_MS);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [state]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const body = {
      production: data.production?.trim() ?? "",
      place: data.place?.trim() ?? "",
      city: data.city?.trim() || null,
      link: data.link?.trim() || null,
      note: data.note?.trim() || null,
      website: data.website ?? "", // hidden decoy: people never see it, bots fill it in
    };
    setState("sending");
    try {
      const res = await fetch(`${API_URL}/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...(await turnstileHeaders()) },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(WAKE_TIMEOUT_MS),
      });
      if (res.status === 201) return setState("sent");
      if (res.status === 429) return setState({ error: text.tooFast });
      if (res.status === 422) return setState({ error: text.invalid });
      setState({ error: text.unavailable });
    } catch {
      setState({ error: text.unavailable });
    }
  }

  if (state === "sent") {
    return (
      <div role="status" className="rounded-3xl border border-line bg-surface p-6 shadow-card">
        <p className="font-semibold">{text.thanks}</p>
        <button type="button" onClick={() => setState("idle")} className="mt-4 rounded-xl border border-line px-4 py-2 text-sm hover:border-accent">
          {text.another}
        </button>
      </div>
    );
  }

  const field = "w-full rounded-xl border border-line bg-bg px-4 py-3 outline-none focus:border-accent";
  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4 rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6">
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {text.production}
        <input name="production" required minLength={2} maxLength={200} defaultValue={defaults?.production} placeholder={text.productionHint} className={field} />
      </label>
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {text.place}
        <input name="place" required minLength={2} maxLength={200} defaultValue={defaults?.place} placeholder={text.placeHint} className={field} />
      </label>
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {text.city}
        <select name="city" defaultValue={defaults?.city ?? CITIES[0]} className={field}>
          {CITIES.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {text.link}
        <input name="link" type="url" pattern="https://.*" maxLength={500} placeholder="https://" className={field} />
        <span className="text-xs font-normal text-muted">{text.linkHint}</span>
      </label>
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {text.note}
        <textarea name="note" maxLength={1000} rows={3} className={field} />
      </label>
      {/* Decoy for bots: hidden from people and screen readers, never focused. */}
      <div aria-hidden="true" className="absolute -left-[9999px] h-0 w-0 overflow-hidden">
        <label>
          Website
          <input name="website" tabIndex={-1} autoComplete="off" />
        </label>
      </div>
      {typeof state === "object" && (
        <p role="alert" className="text-sm text-danger">{state.error}</p>
      )}
      {state === "sending" && slow && <p role="status" className="text-sm text-muted">{text.waking}</p>}
      <button type="submit" disabled={state === "sending"} className="self-start rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong disabled:opacity-60">
        {state === "sending" ? text.sending : text.send}
      </button>
      <p className="text-xs text-muted">{text.privacy}</p>
    </form>
  );
}
