"use client";

import { useState } from "react";
import samples from "@/lib/samples.json";

export interface SampleText {
  title: string;
  note: string;
  credit: string;
  failed: string;
}

/**
 * A row of photos to try, for anyone without a film frame to hand. None of
 * them is one of the model's reference photos (data_pipeline/commons.py skips
 * them), so a sample is a fair test, not a lookup.
 */
export function Samples({ text, busy, onPick }: { text: SampleText; busy: boolean; onPick: (file: File) => void }) {
  const [failed, setFailed] = useState(false);

  const pick = async (slug: string) => {
    setFailed(false);
    try {
      const r = await fetch(`/samples/${slug}.jpg`);
      if (!r.ok) throw new Error(String(r.status));
      onPick(new File([await r.blob()], `${slug}.jpg`, { type: "image/jpeg" }));
    } catch {
      setFailed(true);
    }
  };

  return (
    <section aria-labelledby="samples-title" className="text-center">
      <h2 id="samples-title" className="font-display text-xl font-semibold italic">{text.title}</h2>
      <p className="mt-1 text-xs text-muted">{text.note}</p>
      <ul className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {samples.map((s) => (
          <li key={s.slug}>
            <button
              type="button"
              disabled={busy}
              onClick={() => pick(s.slug)}
              className="group block w-full text-left disabled:cursor-wait disabled:opacity-60"
            >
              {/* eslint-disable-next-line @next/next/no-img-element -- small static file */}
              <img src={`/samples/thumb/${s.slug}.jpg`} alt="" width={320} height={240} decoding="async"
                   className="aspect-[4/3] w-full bg-surface-2 object-cover transition duration-500 group-hover:opacity-90" />
              <span className="mt-2 block border-t border-line pt-2 font-display text-base font-semibold leading-snug group-hover:text-accent">
                {s.place}
                <span className="block font-sans text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">{s.city}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      {failed && <p role="alert" className="mt-2 text-xs text-danger">{text.failed}</p>}
      <p className="mt-2 text-[11px] leading-relaxed text-muted">
        {text.credit}{" "}
        {samples.map((s, i) => (
          <span key={s.slug}>
            <a href={s.source} target="_blank" rel="noopener noreferrer" className="underline hover:text-accent">
              {s.place}
            </a>{" "}
            {s.author}, {s.licence}{i < samples.length - 1 ? " · " : ""}
          </span>
        ))}
      </p>
    </section>
  );
}
