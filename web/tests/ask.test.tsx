import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { AskBox } from "@/components/AskBox";
import { WAKE_NOTE_MS, WAKE_TIMEOUT_MS } from "@/lib/waking";
import en from "@/i18n/dictionaries/en.json";

const ROW = {
  production_id: 7, title: "Squid Game", type: "series", year: 2021, place_id: 3,
  place_name: "Seoul", city: "Seoul", country: "South Korea", precision: "city",
  scene_note: null, person_name: null,
};

function answer(status: number, body: unknown) {
  return vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function ask(question: string) {
  fireEvent.change(screen.getByRole("textbox"), { target: { value: question } });
  fireEvent.click(screen.getByRole("button", { name: en.ask.button }));
}

describe("Ask ShotSpot", () => {
  it("lists the spots the database returned, linking to their pages", async () => {
    const fetch = answer(200, { status: "answered", results: [ROW] });
    vi.stubGlobal("fetch", fetch);
    render(<AskBox text={en.ask} lang="en" />);
    ask("Where was Squid Game shot?");
    const title = await screen.findByRole("link", { name: "Squid Game (2021)" });
    expect(title.getAttribute("href")).toBe("/en/title/7-squid-game");
    expect(screen.getByRole("link", { name: "Seoul, South Korea" }).getAttribute("href")).toBe("/en/place/3-seoul");
    expect(screen.getByText(en.ask.fromDatabase)).toBeTruthy();
    const [url, init] = fetch.mock.calls[0];
    expect(url).toMatch(/\/ask$/);
    expect(JSON.parse(init.body)).toEqual({ question: "Where was Squid Game shot?" });
  });

  it("says when it isn't in ShotSpot yet", async () => {
    vi.stubGlobal("fetch", answer(200, { status: "not_in_shotspot", results: [] }));
    render(<AskBox text={en.ask} lang="en" />);
    ask("Where was Unknown Film shot?");
    expect(await screen.findByText(en.ask.notFound)).toBeTruthy();
  });

  it("explains rate limits and outages", async () => {
    vi.stubGlobal("fetch", answer(429, { error: "too_many_requests" }));
    render(<AskBox text={en.ask} lang="en" />);
    ask("Where was it shot?");
    expect(await screen.findByText(en.ask.tooFast)).toBeTruthy();
    vi.stubGlobal("fetch", answer(503, { error: "ask_unavailable" }));
    ask("Where was it shot again?");
    expect(await screen.findByText(en.ask.unavailable)).toBeTruthy();
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    ask("Where was it shot now?");
    expect(await screen.findByText(en.ask.unavailable)).toBeTruthy();
  });

  it("says so when the question isn't about filming", async () => {
    vi.stubGlobal("fetch", answer(200, { status: "off_topic", results: [] }));
    render(<AskBox text={en.ask} lang="en" />);
    ask("best pizza in Mumbai");
    expect(await screen.findByText(en.ask.offTopic)).toBeTruthy();
  });

  it("says when the answer is from somewhere other than the place asked about", async () => {
    vi.stubGlobal("fetch", answer(200, { status: "answered", results: [ROW], widened: true }));
    render(<AskBox text={en.ask} lang="en" />);
    ask("Goa beaches in Squid Game");
    expect(await screen.findByText(en.ask.widened)).toBeTruthy();
  });

  it("waits for a sleeping server and says so", async () => {
    vi.useFakeTimers();
    try {
      const signals: number[] = [];
      vi.spyOn(AbortSignal, "timeout").mockImplementation((ms) => {
        signals.push(ms);
        return new AbortController().signal;
      });
      vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
      render(<AskBox text={en.ask} lang="en" />);
      ask("Where was Squid Game shot?");
      expect(screen.queryByText(en.ask.waking)).toBeNull();
      await act(() => vi.advanceTimersByTimeAsync(WAKE_NOTE_MS + 10));
      expect(screen.getByText(en.ask.waking)).toBeTruthy();
      expect(signals).toEqual([WAKE_TIMEOUT_MS]);
    } finally {
      vi.useRealTimers();
      vi.restoreAllMocks();
    }
  });

  it("doesn't send an empty question", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    render(<AskBox text={en.ask} lang="en" />);
    ask("  ");
    expect(screen.getByText(en.ask.tooShort)).toBeTruthy();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("example questions ask straight away", async () => {
    const fetch = answer(200, { status: "answered", results: [ROW] });
    vi.stubGlobal("fetch", fetch);
    render(<AskBox text={en.ask} lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: en.ask.examples[0] }));
    expect((await screen.findByRole("link", { name: "Squid Game (2021)" })).getAttribute("href")).toBe(
      "/en/title/7-squid-game",
    );
    expect(JSON.parse(fetch.mock.calls[0][1].body).question).toBe(en.ask.examples[0]);
  });
});
