import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";

// next/link is replaced so we can see the prefetch setting it receives.
const seen: Array<boolean | null | undefined> = [];
vi.mock("next/link", () => ({
  useLinkStatus: () => ({ pending: false }),
  default: (props: { prefetch?: boolean | null; children?: unknown }) => {
    seen.push(props.prefetch);
    return null;
  },
}));

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? files(p) : p.endsWith(".tsx") ? [p] : [];
  });
}

describe("link pre-loading", () => {
  it("ListLink never pre-loads", async () => {
    const { render } = await import("@testing-library/react");
    const { ListLink } = await import("@/components/ListLink");
    render(<ListLink href="/en/star/1">x</ListLink>);
    expect(seen.at(-1)).toBe(false);
  });

  it("only the header, footer and back links use plain next/link", () => {
    // Every other link sits in a list and must use ListLink, or one page visit
    // would build dozens of pages in the background.
    const allowed: Record<string, number> = {
      "src/components/Header.tsx": 5,
      "src/components/Footer.tsx": 7,
      "src/components/ExploreParts.tsx": 1, // the back link
      "src/components/ListLink.tsx": 1,
      "src/components/AccountLink.tsx": 1, // prefetch={false} set directly
      "src/app/[lang]/not-found.tsx": 1,
    };
    const found: Record<string, number> = {};
    for (const f of files("src")) {
      const n = (readFileSync(f, "utf8").match(/<Link[\s>]/g) ?? []).length;
      if (n) found[f] = n;
    }
    expect(found).toEqual(allowed);
  });
});
