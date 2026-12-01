import { describe, expect, it } from "vitest";
import { NextRequest } from "next/server";
import { isLocale } from "@/i18n/config";
import { proxy } from "@/proxy";

const go = (path: string) => proxy(new NextRequest(`https://shotspot.test${path}`));

describe("language", () => {
  it("is English only", () => {
    expect(isLocale("en")).toBe(true);
    expect(isLocale("hi")).toBe(false);
  });

  it("old Hindi links open the same page in English", () => {
    const res = go("/hi/place/3-hawa-mahal?x=1");
    expect(res.status).toBe(308);
    expect(res.headers.get("location")).toBe("https://shotspot.test/en/place/3-hawa-mahal?x=1");
    expect(go("/hi").headers.get("location")).toBe("https://shotspot.test/en");
  });

  it("pages without a language go to English", () => {
    expect(go("/").headers.get("location")).toBe("https://shotspot.test/en");
    expect(go("/explore").headers.get("location")).toBe("https://shotspot.test/en/explore");
  });

  it("English pages get a fresh CSP nonce", () => {
    const csp = go("/en").headers.get("content-security-policy") ?? "";
    expect(csp).toMatch(/script-src 'self' 'nonce-[A-Za-z0-9+/=]+'/);
  });
});
