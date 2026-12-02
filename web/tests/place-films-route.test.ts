import { describe, expect, it, vi } from "vitest";

const getPlaceByQid = vi.fn();
vi.mock("@/lib/supabase", () => ({
  isQid: (x: string) => /^Q[1-9]\d{0,11}$/.test(x),
  getPlaceByQid: (q: string) => getPlaceByQid(q),
}));

import { GET } from "@/app/api/place-films/route";

const call = (qid: string) => GET(new Request(`https://x.test/api/place-films?qid=${encodeURIComponent(qid)}`));

describe("GET /api/place-films", () => {
  it("only accepts a Wikidata ID", async () => {
    for (const bad of ["", "Q0", "864862", "Q1;drop", "Q1&select=*"]) {
      expect((await call(bad)).status).toBe(400);
    }
    expect(getPlaceByQid).not.toHaveBeenCalled();
  });

  it("returns only the public fields of each title", async () => {
    getPlaceByQid.mockResolvedValueOnce({
      id: 360, name: "Gateway of India",
      productions: [{ id: 7, title: "Don", type: "film", year: 1978, poster_url: "x", scene_note: "long" }],
    });
    const res = await call("Q864862");
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({
      place_id: 360, name: "Gateway of India", productions: [{ id: 7, title: "Don", type: "film", year: 1978 }],
    });
  });

  it("says not found for a place that isn't in the database", async () => {
    getPlaceByQid.mockResolvedValueOnce(null);
    expect((await call("Q42")).status).toBe(404);
  });
});
