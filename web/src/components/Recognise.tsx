"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, recognise, type ErrorCode, type RecogniseResult } from "@/lib/api";
import { prepareImage } from "@/lib/image";
import { readPhotoLocation } from "@/lib/exif";
import type { Dictionary } from "@/i18n/dictionaries";
import { UploadPanel } from "./UploadPanel";
import { ResultView } from "./ResultView";
import { NotKnown } from "./NotKnown";
import { KeptNote } from "./KeptNote";
import { Samples } from "./Samples";

type State =
  | { kind: "idle" }
  | { kind: "working"; step: "preparing" | "searching"; preview: string }
  | { kind: "done"; result: RecogniseResult; preview: string }
  | { kind: "error"; code: ErrorCode; preview?: string };

export function Recognise({ dict }: { dict: Dictionary }) {
  const [state, setState] = useState<State>({ kind: "idle" });
  const [useLocation, setUseLocation] = useState(false);
  // Off by default and reset after each photo: consent is per photo.
  const [keep, setKeep] = useState(false);
  const [locationNote, setLocationNote] = useState<string | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  const previewRef = useRef<string | null>(null);

  // Free the local preview image when it's replaced or the page closes.
  useEffect(() => () => { if (previewRef.current) URL.revokeObjectURL(previewRef.current); }, []);

  const run = useCallback(
    async (file: File) => {
      if (previewRef.current) URL.revokeObjectURL(previewRef.current);
      const preview = URL.createObjectURL(file);
      previewRef.current = preview;
      setLocationNote(null);
      setState({ kind: "working", step: "preparing", preview });
      try {
        const coords = useLocation ? await readPhotoLocation(file) : null;
        if (useLocation && !coords) setLocationNote(dict.upload.noLocationInPhoto);
        let image: Blob;
        try {
          image = await prepareImage(file);
        } catch (e) {
          throw new ApiError(e instanceof Error && e.message === "image_too_large" ? "image_too_large" : "unsupported");
        }
        setState({ kind: "working", step: "searching", preview });
        const result = await recognise(image, coords, fetch, keep);
        setKeep(false);
        setState({ kind: "done", result, preview });
      } catch (e) {
        setState({ kind: "error", code: e instanceof ApiError ? e.code : "server", preview });
      }
    },
    [useLocation, keep, dict.upload.noLocationInPhoto],
  );

  useEffect(() => {
    if (state.kind === "done" || state.kind === "error") {
      resultRef.current?.focus({ preventScroll: true });
      resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [state.kind]);

  const reset = () => setState({ kind: "idle" });
  const busy = state.kind === "working";

  return (
    <div className="flex flex-col gap-8">
      <UploadPanel
        dict={dict}
        busy={busy}
        step={state.kind === "working" ? state.step : null}
        preview={state.kind === "working" ? state.preview : null}
        useLocation={useLocation}
        onUseLocationChange={setUseLocation}
        keep={keep}
        onKeepChange={setKeep}
        onFile={run}
      />

      {state.kind !== "done" && <Samples text={dict.samples} busy={busy} onPick={run} />}

      <div ref={resultRef} tabIndex={-1} aria-live="polite" className="scroll-mt-6 outline-none">
        {locationNote && state.kind !== "idle" && (
          <p className="mb-4 text-sm text-muted">{locationNote}</p>
        )}
        {state.kind === "done" && state.result.status === "match" && state.result.place && (
          <ResultView dict={dict} result={state.result} preview={state.preview} onReset={reset} />
        )}
        {state.kind === "done" && state.result.status === "not_known" && (
          <NotKnown dict={dict} preview={state.preview} onReset={reset} />
        )}
        {state.kind === "done" && state.result.kept && (
          <KeptNote key={state.result.upload_id} uploadId={state.result.upload_id} text={dict.kept} />
        )}
        {state.kind === "error" && (
          <div role="alert" className="rounded-2xl border border-danger/30 bg-danger/10 p-5 text-sm">
            <p className="font-medium text-danger">{dict.errors[state.code]}</p>
            <button onClick={reset} className="mt-3 font-medium text-accent hover:text-accent-strong">
              {dict.result.tryAnother} →
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
