import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";
import { PhotoWanted } from "@/components/PhotoWanted";

describe("photo wanted", () => {
  it("says how many photos the model has seen, and where to help", () => {
    render(<PhotoWanted count={3} lang="en" dict={en} />);
    expect(screen.getByText(/seen only 3 photos of this spot/)).toBeTruthy();
    expect(screen.getByRole("link", { name: /Search a photo/ }).getAttribute("href")).toBe("/en#find");
    expect(screen.getByRole("link", { name: en.wanted.more }).getAttribute("href")).toBe("/en/work");
  });

  it("has its own words for a spot with no photos and for one photo", () => {
    const { rerender } = render(<PhotoWanted count={0} lang="en" dict={en} />);
    expect(screen.getByText(en.wanted.bodyNone)).toBeTruthy();
    rerender(<PhotoWanted count={1} lang="en" dict={en} />);
    expect(screen.getByText(/seen only 1 photo of this spot/)).toBeTruthy();
  });
});
