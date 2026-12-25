import type { ReactNode } from "react";
import { Header } from "./Header";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

/** A full-screen page: the header, then a map that fills the rest. Always the night edition. */
export function MapFrame({ lang, dict, path, children }: { lang: Locale; dict: Dictionary; path: string; children: ReactNode }) {
  return (
    <div className="night flex h-dvh min-h-[34rem] flex-col bg-bg text-text">
      <Header lang={lang} dict={dict} path={path} />
      <main className="relative flex min-h-0 flex-1 flex-col">{children}</main>
    </div>
  );
}
