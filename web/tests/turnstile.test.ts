import { afterEach, describe, expect, it, vi } from "vitest";
import { contentSecurityPolicy } from "@/proxy";
import { TURNSTILE_HEADER, turnstileHeaders, type TurnstileApi } from "@/lib/turnstile";

function fakeApi(outcome: "token" | "error" | "never"): TurnstileApi & { removed: string[] } {
  const removed: string[] = [];
  return {
    removed,
    render: (_el, o) => {
      if (outcome === "token") setTimeout(() => o.callback("tok-1"));
      if (outcome === "error") setTimeout(() => o["error-callback"]());
      return "w1";
    },
    remove: (id) => removed.push(id),
  };
}

describe("Turnstile", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("does nothing, and loads nothing, without a site key", async () => {
    const load = vi.fn();
    expect(await turnstileHeaders("", load)).toEqual({});
    expect(load).not.toHaveBeenCalled();
  });

  it("adds the token and cleans up its widget", async () => {
    const api = fakeApi("token");
    expect(await turnstileHeaders("site", async () => api)).toEqual({ [TURNSTILE_HEADER]: "tok-1" });
    expect(api.removed).toEqual(["w1"]);
    expect(document.body.children.length).toBe(0);
  });

  it("sends no token when the check fails, times out or can't load", async () => {
    expect(await turnstileHeaders("site", async () => fakeApi("error"))).toEqual({});
    expect(await turnstileHeaders("site", async () => fakeApi("never"), 10)).toEqual({});
    expect(await turnstileHeaders("site", () => Promise.reject(new Error("blocked")))).toEqual({});
    expect(document.body.children.length).toBe(0);
  });

  it("lets Cloudflare's frame in only when a site key is set", () => {
    const frames = () => contentSecurityPolicy("n").split("; ").find((d) => d.startsWith("frame-src"));
    expect(frames()).toBe("frame-src https://www.youtube-nocookie.com");
    vi.stubEnv("NEXT_PUBLIC_TURNSTILE_SITE_KEY", "site");
    expect(frames()).toBe("frame-src https://www.youtube-nocookie.com https://challenges.cloudflare.com");
  });
});

describe("contact address", async () => {
  const { contactEmail } = await import("@/lib/site");
  it("is shown only when it looks like an address", () => {
    expect(contactEmail("")).toBe("");
    expect(contactEmail(" hello@shotspot.in ")).toBe("hello@shotspot.in");
    expect(contactEmail("not an address")).toBe("");
    expect(contactEmail('x"@a.b')).toBe("");
  });
});
