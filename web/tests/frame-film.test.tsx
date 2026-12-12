import { describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen } from "@testing-library/react";
import en from "@/i18n/dictionaries/en.json";
import { FrameFilmNote } from "@/components/FrameFilmNote";
import { sendFrameFilm } from "@/lib/api";

describe("which film is this frame from", () => {
  it("sends the title with the search's id and says a person checks it", async () => {
    const fetchImpl = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchImpl);
    render(<FrameFilmNote uploadId="u-1" text={en.frameFilm} />);
    const button = screen.getByRole("button", { name: en.frameFilm.send });
    expect(button.hasAttribute("disabled")).toBe(true);
    fireEvent.change(screen.getByLabelText(en.frameFilm.label), { target: { value: "  Dil Chahta Hai " } });
    await act(async () => fireEvent.click(button));
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/frame-film$/);
    expect(JSON.parse(init.body as string)).toEqual({ upload_id: "u-1", title: "Dil Chahta Hai" });
    expect(screen.getByRole("status").textContent).toBe(en.frameFilm.thanks);
    vi.unstubAllGlobals();
  });

  it("caps the title at 200 characters", async () => {
    const fetchImpl = vi.fn(async () => new Response(null, { status: 204 }));
    await sendFrameFilm("u", "x".repeat(500), fetchImpl as unknown as typeof fetch);
    const body = JSON.parse((fetchImpl.mock.calls[0] as unknown as [string, RequestInit])[1].body as string);
    expect(body.title).toHaveLength(200);
  });
});
