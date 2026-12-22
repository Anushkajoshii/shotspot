"use client";

import type { Dictionary } from "@/i18n/dictionaries";

export function NotKnown({ dict, preview, onReset }: { dict: Dictionary; preview: string; onReset: () => void }) {
  return (
    <article className="grid grid-cols-1 gap-6 rounded-3xl border border-line bg-surface p-5 shadow-card sm:grid-cols-[200px_1fr] sm:p-8">
      {/* eslint-disable-next-line @next/next/no-img-element -- local blob preview */}
      <img src={preview} alt="" className="aspect-square w-full rounded-2xl object-cover opacity-70 sm:w-[200px]" />
      <div>
        <h2 className="font-display text-2xl font-semibold">{dict.notKnown.title}</h2>
        <p className="mt-2 text-muted">{dict.notKnown.body}</p>
        <h3 className="mt-5 text-sm font-semibold">{dict.notKnown.tipsTitle}</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted">
          {dict.notKnown.tips.map((t) => <li key={t}>{t}</li>)}
        </ul>
        <button onClick={onReset} className="mt-6 rounded-xl bg-accent px-5 py-3 font-semibold text-accent-ink hover:bg-accent-strong">
          {dict.result.tryAnother}
        </button>
      </div>
    </article>
  );
}
