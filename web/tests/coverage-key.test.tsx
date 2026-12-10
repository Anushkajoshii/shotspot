import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { CoverageKey } from "@/components/ExploreParts";
import en from "@/i18n/dictionaries/en.json";

describe("CoverageKey", () => {
  it("names each kind of pin with its count, and how many spots are known", () => {
    render(<CoverageKey counts={{ known: 67, some: 58, few: 66 }} text={en.explore.coverage} />);
    const key = screen.getByRole("region", { name: en.explore.coverage.title });
    expect(key.textContent).toContain("67 known spots of 191");
    expect(screen.getByText(en.explore.coverage.known).parentElement?.textContent).toContain("(67)");
    expect(screen.getByText(en.explore.coverage.few).parentElement?.textContent).toContain("(66)");
  });
});
