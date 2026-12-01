"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState, type ComponentProps } from "react";

// The map library is large (about 1 MB) and needs the browser: client only.
const TrailMap = dynamic(() => import("./TrailMap").then((m) => m.TrailMap), {
  ssr: false,
  loading: () => <div className="h-72 animate-pulse rounded-3xl bg-surface-2 sm:h-96" />,
});

type Props = ComponentProps<typeof TrailMap> & {
  /**
   * "visible": load when the map is about to scroll into view (pages where the
   * map is the point: a city, Near me). "tap": show a light placeholder and
   * load only when asked, so a place or title page isn't held up on a phone.
   */
  load?: "visible" | "tap";
  /** Button text for load="tap". */
  showLabel?: string;
};

export function TrailMapLazy({ load = "visible", showLabel = "Show map", ...props }: Props) {
  const box = useRef<HTMLDivElement>(null);
  // Always start unloaded, on the server and in the browser alike, so the
  // first render matches exactly (no React hydration mismatch).
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (ready || load !== "visible") return;
    if (typeof IntersectionObserver === "undefined") {
      const t = setTimeout(() => setReady(true), 0);
      return () => clearTimeout(t);
    }
    if (!box.current) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setReady(true);
          io.disconnect();
        }
      },
      { rootMargin: "200px" },
    );
    io.observe(box.current);
    return () => io.disconnect();
  }, [ready, load]);

  if (ready) return <TrailMap {...props} />;
  return (
    <div
      ref={box}
      className="flex h-72 items-center justify-center rounded-3xl border border-line bg-surface-2 sm:h-96"
      role={load === "tap" ? undefined : "img"}
      aria-label={load === "tap" ? undefined : props.label}
    >
      {load === "tap" && (
        <button
          type="button"
          onClick={() => setReady(true)}
          className="rounded-xl border border-line bg-surface px-5 py-3 font-medium shadow-card hover:border-accent"
        >
          🗺 {showLabel}
        </button>
      )}
    </div>
  );
}
