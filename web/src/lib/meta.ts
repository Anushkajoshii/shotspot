import type { Metadata } from "next";
import type { Locale } from "@/i18n/config";

/** Title, description and canonical link for a page at /<lang><path>. */
export function pageMeta(lang: Locale, path: string, title: string, description: string): Metadata {
  return {
    title,
    description,
    alternates: { canonical: `/${lang}${path}` },
    openGraph: { title, description, url: `/${lang}${path}` },
    twitter: { title, description },
  };
}
