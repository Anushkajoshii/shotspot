import type { Dictionary } from "@/i18n/dictionaries";
import { PIN, type Coverage } from "@/lib/explore";
import { fill } from "@/lib/fill";

/**
 * The key to a city map's pins: how well photo search knows each spot, and
 * how many it knows well. Shown only when the city's places have been counted.
 */
export function CoverageKey({ counts, text }: {
  counts: Record<Coverage, number>;
  text: Dictionary["explore"]["coverage"];
}) {
  const total = counts.known + counts.some + counts.few;
  return (
    <section aria-label={text.title} className="mt-3 border-y border-line py-4 text-sm">
      <p className="font-semibold">
        {text.title} · <span className="font-normal text-muted">{fill(text.count, { n: counts.known, total })}</span>
      </p>
      <ul className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3">
        {(["known", "some", "few"] as const).map((c) => (
          <li key={c} className="flex items-start gap-2">
            <span aria-hidden className={`mt-0.5 h-4 w-4 shrink-0 rounded-full shadow-md ${PIN[c]}`} />
            <span>
              <span className="font-medium">{text[c]}</span> ({counts[c]})
              <span className="block text-muted">{text[`${c}Help`]}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
