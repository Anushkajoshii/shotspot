import { describe, expect, it, vi } from "vitest";
import { frontDoor } from "../cloudflare-front.mjs";

const site = { fetch: vi.fn(async () => new Response("site")) };
const worker = frontDoor(site);

const get = (path: string) => worker.fetch(new Request(`https://x.test${path}`), {}, {});

describe("Cloudflare front door", () => {
  it("answers 400 to an address that can't be decoded", async () => {
    const res = await get("/en/place/%E0%A4%A");
    expect(res.status).toBe(400);
    expect(await res.text()).toContain('href="/en"');
    expect(site.fetch).not.toHaveBeenCalled();
  });

  it("hands every other address to the site", async () => {
    for (const p of ["/en", "/en/place/8049-bandra%E2%80%93worli", "/en/explore?q=%zz"]) {
      expect(await (await get(p)).text()).toBe("site");
    }
  });
});
