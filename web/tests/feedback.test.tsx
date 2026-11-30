import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { FeedbackButtons } from "@/components/FeedbackButtons";
import { sendFeedback } from "@/lib/api";
import en from "@/i18n/dictionaries/en.json";
import hi from "@/i18n/dictionaries/hi.json";

const ID = "3f2b8c1e-0000-4000-8000-000000000001";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("feedback buttons", () => {
  it("sends a thumbs up once and says thanks", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetch);
    render(<FeedbackButtons uploadId={ID} text={en.feedback} />);
    fireEvent.click(screen.getByRole("button", { name: /Yes/ }));
    expect(await screen.findByText(en.feedback.thanks)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /No/ })).toBeNull(); // one answer per result
    const [url, init] = fetch.mock.calls[0];
    expect(url).toMatch(/\/feedback$/);
    expect(JSON.parse(init.body)).toEqual({ upload_id: ID, correct: true });
  });

  it("a thumbs down is sent as correct: false, in Hindi too", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetch);
    render(<FeedbackButtons uploadId={ID} text={hi.feedback} />);
    fireEvent.click(screen.getByRole("button", { name: new RegExp(hi.feedback.no) }));
    expect(await screen.findByText(hi.feedback.thanks)).toBeTruthy();
    expect(JSON.parse(fetch.mock.calls[0][1].body).correct).toBe(false);
  });

  it("a failure is shown gently and the buttons stay", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 404 })));
    render(<FeedbackButtons uploadId={ID} text={en.feedback} />);
    fireEvent.click(screen.getByRole("button", { name: /No/ }));
    expect(await screen.findByText(en.feedback.failed)).toBeTruthy();
    expect(screen.getByRole("button", { name: /Yes/ })).toBeTruthy();
  });

  it("sendFeedback never throws", async () => {
    expect(await sendFeedback(ID, true, vi.fn().mockRejectedValue(new TypeError("offline")))).toBe(false);
  });
});
