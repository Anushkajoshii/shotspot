import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? files(p) : p.endsWith(".tsx") ? [p] : [];
  });
}

describe("phone layout", () => {
  it("every responsive grid names its phone columns", () => {
    // Without grid-cols-N, a grid's single phone column grows to its longest
    // unbroken line, and the whole page becomes wider than the screen.
    const bad = files("src").flatMap((f) =>
      [...readFileSync(f, "utf8").matchAll(/className="([^"]*)"/g)]
        .map((m) => m[1].split(/\s+/))
        .filter((c) => c.includes("grid") && c.some((x) => /^(sm|md|lg):grid-cols-/.test(x)) && !c.some((x) => x.startsWith("grid-cols-")))
        .map((c) => `${f}: ${c.join(" ")}`),
    );
    expect(bad).toEqual([]);
  });
});
