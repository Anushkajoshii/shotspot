"use client";

import { useEffect, useRef, useState } from "react";
import type { Dictionary } from "@/i18n/dictionaries";

interface Props {
  dict: Dictionary;
  busy: boolean;
  step: "preparing" | "searching" | null;
  preview: string | null;
  useLocation: boolean;
  onUseLocationChange: (v: boolean) => void;
  keep: boolean;
  onKeepChange: (v: boolean) => void;
  onFile: (file: File) => void;
}

const ACCEPT = "image/jpeg,image/png,image/webp,image/heic,image/heif";

/** After this long, say the free server may be waking up. */
export const SLOW_MS = 12_000;

export function UploadPanel({ dict, busy, step, preview, useLocation, onUseLocationChange, keep, onKeepChange, onFile }: Props) {
  const [dragging, setDragging] = useState(false);
  // The preview of the search that has been slow (each search has its own preview URL).
  const [slowFor, setSlowFor] = useState<string | null>(null);
  const slow = step === "searching" && preview !== null && slowFor === preview;
  const fileInput = useRef<HTMLInputElement>(null);
  const cameraInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (step !== "searching" || !preview) return;
    const timer = setTimeout(() => setSlowFor(preview), SLOW_MS);
    return () => clearTimeout(timer);
  }, [step, preview]);

  // Paste a screenshot from anywhere on the page.
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      if (busy) return;
      const file = Array.from(e.clipboardData?.files ?? []).find((f) => f.type.startsWith("image/"));
      if (file) {
        e.preventDefault();
        onFile(file);
      }
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [busy, onFile]);

  const pick = (files: FileList | null) => {
    const file = files?.[0];
    if (file) onFile(file);
  };

  return (
    <section
      aria-busy={busy}
      onDragOver={(e) => { e.preventDefault(); if (!busy) setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => { e.preventDefault(); setDragging(false); if (!busy) pick(e.dataTransfer.files); }}
      className={`relative overflow-hidden border bg-surface p-6 transition-colors sm:p-10 ${
        dragging ? "border-accent bg-accent-soft outline-2 outline-dashed outline-offset-4 outline-accent" : "border-text/80"
      }`}
    >
      {busy && preview ? (
        <div className="flex flex-col items-center gap-4 py-4 text-center">
          <div className="scanline relative h-48 w-full max-w-sm overflow-hidden rounded-2xl bg-surface-2">
            {/* eslint-disable-next-line @next/next/no-img-element -- local blob preview */}
            <img src={preview} alt="" className="h-full w-full object-cover opacity-80" />
          </div>
          <p className="text-sm font-medium" role="status">
            {step === "preparing" ? dict.upload.preparing : slow ? dict.upload.slow : dict.upload.searching}
          </p>
        </div>
      ) : (
        <div className="flex flex-col items-center gap-5 py-6 text-center">
          <div className="grid h-14 w-14 place-items-center rounded-full border border-accent text-accent">
            <svg viewBox="0 0 24 24" className="h-7 w-7" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <path d="M4 16.5V18a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-1.5M12 4v11m0-11 4 4m-4-4L8 8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
          <div>
            <p className="font-display text-2xl font-semibold tracking-tight">{dict.upload.drop}</p>
            <p className="mt-1 text-sm text-muted">{dict.upload.formats}</p>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => fileInput.current?.click()}
              className="bg-accent px-6 py-3.5 text-sm font-semibold uppercase tracking-[0.12em] text-accent-ink transition hover:bg-accent-strong"
            >
              {dict.upload.browse}
            </button>
            <button
              type="button"
              onClick={() => cameraInput.current?.click()}
              className="border border-text px-6 py-3.5 text-sm font-semibold uppercase tracking-[0.12em] hover:bg-surface-2 sm:hidden"
            >
              {dict.upload.camera}
            </button>
          </div>
          <p className="hidden text-xs text-muted sm:block">{dict.upload.paste}</p>
          <label className="flex max-w-md cursor-pointer items-start gap-3 border-t border-line px-1 pt-3 text-left text-sm">
            <input
              type="checkbox"
              checked={useLocation}
              onChange={(e) => onUseLocationChange(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[var(--accent)]"
            />
            <span>
              <span className="font-medium">{dict.upload.useLocation}</span>
              <span className="block text-muted">{dict.upload.useLocationHelp}</span>
            </span>
          </label>
          <label className="flex max-w-md cursor-pointer items-start gap-3 border-t border-line px-1 pt-3 text-left text-sm">
            <input
              type="checkbox"
              checked={keep}
              onChange={(e) => onKeepChange(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[var(--accent)]"
            />
            <span>
              <span className="font-medium">{dict.upload.keep}</span>
              <span className="block text-muted">{dict.upload.keepHelp}</span>
            </span>
          </label>
        </div>
      )}
      <input ref={fileInput} type="file" accept={ACCEPT} className="sr-only" tabIndex={-1} aria-label={dict.upload.browse}
             onChange={(e) => { pick(e.target.files); e.target.value = ""; }} />
      <input ref={cameraInput} type="file" accept="image/*" capture="environment" className="sr-only" tabIndex={-1} aria-label={dict.upload.camera}
             onChange={(e) => { pick(e.target.files); e.target.value = ""; }} />
    </section>
  );
}
