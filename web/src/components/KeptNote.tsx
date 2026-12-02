"use client";

import { useState } from "react";
import { forgetPhoto, sendPlaceHint } from "@/lib/api";
import type { Dictionary } from "@/i18n/dictionaries";

/** Shown when the person gave us this photo: say where it is, or delete it. */
export function KeptNote({ uploadId, text }: { uploadId: string; text: Dictionary["kept"] }) {
  const [gone, setGone] = useState<"no" | "deleting" | "yes" | "failed">("no");
  const [hint, setHint] = useState("");
  const [hintSent, setHintSent] = useState(false);

  if (gone === "yes") return <p className="mt-4 text-sm text-muted" role="status">{text.removed}</p>;

  return (
    <div className="mt-4 rounded-2xl border border-line bg-surface p-4 text-sm">
      <p>{text.note}</p>
      {hintSent ? (
        <p className="mt-3 text-teal" role="status">{text.hintThanks}</p>
      ) : (
        <form
          className="mt-3 flex flex-wrap items-center gap-2"
          onSubmit={async (e) => {
            e.preventDefault();
            if (hint.trim().length >= 2 && (await sendPlaceHint(uploadId, hint))) setHintSent(true);
          }}
        >
          <label htmlFor={`hint-${uploadId}`} className="text-muted">{text.hintLabel}</label>
          <input
            id={`hint-${uploadId}`}
            value={hint}
            maxLength={120}
            onChange={(e) => setHint(e.target.value)}
            placeholder={text.hintPlaceholder}
            className="min-w-0 flex-1 rounded-lg border border-line bg-surface-2 px-3 py-1.5"
          />
          <button type="submit" className="rounded-lg border border-line px-3 py-1.5 hover:border-accent">
            {text.hintSend}
          </button>
        </form>
      )}
      <button
        type="button"
        disabled={gone === "deleting"}
        onClick={async () => {
          setGone("deleting");
          setGone((await forgetPhoto(uploadId)) ? "yes" : "failed");
        }}
        className="mt-3 font-medium text-danger hover:underline disabled:opacity-60"
      >
        {text.remove}
      </button>
      {gone === "failed" && <span className="ml-2 text-xs text-muted" role="status">{text.removeFailed}</span>}
    </div>
  );
}
