import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { NotKnown } from "@/components/NotKnown";
import en from "@/i18n/dictionaries/en.json";

describe("not a known spot", () => {
  it("explains, gives tips and lets you try again", () => {
    const onReset = vi.fn();
    render(<NotKnown dict={en} preview="blob:x" onReset={onReset} />);
    expect(screen.getByRole("heading", { name: "Not a known spot" })).toBeTruthy();
    expect(screen.getAllByRole("listitem")).toHaveLength(en.notKnown.tips.length);
    fireEvent.click(screen.getByRole("button", { name: en.result.tryAnother }));
    expect(onReset).toHaveBeenCalled();
  });
});

describe("the header", () => {
  it("links to Ask from every page", async () => {
    const { Header } = await import("@/components/Header");
    const { render, screen } = await import("@testing-library/react");
    const en = (await import("@/i18n/dictionaries/en.json")).default;
    render(<Header lang="en" dict={en} />);
    expect(screen.getByRole("link", { name: "Ask" }).getAttribute("href")).toBe("/en/explore#ask");
  });
});
