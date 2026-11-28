import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "ShotSpot",
    short_name: "ShotSpot",
    description: "Find where any film, series or music video scene was shot.",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#0d0c10",
    theme_color: "#0d0c10",
    categories: ["entertainment", "travel"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
