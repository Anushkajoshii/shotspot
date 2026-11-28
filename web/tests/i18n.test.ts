import { describe, expect, it } from "vitest";
import { pickLocale } from "@/i18n/config";
import en from "@/i18n/dictionaries/en.json";
import hi from "@/i18n/dictionaries/hi.json";

function keys(obj: object, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === "object" && !Array.isArray(v) ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe("languages", () => {
  it("picks Hindi for Hindi browsers and English otherwise", () => {
    expect(pickLocale("hi-IN,hi;q=0.9,en;q=0.8")).toBe("hi");
    expect(pickLocale("en-GB,en;q=0.9")).toBe("en");
    expect(pickLocale("fr-FR,fr;q=0.9")).toBe("en");
    expect(pickLocale("fr;q=0.9,hi;q=0.5")).toBe("hi");
    expect(pickLocale(null)).toBe("en");
    expect(pickLocale("hi;q=0")).toBe("en");
  });

  it("has every English text in Hindi too", () => {
    expect(keys(hi).sort()).toEqual(keys(en).sort());
    expect(hi.notKnown.tips).toHaveLength(en.notKnown.tips.length);
    expect(hi.privacy.points).toHaveLength(en.privacy.points.length);
  });
});
