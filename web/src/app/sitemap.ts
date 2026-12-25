import type { MetadataRoute } from "next";
import { cityPath, placePath, sortCities, titlePath } from "@/lib/explore";
import { SITE_URL } from "@/lib/site";
import { getCities, listAll } from "@/lib/supabase";

/** Rebuild the sitemap at most once an hour. */
export const revalidate = 3600;

type Entry = { path: string; changeFrequency: "daily" | "weekly" | "monthly" | "yearly"; priority: number };

/** Path without the language, e.g. "/place/12-gateway-of-india". */
const strip = (localized: string) => localized.replace(/^\/en/, "");

/**
 * /sitemap.xml: every page.
 * Explore, city, place and title pages come from the database; if it can't be
 * reached, the fixed pages are still listed.
 */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const [cities, places, titles] = await Promise.all([
    getCities(),
    listAll<{ id: number; name: string }>("places", "id,name"),
    listAll<{ id: number; title: string }>("productions", "id,title"),
  ]);
  const pages: Entry[] = [
    { path: "", changeFrequency: "daily", priority: 1 },
    { path: "/map", changeFrequency: "weekly", priority: 0.9 },
    { path: "/explore", changeFrequency: "weekly", priority: 0.8 },
    { path: "/near", changeFrequency: "weekly", priority: 0.7 },
    { path: "/camera", changeFrequency: "yearly", priority: 0.4 },
    { path: "/add", changeFrequency: "yearly", priority: 0.4 },
    { path: "/model", changeFrequency: "weekly", priority: 0.5 },
    { path: "/work", changeFrequency: "weekly", priority: 0.5 },
    { path: "/guess", changeFrequency: "weekly", priority: 0.6 },
    { path: "/trips", changeFrequency: "weekly", priority: 0.6 },
    { path: "/privacy", changeFrequency: "yearly", priority: 0.3 },
    { path: "/terms", changeFrequency: "yearly", priority: 0.3 },
    ...sortCities(cities ?? []).map((c) => ({ path: strip(cityPath("en", c.city)), changeFrequency: "weekly" as const, priority: 0.7 })),
    ...places.map((p) => ({ path: strip(placePath("en", p.id, p.name)), changeFrequency: "monthly" as const, priority: 0.6 })),
    ...titles.map((t) => ({ path: strip(titlePath("en", t.id, t.title)), changeFrequency: "monthly" as const, priority: 0.5 })),
  ];
  return pages.map(({ path, changeFrequency, priority }) => ({ url: `${SITE_URL}/en${path}`, changeFrequency, priority }));
}
