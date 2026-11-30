import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { AddSpotForm } from "@/components/AddSpotForm";
import en from "@/i18n/dictionaries/en.json";
import hi from "@/i18n/dictionaries/hi.json";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function reply(status: number) {
  return vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: "received" }), { status }));
}

function fill(values: Record<string, string>) {
  for (const [name, value] of Object.entries(values)) {
    const el = document.querySelector(`[name="${name}"]`) as HTMLInputElement;
    fireEvent.change(el, { target: { value } });
  }
}

describe("Add a spot", () => {
  it("sends the suggestion and thanks the visitor", async () => {
    const fetch = reply(201);
    vi.stubGlobal("fetch", fetch);
    render(<AddSpotForm text={en.add} />);
    fill({ production: "Kantaar", place: "Palolem Beach", city: "Goa", link: "https://example.org/x", note: " beach song " });
    fireEvent.submit(screen.getByRole("button", { name: en.add.send }));
    expect(await screen.findByText(en.add.thanks)).toBeTruthy();
    const [url, init] = fetch.mock.calls[0];
    expect(url).toMatch(/\/submit$/);
    expect(JSON.parse(init.body)).toEqual({
      production: "Kantaar", place: "Palolem Beach", city: "Goa",
      link: "https://example.org/x", note: "beach song", website: "",
    });
  });

  it("explains limits, bad fields and outages", async () => {
    render(<AddSpotForm text={en.add} />);
    fill({ production: "Kantaar", place: "Palolem Beach" });
    for (const [status, message] of [[429, en.add.tooFast], [422, en.add.invalid], [503, en.add.unavailable]] as const) {
      vi.stubGlobal("fetch", reply(status));
      fireEvent.submit(screen.getByRole("button", { name: en.add.send }));
      expect((await screen.findByRole("alert")).textContent).toBe(message);
    }
  });

  it("hides the bot decoy from people and keyboards", () => {
    render(<AddSpotForm text={en.add} />);
    const decoy = document.querySelector('[name="website"]') as HTMLInputElement;
    expect(decoy.tabIndex).toBe(-1);
    expect(decoy.closest('[aria-hidden="true"]')).toBeTruthy();
  });

  it("can start filled in (from a place page), in Hindi too", () => {
    render(<AddSpotForm text={hi.add} defaults={{ place: "Gateway of India", city: "Mumbai" }} />);
    expect((document.querySelector('[name="place"]') as HTMLInputElement).value).toBe("Gateway of India");
    expect((document.querySelector('[name="city"]') as HTMLSelectElement).value).toBe("Mumbai");
    expect(screen.getByRole("button", { name: hi.add.send })).toBeTruthy();
  });
});
