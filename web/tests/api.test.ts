import { describe, expect, it, vi } from "vitest";
import { ApiError, confidenceLabel, errorFromResponse, recognise } from "@/lib/api";
import { scaledSize } from "@/lib/image";

const ok = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

describe("api client", () => {
  it("sends the image and rounded coordinates", async () => {
    const fetchImpl = vi.fn(async (_url: RequestInfo | URL, init?: RequestInit) => {
      const form = init?.body as FormData;
      expect(form.get("image")).toBeInstanceOf(Blob);
      expect(form.get("lat")).toBe("18.92184");
      expect(form.get("lon")).toBe("72.83470");
      return ok({ status: "not_known" });
    });
    const res = await recognise(new Blob(["x"]), { lat: 18.921836, lon: 72.834705 }, fetchImpl as typeof fetch);
    expect(res.status).toBe("not_known");
    expect(String(fetchImpl.mock.calls[0][0])).toMatch(/\/recognise$/);
  });

  it("sends no location unless asked", async () => {
    const fetchImpl = vi.fn(async (_u: RequestInfo | URL, init?: RequestInit) => {
      expect((init?.body as FormData).has("lat")).toBe(false);
      return ok({ status: "not_known" });
    });
    await recognise(new Blob(["x"]), null, fetchImpl as typeof fetch);
  });

  it("turns failures into friendly error codes", async () => {
    expect(errorFromResponse(429, { error: "too_many_requests" }, "30")).toMatchObject({ code: "too_many_requests", retryAfterS: 30 });
    expect(errorFromResponse(413, null, null).code).toBe("image_too_large");
    expect(errorFromResponse(400, { error: "not_an_image" }, null).code).toBe("not_an_image");
    expect(errorFromResponse(500, { error: "internal_error" }, null).code).toBe("server");
    const offline = vi.fn(async () => { throw new TypeError("Failed to fetch"); });
    await expect(recognise(new Blob(["x"]), null, offline as typeof fetch)).rejects.toMatchObject({ code: "network" });
    const bad = vi.fn(async () => new Response(JSON.stringify({ error: "not_an_image" }), { status: 400 }));
    await expect(recognise(new Blob(["x"]), null, bad as typeof fetch)).rejects.toBeInstanceOf(ApiError);
  });

  it("labels confidence", () => {
    expect(confidenceLabel(0.93)).toBe("strong");
    expect(confidenceLabel(0.82)).toBe("good");
    expect(confidenceLabel(0.75)).toBe("possible");
  });

  it("shrinks big photos but never enlarges small ones", () => {
    expect(scaledSize(4032, 3024)).toEqual({ width: 1280, height: 960 });
    expect(scaledSize(3024, 4032)).toEqual({ width: 960, height: 1280 });
    expect(scaledSize(800, 600)).toEqual({ width: 800, height: 600 });
  });
});
