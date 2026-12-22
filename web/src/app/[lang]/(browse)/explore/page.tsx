import { notFound, redirect } from "next/navigation";
import { isLocale } from "@/i18n/config";
import { cityPath, HOME_CITY } from "@/lib/explore";

/** ShotSpot knows Mumbai only (ADR-024), so Explore is Mumbai. */
export default async function Explore({ params }: PageProps<"/[lang]/explore">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  redirect(cityPath(lang, HOME_CITY));
}
