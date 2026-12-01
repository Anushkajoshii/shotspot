"use client";

import { useState, type FormEvent } from "react";
import { safeNext, supabaseBrowser } from "@/lib/auth/browser";

export interface SignInText {
  title: string;
  subtitle: string;
  email: string;
  sendLink: string;
  sending: string;
  sent: string;
  google: string;
  or: string;
  linkError: string;
  failed: string;
  tooMany: string;
  privacy: string;
}

/** Sign in with an email link or Google. ShotSpot never sees a password. */
export function SignInForm({ text, next, linkError, google }: { text: SignInText; next: string; linkError: boolean; google: boolean }) {
  const [state, setState] = useState<"idle" | "sending" | "sent" | { error: string }>(linkError ? { error: text.linkError } : "idle");
  const callback = () => `${window.location.origin}/auth/callback?next=${encodeURIComponent(safeNext(next))}`;

  async function sendLink(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const email = String(new FormData(e.currentTarget).get("email") ?? "").trim();
    setState("sending");
    const { error } = await supabaseBrowser().auth.signInWithOtp({
      email,
      options: { emailRedirectTo: callback(), shouldCreateUser: true },
    });
    if (!error) return setState("sent");
    setState({ error: error.status === 429 ? text.tooMany : text.failed });
  }

  async function withGoogle() {
    const { error } = await supabaseBrowser().auth.signInWithOAuth({ provider: "google", options: { redirectTo: callback() } });
    if (error) setState({ error: text.failed });
  }

  if (state === "sent") {
    return <p role="status" className="rounded-3xl border border-line bg-surface p-6 shadow-card">{text.sent}</p>;
  }
  const field = "w-full rounded-xl border border-line bg-bg px-4 py-3 outline-none focus:border-accent";
  return (
    <div className="flex flex-col gap-4 rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6">
      {google && (
        <>
          <button type="button" onClick={() => void withGoogle()} className="rounded-xl border border-line px-5 py-3 font-semibold hover:border-accent">
            {text.google}
          </button>
          <p className="text-center text-xs text-muted">{text.or}</p>
        </>
      )}
      <form onSubmit={sendLink} className="flex flex-col gap-3">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {text.email}
          <input name="email" type="email" required autoComplete="email" maxLength={254} className={field} />
        </label>
        <button type="submit" disabled={state === "sending"} className="rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong disabled:opacity-60">
          {state === "sending" ? text.sending : text.sendLink}
        </button>
      </form>
      {typeof state === "object" && <p role="alert" className="text-sm text-danger">{state.error}</p>}
      <p className="text-xs text-muted">{text.privacy}</p>
    </div>
  );
}
