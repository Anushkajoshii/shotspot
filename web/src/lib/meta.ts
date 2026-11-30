import type { Metadata } from "next";
import { locales, type Locale } from "@/i18n/config";

/**
 * Title, description and language links for a page that exists in every
 * language at /<lang><path>.
 */
export function pageMeta(lang: Locale, path: string, title: string, description: string): Metadata {
  return {
    title,
    description,
    alternates: {
      canonical: `/${lang}${path}`,
      languages: Object.fromEntries(locales.map((l) => [l, `/${l}${path}`])),
    },
    openGraph: { title, description, url: `/${lang}${path}` },
    twitter: { title, description },
  };
}
