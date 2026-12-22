"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ListLink } from "./ListLink";
import { API_URL } from "@/lib/api";
import { turnstileHeaders } from "@/lib/turnstile";
import { WAKE_NOTE_MS, WAKE_TIMEOUT_MS } from "@/lib/waking";
import { placePath, titlePath } from "@/lib/explore";
import type { Locale } from "@/i18n/config";

/** One spot from POST /ask (see api/ask.py). */
export interface AskResult {
  production_id: number;
  title: string;
  type: string;
  year: number | null;
  place_id: number;
  place_name: string;
  city: string;
  country: string;
  precision: string;
  scene_note: string | null;
  person_name: string | null;
}

export interface AskText {
  title: string;
  subtitle: string;
  placeholder: string;
  button: string;
  asking: string;
  examples: string[];
  waking: string;
  notFound: string;
  offTopic: string;
  widened: string;
  unavailable: string;
  tooFast: string;
  tooShort: string;
  fromDatabase: string;
}

type State =
  | { kind: "idle" }
  | { kind: "asking" }
  | { kind: "answered"; results: AskResult[]; widened: boolean }
  | { kind: "message"; text: string };

export async function askShotSpot(question: string, signal?: AbortSignal): Promise<Response> {
  return fetch(`${API_URL}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(await turnstileHeaders()) },
    body: JSON.stringify({ question }),
    signal,
  });
}

/** "Where was … shot?" Answers come only from ShotSpot's database. */
export function AskBox({ text, lang }: { text: AskText; lang: Locale }) {
  const [question, setQuestion] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });

  const [slow, setSlow] = useState(false);
  const asking = state.kind === "asking";

  useEffect(() => {
    if (!asking) return;
    const timer = setTimeout(() => setSlow(true), WAKE_NOTE_MS);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [asking]);

  async function ask(q: string) {
    const trimmed = q.trim();
    if (trimmed.length < 3) {
      setState({ kind: "message", text: text.tooShort });
      return;
    }
    setState({ kind: "asking" });
    try {
      const res = await askShotSpot(trimmed.slice(0, 200), AbortSignal.timeout(WAKE_TIMEOUT_MS));
      if (res.status === 429) return setState({ kind: "message", text: text.tooFast });
      if (!res.ok) return setState({ kind: "message", text: text.unavailable });
      const body = (await res.json()) as { status: string; results: AskResult[]; widened?: boolean };
      if (body.status === "off_topic") return setState({ kind: "message", text: text.offTopic });
      if (body.status !== "answered" || !Array.isArray(body.results) || body.results.length === 0) {
        return setState({ kind: "message", text: text.notFound });
      }
      setState({ kind: "answered", results: body.results, widened: body.widened === true });
    } catch {
      setState({ kind: "message", text: text.unavailable });
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void ask(question);
  }

  return (
    <section id="ask" aria-labelledby="ask-title" className="mb-10 scroll-mt-6 rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6">
      <h2 id="ask-title" className="font-display text-2xl font-semibold tracking-tight">{text.title}</h2>
      <p className="mt-1 text-sm text-muted">{text.subtitle}</p>
      <form onSubmit={onSubmit} className="mt-4 flex flex-col gap-2 sm:flex-row" role="search">
        <label htmlFor="ask-input" className="sr-only">{text.title}</label>
        <input
          id="ask-input"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          maxLength={200}
          placeholder={text.placeholder}
          className="min-w-0 flex-1 rounded-xl border border-line bg-bg px-4 py-3 outline-none focus:border-accent"
        />
        <button
          type="submit"
          disabled={state.kind === "asking"}
          className="rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong disabled:opacity-60"
        >
          {state.kind === "asking" ? text.asking : text.button}
        </button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2">
        {text.examples.map((ex) => (
          <button
            key={ex}
            type="button"
            onClick={() => {
              setQuestion(ex);
              void ask(ex);
            }}
            className="rounded-full border border-line px-3 py-1 text-xs text-muted hover:border-accent hover:text-text"
          >
            {ex}
          </button>
        ))}
      </div>

      <div aria-live="polite" className="mt-4">
        {state.kind === "message" && <p className="text-sm text-muted">{state.text}</p>}
        {asking && slow && <p className="text-sm text-muted">{text.waking}</p>}
        {state.kind === "answered" && (
          <>
            {state.widened && <p className="mb-2 text-sm text-muted">{text.widened}</p>}
            <ul className="divide-y divide-line">
              {state.results.map((r) => (
                <li key={`${r.production_id}-${r.place_id}`} className="py-2.5">
                  <ListLink href={titlePath(lang, r.production_id, r.title)} className="font-medium hover:text-accent">
                    {r.title}
                    {r.year ? ` (${r.year})` : ""}
                  </ListLink>
                  <span className="text-muted"> · </span>
                  <ListLink href={placePath(lang, r.place_id, r.place_name)} className="text-muted hover:text-text">
                    {r.place_name === r.city ? `${r.city}, ${r.country}` : `${r.place_name}, ${r.city}`}
                  </ListLink>
                  {r.person_name && <span className="text-xs text-muted"> · {r.person_name}</span>}
                </li>
              ))}
            </ul>
            <p className="mt-3 text-xs text-muted">{text.fromDatabase}</p>
          </>
        )}
      </div>
    </section>
  );
}
