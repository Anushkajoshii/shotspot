import { ListLink } from "@/components/ListLink";
import covers from "@/lib/covers.json";
import { fill } from "@/components/ExploreParts";
import { placePath } from "@/lib/explore";
import { pct, type ReleaseNumbers } from "@/lib/modelCard";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";

export type Cover = (typeof covers)[number];
const [cover, ...spread] = covers;

function Credit({ c, text }: { c: Cover; text: string }) {
  return (
    <a href={c.source} rel="noopener noreferrer" className="hover:text-text">
      {fill(text, { author: c.author, licence: c.licence })}
    </a>
  );
}

/** The cover photo, with its caption and credit under it. */
export function CoverPhoto({ lang, dict }: { lang: Locale; dict: Dictionary }) {
  return (
    <figure>
      <ListLink href={placePath(lang, cover.place_id, cover.place)} className="group block overflow-hidden bg-surface-2">
        {/* eslint-disable-next-line @next/next/no-img-element -- local, credited Commons photo */}
        <img
          src={`/covers/${cover.slug}.jpg`}
          alt={cover.place}
          width={cover.width}
          height={cover.height}
          fetchPriority="high"
          className="aspect-[3/2] w-full object-cover object-[50%_80%] transition duration-700 group-hover:scale-[1.02] lg:aspect-[4/5]"
        />
      </ListLink>
      <figcaption className="mt-2 flex flex-wrap justify-between gap-x-4 border-b border-line pb-2 text-xs text-muted">
        <span>
          <span className="kicker mr-2">{dict.cover.label}</span>
          <span className="font-display italic text-text">{fill(dict.cover.caption, { place: cover.place })}</span>
        </span>
        <Credit c={cover} text={dict.cover.photoBy} />
      </figcaption>
    </figure>
  );
}

/** "In this issue": a magazine spread of well-known spots, each a link to its page. */
export function InThisIssue({ lang, dict }: { lang: Locale; dict: Dictionary }) {
  const t = dict.issue;
  return (
    <section aria-labelledby="issue-title" className="rule-double mt-20">
      <p className="kicker">{t.kicker}</p>
      <h2 id="issue-title" className="mt-2 max-w-2xl font-display text-3xl font-semibold tracking-tight sm:text-4xl">{t.title}</h2>
      <ul className="mt-8 grid grid-cols-1 gap-x-6 gap-y-10 sm:grid-cols-2 lg:grid-cols-6">
        {spread.map((c, i) => (
          <li key={c.slug} className={i < 2 ? "lg:col-span-3" : "lg:col-span-2"}>
            <ListLink href={placePath(lang, c.place_id, c.place)} className="group block">
              <span className="block overflow-hidden bg-surface-2">
                {/* eslint-disable-next-line @next/next/no-img-element -- local, credited Commons photo */}
                <img src={`/covers/${c.slug}.jpg`} alt="" width={c.width} height={c.height} loading="lazy" decoding="async"
                     className={`w-full object-cover transition duration-700 group-hover:scale-[1.03] ${i < 2 ? "aspect-[3/2]" : "aspect-[4/3]"}`} />
              </span>
              <span className="mt-3 flex items-baseline gap-3">
                <span className="font-display text-sm text-accent">{String(i + 1).padStart(2, "0")}</span>
                <span className={`font-display font-semibold tracking-tight group-hover:text-accent ${i < 2 ? "text-2xl" : "text-xl"}`}>{c.place}</span>
              </span>
              <span className="mt-1 block pl-8 text-xs font-semibold uppercase tracking-[0.12em] text-muted group-hover:text-text">{t.see} →</span>
            </ListLink>
          </li>
        ))}
      </ul>
      <p className="mt-6 text-[11px] leading-relaxed text-muted">
        {t.credit}{" "}
        {spread.map((c, i) => (
          <span key={c.slug}>
            {i > 0 && " · "}
            {c.place} <Credit c={c} text="{author}, {licence}" />
          </span>
        ))}
      </p>
    </section>
  );
}

/** The release's test numbers as a pull-quote band; nothing when the API is away. */
export function NumbersBand({ lang, dict, release, places }: { lang: Locale; dict: Dictionary; release: ReleaseNumbers | null; places: number }) {
  if (!release) return null;
  const t = dict.numbers;
  const items = [
    [pct(release["recall@1"]), t.right],
    [pct(release.right_answers), t.answers],
    [pct(release.unknown_caught), t.unknown],
    [places.toLocaleString("en-IN"), t.places],
  ];
  return (
    <section aria-labelledby="numbers-title" className="mt-20 border-y border-text py-10">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <p className="kicker">{t.kicker}</p>
          <h2 id="numbers-title" className="mt-2 font-display text-3xl font-semibold italic leading-tight tracking-tight">{t.title}</h2>
          <ListLink href={`/${lang}/model`} className="mt-4 inline-block text-xs font-semibold uppercase tracking-[0.12em] text-accent hover:text-accent-strong">
            {t.more} →
          </ListLink>
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-8 lg:col-span-8 lg:grid-cols-4">
          {items.map(([value, label]) => (
            <div key={label} className="border-l border-line pl-4">
              <dt className="sr-only">{label}</dt>
              <dd className="font-display text-4xl font-semibold tracking-tight sm:text-5xl">{value}</dd>
              <dd className="mt-1 text-sm text-muted">{label}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
