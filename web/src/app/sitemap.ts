import type { MetadataRoute } from "next";
import { locales } from "@/i18n/config";
import { SITE_URL } from "@/lib/site";

/** Pages that exist in every language. Explore pages will be added as they ship. */
const PAGES = [
  { path: "", changeFrequency: "daily", priority: 1 },
  { path: "/privacy", changeFrequency: "yearly", priority: 0.3 },
] as const;

/** /sitemap.xml: every page in English and Hindi, each pointing at the other. */
export default function sitemap(): MetadataRoute.Sitemap {
  return PAGES.flatMap(({ path, changeFrequency, priority }) =>
    locales.map((lang) => ({
      url: `${SITE_URL}/${lang}${path}`,
      changeFrequency,
      priority,
      alternates: { languages: Object.fromEntries(locales.map((l) => [l, `${SITE_URL}/${l}${path}`])) },
    })),
  );
}
