import { describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
import { existsSync } from "node:fs";
import { render, screen } from "@testing-library/react";
import covers from "@/lib/covers.json";
import en from "@/i18n/dictionaries/en.json";
import { CoverPhoto, InThisIssue, NumbersBand } from "@/components/Magazine";

const OPEN = new Set(["CC0", "Public domain", "CC BY 2.0", "CC BY 3.0", "CC BY 4.0", "CC BY-SA 2.0", "CC BY-SA 3.0", "CC BY-SA 4.0"]);

describe("magazine home page", () => {
  it("only shows openly licensed, credited photos that are in the repo", () => {
    for (const c of covers) {
      expect(OPEN.has(c.licence), c.slug).toBe(true);
      expect(c.author.length).toBeGreaterThan(0);
      expect(c.source).toMatch(/^https:\/\/commons\.wikimedia\.org\/wiki\/File:/);
      expect(existsSync(`public/covers/${c.slug}.jpg`), c.slug).toBe(true);
    }
  });

  it("credits the cover and links it to its spot", () => {
    render(<CoverPhoto lang="en" dict={en} />);
    expect(screen.getByRole("img", { name: covers[0].place }).closest("a")?.getAttribute("href")).toMatch(
      new RegExp(`^/en/place/${covers[0].place_id}-`),
    );
    expect(screen.getByText(new RegExp(covers[0].author)).getAttribute("href")).toBe(covers[0].source);
  });

  it("links every spot in the spread to its page, and credits each photo", () => {
    render(<InThisIssue lang="en" dict={en} />);
    for (const c of covers.slice(1)) {
      expect(screen.getByRole("link", { name: new RegExp(c.place) }).getAttribute("href")).toMatch(
        new RegExp(`^/en/place/${c.place_id}-`),
      );
      expect(screen.getByRole("link", { name: `${c.author}, ${c.licence}` }).getAttribute("href")).toBe(c.source);
    }
  });

  it("shows the release's numbers, and nothing when the API is away", () => {
    const { container, rerender } = render(
      <NumbersBand lang="en" dict={en} release={{ "recall@1": 0.913, right_answers: 0.939, unknown_caught: 0.989 }} places={231} />,
    );
    expect(screen.getByText("91.3%")).toBeTruthy();
    expect(screen.getByText("231")).toBeTruthy();
    rerender(<NumbersBand lang="en" dict={en} release={null} places={0} />);
    expect(container.innerHTML).toBe("");
  });
});
