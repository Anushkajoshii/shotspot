"use client";

import { useState } from "react";
import { sendFeedback } from "@/lib/api";

export interface FeedbackText {
  question: string;
  yes: string;
  no: string;
  thanks: string;
  failed: string;
}

/** "Is this the right place?" One answer per result. */
export function FeedbackButtons({ uploadId, text }: { uploadId: string; text: FeedbackText }) {
  const [state, setState] = useState<"idle" | "sending" | "thanks" | "failed">("idle");

  async function answer(correct: boolean) {
    setState("sending");
    setState((await sendFeedback(uploadId, correct)) ? "thanks" : "failed");
  }

  if (state === "thanks") return <p className="mt-4 text-sm text-teal" role="status">{text.thanks}</p>;
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2 text-sm" role="group" aria-label={text.question}>
      <span className="text-muted">{text.question}</span>
      <button
        type="button"
        disabled={state === "sending"}
        onClick={() => void answer(true)}
        className="rounded-full border border-line px-3 py-1 hover:border-accent disabled:opacity-60"
      >
        👍 {text.yes}
      </button>
      <button
        type="button"
        disabled={state === "sending"}
        onClick={() => void answer(false)}
        className="rounded-full border border-line px-3 py-1 hover:border-accent disabled:opacity-60"
      >
        👎 {text.no}
      </button>
      {state === "failed" && <span className="text-xs text-muted" role="status">{text.failed}</span>}
    </div>
  );
}
