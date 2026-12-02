import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { ResultView } from "@/components/ResultView";
import en from "@/i18n/dictionaries/en.json";
import type { RecogniseResult } from "@/lib/api";

vi.mock("next/navigation", () => ({ usePathname: () => "/en", useRouter: () => ({ push: vi.fn() }) }));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const result: RecogniseResult = {
  status: "match",
  upload_id: "u1",
  model_version: "m",
  place: {
    key: "Q864862", name: "Gateway of India", city: "Mumbai", country: "India",
    lat: 18.92, lon: 72.83, precision: "spot", wikidata_qid: "Q864862", photo: null,
  },
  confidence: 0.99,
  alternatives: [],
  productions: [],
  productions_total: 0,
  used_gps: false,
  latency_ms: 80,
} as unknown as RecogniseResult;

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("a recognised place", () => {
  it("lists films from the live database, linked to their pages", async () => {
    const films = Array.from({ length: 10 }, (_, i) => ({ id: i + 1, title: `Film ${i + 1}`, type: "film", year: 1978 }));
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ place_id: 360, productions: films }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<ResultView dict={en} result={result} preview="blob:x" onReset={() => {}} />);

    const first = await screen.findByRole("link", { name: /Film 1\b/ });
    expect(first.getAttribute("href")).toBe("/en/title/1-film-1");
    expect(fetchMock).toHaveBeenCalledWith("/api/place-films?qid=Q864862", expect.anything());
    expect(screen.queryByText(en.result.noProductions)).toBeNull();
    const more = screen.getByRole("link", { name: /and 2 more · All about Gateway of India/ });
    expect(more.getAttribute("href")).toBe("/en/place/360-gateway-of-india");
  });

  it("falls back to the model's own list when the database can't be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    render(<ResultView dict={en} result={result} preview="blob:x" onReset={() => {}} />);
    await waitFor(() => expect(screen.getByText(en.result.noProductions)).toBeTruthy());
  });
});
