"use client";

import dynamic from "next/dynamic";

// The map library is large and needs the browser; load it only on the client.
export const TrailMapLazy = dynamic(() => import("./TrailMap").then((m) => m.TrailMap), {
  ssr: false,
  loading: () => <div className="h-72 animate-pulse rounded-3xl bg-surface-2 sm:h-96" />,
});
