import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanRelease, getModelCard, pct } from "@/lib/modelCard";

vi.mock("server-only", () => ({}));

afterEach(() => vi.unstubAllGlobals());

describe("model card", () => {
  it("keeps only the known numbers from the API", () => {
    const r = cleanRelease({ "recall@1": 0.913, right_answers: "93%", test_photos: 276, extra: 1 });
    expect(r).toEqual(expect.objectContaining({ "recall@1": 0.913, test_photos: 276, right_answers: undefined }));
    expect(r).not.toHaveProperty("extra");
    expect(cleanRelease({ protocol: "no numbers" })).toBeNull();
    expect(cleanRelease(null)).toBeNull();
  });

  it("formats shares as percentages", () => {
    expect(pct(0.9130434)).toBe("91.3%");
    expect(pct(undefined)).toBe("–");
  });

  it("is null when the model server can't be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("down")));
    expect(await getModelCard()).toBeNull();
  });

  it("joins the live model with its release numbers", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ model_version: "v9", photos_indexed: 4052, places_indexed: 231, evaluation: { "recall@1": 0.9 } }),
        ),
      ),
    );
    const card = await getModelCard();
    expect(card).toEqual(expect.objectContaining({ version: "v9", photos: 4052, places: 231, live: null }));
    expect(card?.evaluation?.["recall@1"]).toBe(0.9);
  });
});
