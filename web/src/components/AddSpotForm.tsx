"use client";

import { useState, type FormEvent } from "react";
import { API_URL } from "@/lib/api";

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
  thanks: string;
  another: string;
  tooFast: string;
  unavailable: string;
  invalid: string;
  privacy: string;
}

const CITIES = ["Mumbai", "Delhi", "Hyderabad", "Jaipur", "Goa", "Agra", "Udaipur", "Jodhpur", "Los Angeles"];

type State = "idle" | "sending" | "sent" | { error: string };

/** "I know a spot!" Sends a suggestion to POST /submit; it waits for review. */
export function AddSpotForm({ text, defaults }: { text: AddSpotText; defaults?: { production?: string; place?: string; city?: string } }) {
  const [state, setState] = useState<State>("idle");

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
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(15_000),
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
        <select name="city" defaultValue={defaults?.city ?? ""} className={field}>
          <option value="">{text.cityOther}</option>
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
      <button type="submit" disabled={state === "sending"} className="self-start rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong disabled:opacity-60">
        {state === "sending" ? text.sending : text.send}
      </button>
      <p className="text-xs text-muted">{text.privacy}</p>
    </form>
  );
}
