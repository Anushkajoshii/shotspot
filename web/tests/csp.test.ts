import { describe, expect, it } from "vitest";
import { contentSecurityPolicy } from "@/proxy";

describe("content security policy", () => {
  it("is strict in production", () => {
    const csp = contentSecurityPolicy("abc123");
    expect(csp).toContain("script-src 'self' 'nonce-abc123' 'strict-dynamic'");
    expect(csp).not.toContain("unsafe-eval");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("connect-src 'self' http://localhost:7860 https://tiles.openfreemap.org");
    expect(csp).toContain("upgrade-insecure-requests");
    // Images only from us, Wikimedia, the map tiles and TMDB posters; never anywhere else.
    const img = csp.split("; ").find((d) => d.startsWith("img-src"));
    expect(img).toBe(
      "img-src 'self' blob: data: https://upload.wikimedia.org https://thumb.wikimedia.org https://tiles.openfreemap.org https://image.tmdb.org https://i.ytimg.com",
    );
  });

  it("allows dev-only tooling in development", () => {
    expect(contentSecurityPolicy("n", true)).toContain("'unsafe-eval'");
  });
});
