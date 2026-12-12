"use client";

import { useState } from "react";
import { sendFrameFilm } from "@/lib/api";
import type { Dictionary } from "@/i18n/dictionaries";

/**
 * Under a confident answer: "which film is this frame from?" The answer
 * becomes a proposal that a person checks (ADR-031); nothing goes live from here.
 */
export function FrameFilmNote({ uploadId, text }: { uploadId: string; text: Dictionary["frameFilm"] }) {
  const [title, setTitle] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "sent">("idle");

  if (state === "sent") return <p className="mt-4 text-sm text-teal" role="status">{text.thanks}</p>;

  return (
    <form
      className="mt-4 border-t border-line pt-3 text-sm"
      onSubmit={async (e) => {
        e.preventDefault();
        if (title.trim().length < 2 || state === "sending") return;
        setState("sending");
        // Always "sent": the server answers the same either way.
        await sendFrameFilm(uploadId, title);
        setState("sent");
      }}
    >
      <label htmlFor={`film-${uploadId}`} className="font-medium">{text.label}</label>
      <div className="mt-2 flex gap-2">
        <input
          id={`film-${uploadId}`}
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          placeholder={text.placeholder}
          className="min-w-0 flex-1 border border-line bg-surface px-3 py-1.5"
        />
        <button type="submit" disabled={state === "sending" || title.trim().length < 2} className="border border-line px-3 py-1.5 hover:border-accent disabled:opacity-50">
          {text.send}
        </button>
      </div>
      <p className="mt-1.5 text-xs text-muted">{text.privacy}</p>
    </form>
  );
}
