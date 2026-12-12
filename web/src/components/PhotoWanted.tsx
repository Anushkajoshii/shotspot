import { ListLink } from "./ListLink";
import { fill } from "./ExploreParts";
import type { Dictionary } from "@/i18n/dictionaries";

/** On a thin spot's page: ask for a photo (build plan M15). */
export function PhotoWanted({ count, lang, dict }: { count: number; lang: string; dict: Dictionary }) {
  const t = dict.wanted;
  const body =
    count === 0
      ? t.bodyNone
      : fill(t.body, { count: count === 1 ? dict.work.photo : fill(dict.work.photos, { n: count }) });
  return (
    <aside aria-labelledby="wanted-title" className="border-l-[3px] border-accent bg-accent-soft px-5 py-4">
      <p className="kicker">{t.kicker}</p>
      <h2 id="wanted-title" className="mt-1 font-display text-xl font-semibold">{t.title}</h2>
      <p className="mt-1 text-sm">{body}</p>
      <p className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-[12px] font-semibold uppercase tracking-[0.12em]">
        <ListLink href={`/${lang}#find`} className="text-accent hover:text-accent-strong">{t.cta} →</ListLink>
        <ListLink href={`/${lang}/work`} className="text-muted hover:text-text">{t.more}</ListLink>
      </p>
    </aside>
  );
}
