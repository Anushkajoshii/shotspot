"use client";

import { useState } from "react";

export interface SceneText {
  title: string;
  play: string;
  note: string;
}

const YOUTUBE_ID = /^[A-Za-z0-9_-]{11}$/;

/**
 * The official trailer, through YouTube's own embed (ADR-011: link, don't
 * copy). Until it's tapped only a thumbnail shows, so YouTube's player isn't
 * loaded at all; then it plays from youtube-nocookie.com, YouTube's
 * privacy-enhanced mode.
 */
export function PlayTheScene({ youtubeId, title, text }: { youtubeId: string; title: string; text: SceneText }) {
  const [playing, setPlaying] = useState(false);
  if (!YOUTUBE_ID.test(youtubeId)) return null;
  return (
    <section aria-labelledby="scene-title" className="rounded-3xl border border-line bg-surface p-5 shadow-card sm:p-6">
      <h2 id="scene-title" className="font-semibold">{text.title}</h2>
      <div className="relative mt-3 aspect-video overflow-hidden rounded-2xl bg-black">
        {playing ? (
          <iframe
            src={`https://www.youtube-nocookie.com/embed/${youtubeId}?autoplay=1&rel=0`}
            title={`${title}: ${text.title}`}
            allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
            allowFullScreen
            referrerPolicy="strict-origin-when-cross-origin"
            sandbox="allow-scripts allow-same-origin allow-presentation allow-popups"
            className="h-full w-full"
          />
        ) : (
          <button type="button" onClick={() => setPlaying(true)} className="group h-full w-full" aria-label={`${text.play}: ${title}`}>
            {/* eslint-disable-next-line @next/next/no-img-element -- YouTube's own thumbnail for this video */}
            <img
              src={`https://i.ytimg.com/vi/${youtubeId}/hqdefault.jpg`}
              alt=""
              width={480}
              height={360}
              referrerPolicy="no-referrer"
              className="h-full w-full object-cover opacity-90 group-hover:opacity-100"
            />
            <span className="absolute inset-0 flex items-center justify-center">
              <span className="rounded-full bg-black/70 px-5 py-3 text-lg font-semibold text-white group-hover:bg-accent group-hover:text-accent-ink">
                ▶ {text.play}
              </span>
            </span>
          </button>
        )}
      </div>
      <p className="mt-2 text-xs text-muted">{text.note}</p>
    </section>
  );
}
